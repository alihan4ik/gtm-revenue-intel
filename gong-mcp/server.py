#!/usr/bin/env python3
"""
Gong MCP Server
- Paginated call fetching
- Transcript search with keyword + speaker role filtering
- SQLite cache (calls: 1h TTL, transcripts: 24h TTL)
- Tools: list_calls, search_transcripts, get_call_stats, get_transcript, clear_cache
"""

import os
import re
import json
import sqlite3
import base64
import requests
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from fastmcp import FastMCP

load_dotenv(Path(__file__).parent / ".env")

ACCESS_KEY = os.environ.get("GONG_ACCESS_KEY", "")
ACCESS_SECRET = os.environ.get("GONG_ACCESS_SECRET", "")
if not ACCESS_KEY or not ACCESS_SECRET:
    raise RuntimeError("GONG_ACCESS_KEY and GONG_ACCESS_SECRET must be set in .env")

BASE_URL = "https://api.gong.io/v2"
CACHE_PATH = Path.home() / ".gong_mcp" / "cache.db"
TTL_CALLS = 3_600        # 1 hour — call list changes during the day
TTL_TRANSCRIPTS = 86_400 # 24 hours — transcripts are immutable
TTL_PARTIES = 86_400     # 24 hours — participant data doesn't change


# ── Auth ───────────────────────────────────────────────────────────────────────

def _headers() -> dict:
    token = base64.b64encode(f"{ACCESS_KEY}:{ACCESS_SECRET}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


# ── SQLite cache ───────────────────────────────────────────────────────────────

_conn: sqlite3.Connection | None = None

def _db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _conn = sqlite3.connect(str(CACHE_PATH), check_same_thread=False)
        _conn.execute(
            "CREATE TABLE IF NOT EXISTS cache "
            "(key TEXT PRIMARY KEY, value TEXT, expires INTEGER)"
        )
        _conn.commit()
    return _conn

def _cache_get(key: str):
    row = _db().execute(
        "SELECT value FROM cache WHERE key=? AND expires>?",
        (key, int(datetime.utcnow().timestamp()))
    ).fetchone()
    return json.loads(row[0]) if row else None

def _cache_set(key: str, value, ttl: int):
    exp = int((datetime.utcnow() + timedelta(seconds=ttl)).timestamp())
    _db().execute(
        "INSERT OR REPLACE INTO cache VALUES (?,?,?)",
        (key, json.dumps(value), exp)
    )
    _db().commit()


# ── Gong API ───────────────────────────────────────────────────────────────────

def _fetch_all_calls(from_dt: str, to_dt: str) -> list:
    """Paginate through /v2/calls and return every call in the window."""
    cache_key = f"calls:{from_dt}:{to_dt}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    all_calls, cursor = [], None
    while True:
        params: dict = {"fromDateTime": from_dt, "toDateTime": to_dt}
        if cursor:
            params["cursor"] = cursor
        r = requests.get(f"{BASE_URL}/calls", headers=_headers(), params=params, timeout=30)
        r.raise_for_status()
        data = r.json()
        all_calls.extend(data.get("calls", []))
        cursor = data.get("records", {}).get("cursor")
        if not cursor:
            break

    _cache_set(cache_key, all_calls, TTL_CALLS)
    return all_calls


def _fetch_parties(call_ids: list) -> dict:
    """
    Returns {call_id: {speaker_id: {name, affiliation, email, title}}}.
    speakerIds are call-scoped, not global — same id can mean different people across calls.
    Uses /v2/calls/extensive — batches of 20.
    """
    by_call: dict = {}
    to_fetch = [cid for cid in call_ids if _cache_get(f"parties:{cid}") is None]

    for i in range(0, len(to_fetch), 20):
        batch = to_fetch[i:i + 20]
        r = requests.post(
            f"{BASE_URL}/calls/extensive",
            headers=_headers(),
            json={
                "filter": {"callIds": batch},
                "contentSelector": {"context": "None", "exposedFields": {"parties": True}},
            },
            timeout=30,
        )
        r.raise_for_status()
        for call in r.json().get("calls", []):
            call_id = call.get("metaData", {}).get("id", "")
            parties: dict = {}
            for p in call.get("parties", []):
                sid = p.get("speakerId", "")
                if sid:
                    parties[sid] = {
                        "name": p.get("name", "Unknown"),
                        "affiliation": p.get("affiliation", "Unknown"),  # "Internal" | "External"
                        "email": p.get("emailAddress", ""),
                        "title": p.get("title", ""),
                    }
            if call_id:
                _cache_set(f"parties:{call_id}", parties, TTL_PARTIES)

    for cid in call_ids:
        by_call[cid] = _cache_get(f"parties:{cid}") or {}
    return by_call


def _fetch_transcripts(call_ids: list) -> list:
    """
    Fetch transcripts for all call IDs, batching uncached ones (20 per request).
    Returns list of callTranscript objects.
    """
    to_fetch = [cid for cid in call_ids if _cache_get(f"tx:{cid}") is None]

    for i in range(0, len(to_fetch), 20):
        batch = to_fetch[i:i + 20]
        r = requests.post(
            f"{BASE_URL}/calls/transcript",
            headers=_headers(),
            json={"filter": {"callIds": batch}},
            timeout=60,
        )
        r.raise_for_status()
        for tx in r.json().get("callTranscripts", []):
            _cache_set(f"tx:{tx['callId']}", tx, TTL_TRANSCRIPTS)

    return [t for cid in call_ids if (t := _cache_get(f"tx:{cid}")) is not None]


def _fetch_briefs(call_ids: list) -> dict:
    """
    Returns {call_id: extensive_call_data} with Gong AI content
    (brief, outline, highlights, trackers, topics, key points, outcome).
    Batches of 20.
    """
    to_fetch = [cid for cid in call_ids if _cache_get(f"brief:{cid}") is None]

    for i in range(0, len(to_fetch), 20):
        batch = to_fetch[i:i + 20]
        r = requests.post(
            f"{BASE_URL}/calls/extensive",
            headers=_headers(),
            json={
                "filter": {"callIds": batch},
                "contentSelector": {
                    "context": "Extended",
                    "exposedFields": {
                        "parties": True,
                        "content": {
                            "brief": True,
                            "outline": True,
                            "highlights": True,
                            "callOutcome": True,
                            "keyPoints": True,
                            "trackers": True,
                            "topics": True,
                        },
                        "interaction": {"questions": True, "speakers": True},
                    },
                },
            },
            timeout=60,
        )
        r.raise_for_status()
        for call in r.json().get("calls", []):
            cid = call.get("metaData", {}).get("id", "")
            if cid:
                _cache_set(f"brief:{cid}", call, TTL_TRANSCRIPTS)

    return {cid: b for cid in call_ids if (b := _cache_get(f"brief:{cid}")) is not None}


def _date_window(days: int) -> tuple[str, str]:
    to_dt = datetime.utcnow()
    from_dt = to_dt - timedelta(days=days)
    return (
        from_dt.strftime("%Y-%m-%dT00:00:00Z"),
        to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def _flatten_segments(transcript: list) -> list[dict]:
    """
    Flatten Gong's transcript structure (segments with sentences) into a
    flat sequence of sentence dicts with speaker context. Used for context
    extraction around keyword mentions.
    """
    flat = []
    for segment in transcript or []:
        if not isinstance(segment, dict):
            continue
        sid = segment.get("speakerId", "")
        topic = segment.get("topic", "")
        for s in segment.get("sentences") or []:
            if isinstance(s, dict):
                flat.append({
                    "speaker_id": sid,
                    "topic": topic,
                    "start": s.get("start", 0),
                    "text": s.get("text", ""),
                })
    return flat


def _find_mentions_with_context(
    transcript: list,
    keywords: list,
    context_n: int = 3,
    speaker_filter: dict | None = None,
    speaker_role: str = "any",
) -> list[dict]:
    """
    Whole-word, case-insensitive keyword search with N sentences of
    before/after context. Returns one entry per matching sentence.

    speaker_filter: {speaker_id: {affiliation, name, email}} for the call
    speaker_role: 'any' | 'prospect' (External) | 'rep' (Internal)
    """
    flat = _flatten_segments(transcript)
    patterns = [re.compile(r"\b" + re.escape(k) + r"\b", re.IGNORECASE) for k in keywords]
    speaker_filter = speaker_filter or {}

    hits = []
    for i, sent in enumerate(flat):
        if not any(p.search(sent["text"]) for p in patterns):
            continue

        sid = sent["speaker_id"]
        info = speaker_filter.get(sid, {})
        affiliation = info.get("affiliation", "Unknown")

        if speaker_role == "prospect" and affiliation != "External":
            continue
        if speaker_role == "rep" and affiliation != "Internal":
            continue

        hits.append({
            "speaker_id": sid,
            "speaker_name": info.get("name", sid),
            "affiliation": affiliation,
            "speaker_email": info.get("email", ""),
            "topic": sent["topic"],
            "time_secs": round(sent["start"] / 1000) if sent["start"] > 10000 else sent["start"],
            "context_before": [flat[j]["text"] for j in range(max(0, i - context_n), i)],
            "quote": sent["text"],
            "context_after": [flat[j]["text"] for j in range(i + 1, min(len(flat), i + context_n + 1))],
        })
    return hits


# ── MCP Tools ──────────────────────────────────────────────────────────────────

mcp = FastMCP("Gong Analytics")


@mcp.tool()
def list_calls(days: int = 90, external_only: bool = True) -> dict:
    """
    List Gong calls with metadata.

    days: how many days back to fetch (default 90)
    external_only: True limits to customer/prospect calls (scope=External)
    """
    from_dt, to_dt = _date_window(days)
    calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        calls = [c for c in calls if c.get("scope") == "External"]

    return {
        "total": len(calls),
        "calls": [
            {
                "id": c["id"],
                "title": c.get("title", ""),
                "date": c.get("started", ""),
                "duration_mins": round(c.get("duration", 0) / 60, 1),
                "scope": c.get("scope", ""),
                "direction": c.get("direction", ""),
                "url": c.get("url", ""),
            }
            for c in calls
        ],
    }


@mcp.tool()
def search_transcripts(
    keywords: list,
    days: int = 90,
    external_only: bool = True,
    speaker_role: str = "any",
) -> dict:
    """
    Search Gong call transcripts for keyword mentions.

    keywords: list of strings to match (case-insensitive OR logic)
    days: how far back to search (default 90)
    external_only: True for sales/prospect calls only
    speaker_role:
        'any'      — match regardless of who spoke
        'prospect' — only sentences from External (customer/prospect) speakers
        'rep'      — only sentences from Internal (your team) speakers

    Example: search_transcripts(["google slides", "powerpoint", "presentation"], days=90,
                                 external_only=True, speaker_role="prospect")
    """
    from_dt, to_dt = _date_window(days)
    all_calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        all_calls = [c for c in all_calls if c.get("scope") == "External"]

    call_ids = [c["id"] for c in all_calls]
    call_meta = {c["id"]: c for c in all_calls}

    # Speaker affiliation only needed when filtering by role
    parties_by_call = _fetch_parties(call_ids) if speaker_role != "any" else {}
    transcripts = _fetch_transcripts(call_ids)

    matched_calls = []
    for tx in transcripts:
        cid = tx["callId"]
        meta = call_meta.get(cid, {})
        call_parties = parties_by_call.get(cid, {})

        # Whole-word match, no context (compact response for searches)
        hits = _find_mentions_with_context(
            tx.get("transcript", []),
            keywords,
            context_n=0,
            speaker_filter=call_parties,
            speaker_role=speaker_role,
        )
        if hits:
            matched_calls.append({
                "call_id": cid,
                "title": meta.get("title", ""),
                "date": meta.get("started", ""),
                "url": meta.get("url", ""),
                "total_mentions": len(hits),
                "mentions": [
                    {
                        "speaker": h["speaker_name"],
                        "affiliation": h["affiliation"],
                        "time_secs": h["time_secs"],
                        "text": h["quote"],
                    }
                    for h in hits[:10]
                ],
            })

    matched_calls.sort(key=lambda x: x["total_mentions"], reverse=True)

    return {
        "keywords": keywords,
        "match_mode": "whole_word_case_insensitive",
        "speaker_role_filter": speaker_role,
        "days_searched": days,
        "total_calls_searched": len(call_ids),
        "calls_with_mentions": len(matched_calls),
        "results": matched_calls,
    }


@mcp.tool()
def get_keyword_context(
    keywords: list,
    days: int = 90,
    external_only: bool = True,
    speaker_role: str = "any",
    context_sentences: int = 3,
    max_calls: int = 200,
    mentions_per_call: int = 5,
) -> dict:
    """
    Pull rich context around every mention of the keywords across calls.
    Returns sentences before/after each match, speaker name + affiliation,
    and the call's full participant list — optimized for Claude to reason
    over (sentiment, urgency, who said what, themes, ROI signals, etc.).

    Use this for prompts like:
      - 'Pull insights and quotes about analytics and ROI measurement'
      - 'Top pricing/packaging signals from enterprise prospects'
      - 'How are customers describing their need for X?'

    The tool ALWAYS scans every call in the window — it never short-circuits.
    `max_calls` only limits how many CALLS get returned with detailed mention
    quotes, ranked by mention count (highest signal first). The `summary`
    field at the top always reflects the TRUE total across all calls scanned,
    so even when results are truncated, the totals are honest.

    keywords: list of words/phrases (whole-word, case-insensitive)
    days: lookback window
    external_only: limit to External-scope calls
    speaker_role: 'any' | 'prospect' | 'rep'
    context_sentences: turns of context before/after each match
    max_calls: cap on detailed call results returned (default 200). Set higher
               for exhaustive analysis. The `summary` totals are NOT capped.
    mentions_per_call: cap on detailed quotes returned per call (default 5).
                      Calls with more mentions get truncated in `mentions`
                      but `total_mentions` still reflects the true count.
    """
    from_dt, to_dt = _date_window(days)
    all_calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        all_calls = [c for c in all_calls if c.get("scope") == "External"]

    call_ids = [c["id"] for c in all_calls]
    call_meta = {c["id"]: c for c in all_calls}
    parties_by_call = _fetch_parties(call_ids)
    transcripts = _fetch_transcripts(call_ids)

    # Scan EVERY transcript — do not break early
    all_results = []
    for tx in transcripts:
        cid = tx["callId"]
        meta = call_meta.get(cid, {})
        call_parties = parties_by_call.get(cid, {})

        hits = _find_mentions_with_context(
            tx.get("transcript", []),
            keywords,
            context_n=context_sentences,
            speaker_filter=call_parties,
            speaker_role=speaker_role,
        )
        if not hits:
            continue

        internal = [p for p in call_parties.values() if p.get("affiliation") == "Internal"]
        external = [p for p in call_parties.values() if p.get("affiliation") == "External"]

        all_results.append({
            "call_id": cid,
            "title": meta.get("title", ""),
            "date": meta.get("started", ""),
            "duration_mins": round(meta.get("duration", 0) / 60, 1),
            "url": meta.get("url", ""),
            "internal_participants": [{"name": p.get("name"), "email": p.get("email"), "title": p.get("title")} for p in internal],
            "external_participants": [{"name": p.get("name"), "email": p.get("email"), "title": p.get("title")} for p in external],
            "total_mentions": len(hits),
            "mentions": hits,
        })

    # Sort by mention count BEFORE truncating — top signal first
    all_results.sort(key=lambda r: r["total_mentions"], reverse=True)

    # Compute summary stats across ALL matching calls (before truncation)
    total_mentions_all = sum(r["total_mentions"] for r in all_results)
    unique_external_domains = set()
    for r in all_results:
        for p in r.get("external_participants", []):
            email = (p.get("email") or "")
            if "@" in email:
                unique_external_domains.add(email.split("@", 1)[1].lower())

    truncated = all_results[:max_calls]
    truncated_call_count = len(truncated)

    # Trim per-call mentions to keep response size sane, but preserve true totals
    for r in truncated:
        if len(r["mentions"]) > mentions_per_call:
            r["mentions_returned"] = mentions_per_call
            r["mentions"] = r["mentions"][:mentions_per_call]
            r["_note"] = f"{r['total_mentions']} total mentions in this call; showing top {mentions_per_call}"
        else:
            r["mentions_returned"] = len(r["mentions"])

    return {
        "keywords": keywords,
        "match_mode": "whole_word_case_insensitive",
        "speaker_role_filter": speaker_role,
        "context_sentences": context_sentences,
        "days_searched": days,
        "summary": {
            "total_calls_searched": len(call_ids),
            "calls_with_mentions": len(all_results),
            "total_mentions_across_all_calls": total_mentions_all,
            "unique_external_domains_with_mentions": len(unique_external_domains),
            "calls_returned_in_results": truncated_call_count,
            "truncated": len(all_results) > max_calls,
            "_truth_note": (
                "summary.calls_with_mentions is the REAL total across ALL calls. "
                "results[] only contains the top max_calls by mention count. "
                "If truncated=True, increase max_calls for exhaustive analysis."
            ),
        },
        "results": truncated,
    }


@mcp.tool()
def get_call_stats(days: int = 90, external_only: bool = True) -> dict:
    """
    Aggregate statistics for calls in a time window.

    Useful for: 'how many sales calls did we have last quarter?',
                'what's our average call duration?'
    """
    from_dt, to_dt = _date_window(days)
    calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        calls = [c for c in calls if c.get("scope") == "External"]

    total_secs = sum(c.get("duration", 0) for c in calls)
    by_scope: dict = {}
    by_direction: dict = {}
    for c in calls:
        s, d = c.get("scope", "Unknown"), c.get("direction", "Unknown")
        by_scope[s] = by_scope.get(s, 0) + 1
        by_direction[d] = by_direction.get(d, 0) + 1

    return {
        "period_days": days,
        "total_calls": len(calls),
        "total_hours": round(total_secs / 3600, 1),
        "avg_duration_mins": round((total_secs / max(len(calls), 1)) / 60, 1),
        "by_scope": by_scope,
        "by_direction": by_direction,
    }


@mcp.tool()
def get_transcript(call_id: str) -> dict:
    """Get the full transcript for a specific Gong call ID."""
    results = _fetch_transcripts([call_id])
    return results[0] if results else {"error": f"No transcript found for {call_id}"}


@mcp.tool()
def find_topic_trends(
    keywords: list,
    days: int = 90,
    bucket: str = "week",
    external_only: bool = True,
    speaker_role: str = "any",
) -> dict:
    """
    Show how often keywords are mentioned over time (weekly or monthly buckets).

    Useful for: 'are customers asking about X more this month vs last month?'
    bucket: 'week' or 'month'
    """
    from_dt, to_dt = _date_window(days)
    all_calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        all_calls = [c for c in all_calls if c.get("scope") == "External"]

    call_ids = [c["id"] for c in all_calls]
    call_meta = {c["id"]: c for c in all_calls}
    parties_by_call = _fetch_parties(call_ids) if speaker_role != "any" else {}
    transcripts = _fetch_transcripts(call_ids)

    kw_lower = [k.lower() for k in keywords]
    buckets: dict = {}

    for tx in transcripts:
        cid = tx["callId"]
        meta = call_meta.get(cid, {})
        call_parties = parties_by_call.get(cid, {})
        started = meta.get("started", "")
        if not started:
            continue
        try:
            dt = datetime.fromisoformat(started.replace("Z", "+00:00"))
        except ValueError:
            continue

        if bucket == "week":
            label = f"{dt.isocalendar()[0]}-W{dt.isocalendar()[1]:02d}"
        else:
            label = dt.strftime("%Y-%m")

        found = False
        for segment in tx.get("transcript", []):
            speaker_id = segment.get("speakerId", "")
            affiliation = call_parties.get(speaker_id, {}).get("affiliation", "Unknown")
            if speaker_role == "prospect" and affiliation != "External":
                continue
            if speaker_role == "rep" and affiliation != "Internal":
                continue
            for sentence in segment.get("sentences", []):
                if any(kw in sentence.get("text", "").lower() for kw in kw_lower):
                    found = True
                    break
            if found:
                break

        entry = buckets.setdefault(label, {"calls_total": 0, "calls_with_mention": 0})
        entry["calls_total"] += 1
        if found:
            entry["calls_with_mention"] += 1

    trend = [
        {
            "period": k,
            "calls_total": v["calls_total"],
            "calls_with_mention": v["calls_with_mention"],
            "mention_rate_pct": round(v["calls_with_mention"] / max(v["calls_total"], 1) * 100, 1),
        }
        for k, v in sorted(buckets.items())
    ]

    return {"keywords": keywords, "bucket": bucket, "trend": trend}


@mcp.tool()
def get_top_topics(days: int = 90, external_only: bool = True, top_n: int = 20) -> dict:
    """
    Return the most common Gong-analyzed topics across calls.

    Useful for: 'what are customers talking about most?'
    """
    from_dt, to_dt = _date_window(days)
    calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        calls = [c for c in calls if c.get("scope") == "External"]

    call_ids = [c["id"] for c in calls]
    transcripts = _fetch_transcripts(call_ids)

    topic_counts: dict = {}
    for tx in transcripts:
        seen = set()
        for segment in tx.get("transcript", []):
            topic = segment.get("topic", "").strip()
            if topic and topic not in seen:
                topic_counts[topic] = topic_counts.get(topic, 0) + 1
                seen.add(topic)

    ranked = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return {
        "days_searched": days,
        "total_calls": len(call_ids),
        "top_topics": [{"topic": t, "call_count": c} for t, c in ranked],
    }


@mcp.tool()
def find_calls_by_account(
    account: str,
    days: int = 90,
    external_only: bool = True,
) -> dict:
    """
    Find Gong calls associated with a specific account/company.

    account: company name OR email domain (e.g. 'Acme Corp' or 'acme.com').
             Case-insensitive substring match against external participant
             email domains, names, and call titles.
    days: how far back to search
    external_only: limit to External-scope calls

    Useful for: 'find all calls with [Globex]', or chained with Salesforce
    queries: 'find Gong calls for the accounts I just pulled from SF'.
    """
    from_dt, to_dt = _date_window(days)
    calls = _fetch_all_calls(from_dt, to_dt)
    if external_only:
        calls = [c for c in calls if c.get("scope") == "External"]

    call_ids = [c["id"] for c in calls]
    parties_by_call = _fetch_parties(call_ids)
    needle = account.lower().strip()

    matched = []
    for c in calls:
        cid = c["id"]
        title = (c.get("title") or "").lower()
        parties = parties_by_call.get(cid, {})

        title_hit = needle in title
        domain_hit = False
        name_hit = False
        matched_emails = []

        for party in parties.values():
            if party.get("affiliation") != "External":
                continue
            email = (party.get("email") or "").lower()
            name = (party.get("name") or "").lower()
            domain = email.split("@")[-1] if "@" in email else ""

            if needle in domain or needle in email:
                domain_hit = True
                if email:
                    matched_emails.append(email)
            if needle in name:
                name_hit = True

        if title_hit or domain_hit or name_hit:
            matched.append({
                "call_id": cid,
                "title": c.get("title", ""),
                "date": c.get("started", ""),
                "duration_mins": round(c.get("duration", 0) / 60, 1),
                "url": c.get("url", ""),
                "matched_via": [
                    k for k, v in [("title", title_hit), ("email_domain", domain_hit), ("party_name", name_hit)] if v
                ],
                "external_emails": list(set(matched_emails))[:5],
            })

    matched.sort(key=lambda x: x["date"], reverse=True)
    return {
        "account_query": account,
        "total_matches": len(matched),
        "calls": matched,
    }


@mcp.tool()
def get_call_brief(call_id: str) -> dict:
    """
    Get Gong's AI-generated analysis for a single call: brief summary,
    outline, highlights, trackers (flagged keywords), topics, key points,
    call outcome, questions asked, and participant info.

    Much faster than reading the full transcript when you want a high-level
    read on what happened — useful for win/loss/churn reasoning.
    """
    briefs = _fetch_briefs([call_id])
    if not briefs:
        return {"error": f"No brief found for {call_id}"}

    call = briefs[call_id]
    meta = call.get("metaData", {})
    content = call.get("content", {})
    parties = call.get("parties", [])
    interaction = call.get("interaction", {})

    return {
        "call_id": call_id,
        "title": meta.get("title", ""),
        "date": meta.get("started", ""),
        "duration_mins": round(meta.get("duration", 0) / 60, 1),
        "url": meta.get("url", ""),
        "scope": meta.get("scope", ""),
        "parties": [
            {
                "name": p.get("name"),
                "title": p.get("title"),
                "email": p.get("emailAddress"),
                "affiliation": p.get("affiliation"),
            }
            for p in parties
        ],
        "brief": content.get("brief", ""),
        "outline": content.get("outline", []),
        "highlights": content.get("highlights", []),
        "key_points": content.get("keyPoints", []),
        "outcome": content.get("callOutcome", {}),
        "trackers": [
            {"name": t.get("name"), "count": t.get("count", 0)}
            for t in content.get("trackers", [])
        ],
        "topics": content.get("topics", []),
        "questions_asked": interaction.get("questions", {}),
        "speakers": interaction.get("speakers", []),
    }


@mcp.tool()
def clear_cache(scope: str = "all") -> dict:
    """
    Clear the local SQLite cache to force fresh data from Gong.

    scope: 'all' | 'calls' | 'transcripts'
    """
    db = _db()
    if scope == "calls":
        db.execute("DELETE FROM cache WHERE key LIKE 'calls:%'")
    elif scope == "transcripts":
        db.execute(
            "DELETE FROM cache WHERE key LIKE 'tx:%' "
            "OR key LIKE 'parties:%' OR key LIKE 'brief:%'"
        )
    else:
        db.execute("DELETE FROM cache")
    db.commit()
    return {"status": "ok", "cleared": scope}


if __name__ == "__main__":
    mcp.run()
