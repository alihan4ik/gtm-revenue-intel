#!/usr/bin/env python3
"""
install_skills.py — Register GTM Revenue Intel skills into Claude Desktop / Cowork.

Run once per machine (the setup script calls this automatically):
    python3 install_skills.py

What it does:
  1. Finds all skills-plugin registries in ~/Library/Application Support/Claude/ (Mac)
     or %APPDATA%/Claude/ (Windows)
  2. Adds the 14 revenue-intel skills to each registry's manifest.json
  3. Copies each SKILL.md to the right location inside the registry
  4. Creates ~/.claude/skills/ entries for Claude Code CLI too
"""

import json
import shutil
import sys
import platform
from datetime import datetime, timezone
from pathlib import Path

SKILLS = [
    {
        "skillId": "gong-analysis",
        "name": "gong-analysis",
        "description": (
            "GONG-ONLY analysis — call transcripts, customer quotes, conversation themes. "
            "No Salesforce data, no deal/opp filtering. Triggers on questions like "
            '"pull insights about X from Gong", "show me calls mentioning Y", '
            '"how often do customers ask about X", "find quotes about ROI", "what are '
            'prospects saying about pricing". DO NOT use this skill if the user wants to '
            "know which deals are tied to mentions or which accounts are paying — use "
            "gong-salesforce-analysis instead."
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "salesforce-analysis",
        "name": "salesforce-analysis",
        "description": (
            "SALESFORCE-ONLY analysis — no Gong calls, no transcripts. Pulls deal, "
            "opportunity, account, pipeline, churn, renewal, ARR, win rate, and competitive "
            "data from your CRM. Uses custom fields configured in sf-sibling-mcp/server.py. "
            'Triggers on questions like "opportunities closed in April", "show me lost '
            'deals", "pipeline this quarter", "renewal risk this month". DO NOT use if '
            "the user wants to know WHY deals were won/lost — use salesforce-gong-analysis."
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "salesforce-gong-analysis",
        "name": "salesforce-gong-analysis",
        "description": (
            "CROSS-SYSTEM (SF → Gong) analysis. Use ONLY when the user wants to understand "
            "WHY deals were won/lost/churned by reading actual call conversations. Triggers "
            'on "why did we lose", "post-mortem", "what did churned customers say", "deal '
            'review with call evidence", "competitive teardown". DO NOT use for plain CRM '
            "listings — those go to salesforce-analysis. The user must want BOTH numbers "
            "AND verbatim conversation evidence."
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "gong-salesforce-analysis",
        "name": "gong-salesforce-analysis",
        "description": (
            "CROSS-SYSTEM (Gong → SF) analysis. Use ONLY when starting from a "
            "call/conversation theme and EXPLICITLY needing SF deal/account context. "
            'Triggers on "customers asking for X — are they paying", "size demand", '
            '"which accounts mention competitor Y", "feature requests + ARR tied to them". '
            'DO NOT use for plain call analysis — those go to gong-analysis. The user must '
            "want BOTH conversation themes AND deal/account dollars."
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "leadership-brief",
        "name": "leadership-brief",
        "description": (
            "EXEC SUMMARY for CEO / Head of Sales / Head of CS / VPs. One-page strategic "
            "brief covering bookings, win rate, churn, renewal risk, top win/loss reasons, "
            "and top customer themes from calls. Use ONLY when the user wants a "
            "high-level / leadership / exec / board / strategic view. DO NOT use for "
            "personal pipeline reviews — those go to /ae-pipeline-review or /csm-account-health."
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "ae-pipeline-review",
        "name": "ae-pipeline-review",
        "description": (
            "PERSONAL pipeline review for an Account Executive. Filters to opps the user "
            "OWNS — their open pipeline, slipping deals, upcoming closes, calls they "
            'recently had. Use ONLY when an AE asks about their week, their deals, their '
            'pipeline (e.g. "my pipeline", "my deals slipping", "what should I work on '
            'this week"). DO NOT use for leadership / aggregate views.'
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "csm-account-health",
        "name": "csm-account-health",
        "description": (
            "PERSONAL account-health view for a Customer Success Manager. Filters to "
            "accounts the user OWNS — renewal risk, low engagement signals, recent "
            "customer complaints, expansion opportunities. Use ONLY when a CSM asks about "
            'their book ("my accounts", "my customers at risk", "renewal risk on my '
            'accounts"). DO NOT use for leadership views or AE pipeline.'
        ),
        "creatorType": "user",
        "enabled": True,
    },
    {
        "skillId": "product",
        "name": "product",
        "description": (
            "PRODUCT TEAM view — weekly digest of feature requests, pain points, and "
            "use cases from customer calls in Gong. Use when a Product Manager asks about "
            "what customers are saying about your product, what FRs are coming up, or "
            "what pain points are emerging. Triggers on 'weekly FR digest', 'product "
            "feedback this week', 'what are customers asking about', 'top FRs from calls'."
        ),
        "creatorType": "user",
        "enabled": True,
    },
]

SCRIPT_DIR = Path(__file__).parent.resolve()
SKILLS_SRC_DIR = SCRIPT_DIR / "skills"

IS_WINDOWS = platform.system() == "Windows"
if IS_WINDOWS:
    CLAUDE_SUPPORT = Path.home() / "AppData" / "Roaming" / "Claude"
else:
    CLAUDE_SUPPORT = Path.home() / "Library" / "Application Support" / "Claude"

SKILLS_PLUGIN_ROOT = CLAUDE_SUPPORT / "local-agent-mode-sessions" / "skills-plugin"
CLAUDE_CODE_SKILLS = Path.home() / ".claude" / "skills"


def find_registry_leaves() -> list:
    if not SKILLS_PLUGIN_ROOT.exists():
        return []
    return [p.parent for p in SKILLS_PLUGIN_ROOT.rglob("manifest.json")]


def update_manifest(manifest_path: Path, now_iso: str) -> None:
    data = json.loads(manifest_path.read_text())
    existing_ids = {s["skillId"] for s in data.get("skills", [])}
    added = 0
    for skill in SKILLS:
        if skill["skillId"] not in existing_ids:
            data.setdefault("skills", []).append({**skill, "updatedAt": now_iso})
            added += 1
        else:
            for s in data["skills"]:
                if s["skillId"] == skill["skillId"]:
                    s["description"] = skill["description"]
                    s["updatedAt"] = now_iso
    data["lastUpdated"] = int(datetime.now(timezone.utc).timestamp() * 1000)
    manifest_path.write_text(json.dumps(data, indent=2, ensure_ascii=False))
    print(f"  manifest updated — {added} new, {len(SKILLS) - added} refreshed  ({manifest_path})")


def copy_skill_files(registry_dir: Path) -> None:
    skills_dst = registry_dir / "skills"
    skills_dst.mkdir(exist_ok=True)
    for skill in SKILLS:
        sid = skill["skillId"]
        src = SKILLS_SRC_DIR / sid / "SKILL.md"
        if not src.exists():
            print(f"  WARNING: {src} not found — skipping")
            continue
        dst_dir = skills_dst / sid
        dst_dir.mkdir(exist_ok=True)
        shutil.copy2(src, dst_dir / "SKILL.md")
        print(f"  copied {sid}/SKILL.md")


def install_claude_code_skills() -> None:
    CLAUDE_CODE_SKILLS.mkdir(parents=True, exist_ok=True)
    for skill in SKILLS:
        sid = skill["skillId"]
        src = SKILLS_SRC_DIR / sid / "SKILL.md"
        if not src.exists():
            continue
        dst_dir = CLAUDE_CODE_SKILLS / sid
        dst_dir.mkdir(exist_ok=True)
        shutil.copy2(src, dst_dir / "SKILL.md")
    print(f"  Claude Code skills installed → {CLAUDE_CODE_SKILLS}")


def main() -> None:
    now_iso = datetime.now(timezone.utc).isoformat()

    missing = [s["skillId"] for s in SKILLS if not (SKILLS_SRC_DIR / s["skillId"] / "SKILL.md").exists()]
    if missing:
        print(f"ERROR: SKILL.md files missing for: {missing}")
        sys.exit(1)

    leaves = find_registry_leaves()
    if not leaves:
        print("WARNING: No Cowork skills-plugin registry found.")
        print("         Skills will still be installed for Claude Code CLI.")
    else:
        print(f"\nFound {len(leaves)} skills-plugin registry/registries:")
        for leaf in leaves:
            print(f"\n  Registry: {leaf}")
            update_manifest(leaf / "manifest.json", now_iso)
            copy_skill_files(leaf)

    print("\nInstalling for Claude Code CLI:")
    install_claude_code_skills()
    print("\nDone. Restart Claude Desktop to pick up the changes.")


if __name__ == "__main__":
    main()
