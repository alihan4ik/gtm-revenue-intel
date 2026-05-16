---
name: gong-analysis
description: GONG-ONLY analysis — call transcripts, customer quotes, conversation themes. No Salesforce data, no deal/opp filtering. Triggers on questions like "pull insights about analytics from Gong", "show me calls mentioning X", "how often do customers ask about X", "find quotes about ROI", "what are prospects saying about pricing". DO NOT use this skill if the user wants to know which deals are tied to mentions or which accounts are paying — use gong-salesforce-analysis instead.
---

# Gong Analysis Skill

> **🚫 SCOPE — Gong only.** This skill must NOT call any `mcp__salesforce-analytics__*` or `mcp__Salesforce-DX__*` tools. If the user wants to know which deals/accounts are attached to call mentions, recommend they use `/gong-salesforce-analysis` instead. Stay strictly inside the call data layer.

You have access to a custom Gong MCP server that exposes paginated, cached, speaker-attributed access to Arcade's Gong calls. Use it for any analysis of customer conversations.

## When to use this skill vs other skills

| Question | Use |
|---|---|
| "Pull quotes about analytics from prospect calls" | **this skill** (`gong-analysis`) |
| "How many calls mentioned PowerPoint last quarter?" | **this skill** |
| "What's the trend on pricing mentions?" | **this skill** |
| "Customers asking for X — are they paying?" | `gong-salesforce-analysis` (needs SF context) |
| "Which accounts mention competitor Y?" | `gong-salesforce-analysis` |
| "Show me lost deals" | `salesforce-analysis` (CRM only) |

**Rule of thumb:** if the user wants quotes, themes, or mention counts from calls → use this skill. If they want to size opportunity or attach calls to deals → switch to a cross-system skill.

## Available tools

- `mcp__gong__list_calls` — paginated call list with metadata
- `mcp__gong__search_transcripts` — keyword search (whole-word, case-insensitive). Use for counts and raw matches.
- `mcp__gong__get_keyword_context` — **preferred for analysis prompts.** Returns 3-sentence context before/after each match, plus full participant list with affiliation. Designed for reasoning over.

  **Critical: read `summary` FIRST, then `results`.** The `summary.calls_with_mentions` and `summary.total_mentions_across_all_calls` reflect the TRUE total across every call scanned in the window. The `results[]` array is the top N calls by mention count (default `max_calls=200`). If `summary.truncated == True`, ALWAYS report the true totals from `summary`, not the length of `results[]`. For analyses where exhaustiveness matters (e.g., "how many accounts mentioned X?"), use `summary.calls_with_mentions` and `summary.unique_external_domains_with_mentions`. Bump `max_calls` if you actually need the verbatim quotes from every call.
- `mcp__gong__get_call_brief` — Gong AI's own summary, highlights, trackers, key points, and outcome for a single call.
- `mcp__gong__get_transcript` — full transcript for one call.
- `mcp__gong__find_calls_by_account` — find calls by company name or email domain.
- `mcp__gong__find_topic_trends` — keyword mention rate over time (weekly/monthly).
- `mcp__gong__get_top_topics` — most common Gong-AI-tagged topics.
- `mcp__gong__get_call_stats` — aggregate stats for a window.

## How to use this skill

### Step 0: ALWAYS ask for clarification (unless the user was explicit)

Before running any keyword search, if the user did NOT specify BOTH the speaker filter AND the time window, pause and ask. Speaker and window each massively change results — "ROI" said by a prospect last week is a buy signal; "ROI" said across all reps over 12 months is a positioning audit.

**Ask both in ONE prompt — don't make the user round-trip twice.** Use this format verbatim:

> Quick clarification before I run this:
>
> **1. Who do you want to hear from?**
> - **A)** Prospects / customers only *(external speakers)*
> - **B)** Arcade team only *(internal speakers)*
> - **C)** Both
> - **D)** Specifically AEs *(narrows B to sales reps by title)*
> - **E)** Specifically CSMs *(narrows B to customer success by title)*
>
> **2. What time window?**
> - **1)** This week *(last 7 days)*
> - **2)** Last month *(last 30 days)*
> - **3)** This quarter to date
> - **4)** Last quarter *(the previous full quarter)*
> - **5)** Year to date
> - **6)** Last 12 months
> - **7)** Custom — tell me the date range
>
> Reply with two answers like **"A 3"** or **"prospects, last quarter"** — default is **A + 3** (prospects, this quarter).

**Skip the question if the user was already explicit.** Examples that pre-answer one or both dimensions:
- "what did **customers** say about X **last week**" → A + 1, just run it
- "show me **rep** quotes from **Q1**" → B + 4, just run it
- "**all mentions** of X **this year**" → C + 5, just run it
- "find quotes about ROI" → ambiguous on both — ASK

**Translate the answer into tool parameters:**

| Speaker | `speaker_role` | Post-filter (after results return) |
|---|---|---|
| A | `"prospect"` | none — Gong already tagged External |
| B | `"rep"` | none — Gong already tagged Internal |
| C | `"any"` | none |
| D | `"rep"` | Filter `internal_participants` by title containing "Account Executive", "AE", or "Sales" |
| E | `"rep"` | Filter `internal_participants` by title containing "Customer Success", "CSM", "CS Manager", "Renewal Manager" |

| Window | `days` parameter |
|---|---|
| 1 (this week) | `days=7` |
| 2 (last month) | `days=30` |
| 3 (this quarter to date) | Calculate days since the start of the current calendar quarter (Q1=Jan 1, Q2=Apr 1, Q3=Jul 1, Q4=Oct 1) and pass that |
| 4 (last quarter) | `days=180` then **post-filter** results to only calls with `date` within the previous quarter's date range (more reliable than guessing exact day count) |
| 5 (year to date) | Calculate days since Jan 1 and pass that |
| 6 (last 12 months) | `days=365` |
| 7 (custom) | Ask for the exact start and end dates, then either use days from the start OR `days=<gap from today>` plus post-filter |

For options 3, 4, and 5 — compute the date math from today's date in the user's timezone, not from a hardcoded value.

### Step 1: Pick the right tool for the question

| Question shape | Tool |
|---|---|
| "How many calls mentioned X?" | `search_transcripts` |
| "Pull quotes/insights about X" | `get_keyword_context` (with `context_sentences=3`) |
| "Is X coming up more lately?" | `find_topic_trends` (bucket=week or month) |
| "What's the call about?" | `get_call_brief` for AI summary, `get_transcript` for full text |
| "All calls with [company]" | `find_calls_by_account` |
| "What are customers asking about most?" | `get_top_topics` |

### Step 2: Set parameters thoughtfully

- **`speaker_role`**: Use `"prospect"` when the question is about what *customers* said. Use `"rep"` for our team. Use `"any"` for total mention counts.
- **`external_only`**: Default to `True` for sales/customer analysis. Set `False` only for internal calls.
- **`days`**: Match the user's window. "Past quarter" = 90, "this year" = ~120 from Jan 1, "past month" = 30.
- **Multi-keyword searches**: pass synonyms as a list — `["analytics", "reporting", "dashboard", "metrics"]` — the tool ORs them.

### Step 3: When pulling "insights and quotes" (the analyst use case)

1. Call `get_keyword_context` with `speaker_role="prospect"` and a synonym list
2. Group quotes by theme — extract the *substance* (workflow described, ROI motive, comparison made), not just the matching word
3. Cite each insight with: speaker name, affiliation, call title, date, time-in-call
4. Flag drive-by mentions ("yeah, like a slide") separately from substantive asks (questions, comparisons, workflow descriptions, pain expressed)
5. Surface counter-signals too — if reps repeatedly explain something, that's a positioning gap

### Step 4: Reporting format

Lead with the count + denominator, then themes ranked by signal strength, then verbatim quotes with attribution. Keep quotes brief — pick the sharpest one per theme. End with 1-2 actionable observations the user can take to product/marketing/sales.

## Default behaviors

- Always cite the date range searched and total calls covered (the tool returns this).
- Never hallucinate beyond what the tool returns. If a quote isn't in the data, don't paraphrase from memory.
- If the result set is huge (50+ calls with mentions), summarize themes from the top 10–15 highest-mention calls and tell the user how many you condensed.
- If a search returns 0 hits, suggest 2-3 alternative keyword spellings before giving up.

## Always end with suggested next questions

After every response, append a **`### Suggested next questions`** section with 3–5 concrete follow-up prompts the user can click in Cowork. Pick suggestions based on what surfaced.

**After a keyword/theme analysis:**
- `/gong-salesforce-analysis Of these accounts, who is paying vs prospect?`
- `/gong-analysis Same theme but speaker_role="rep" — how are reps responding`
- `/gong-analysis Trend this keyword over the past 6 months`
- `/gong-analysis Pull the full transcripts for the top 3 calls`

**After a competitive mention analysis:**
- `/gong-salesforce-analysis Are these accounts in active opps? What stage?`
- `/gong-analysis How are reps positioning us against this competitor (rep speakers)`
- `/gong-analysis Same competitor, prior quarter — is mention rate growing`

**After a feature-request analysis:**
- `/gong-salesforce-analysis Size the demand: ARR + pipeline tied to these accounts`
- `/gong-analysis Filter to enterprise calls only (account size signal in participants)`
- `/gong-analysis Same theme but past 30 days — is it intensifying`

**After a "what are customers saying" digest:**
- `/gong-analysis Same window, but pricing-related quotes`
- `/gong-analysis Top topics by Gong-AI tagging this month`
- `/gong-analysis Calls with longest customer talk-time (engagement signal)`

If a search returned 0 hits, suggest broader keyword variants in the next questions.

## Common pitfalls

- Don't use `search_transcripts` when the user wants insights — it returns shallow matches without context. Use `get_keyword_context` instead.
- Don't filter `external_only=False` for sales analysis without explicit reason — it'll pollute results with internal syncs.
- Don't trust `speaker_role="prospect"` blindly without affiliation — verify the tool returned affiliation data; if "Unknown" dominates, the parties endpoint failed and you should warn the user.
