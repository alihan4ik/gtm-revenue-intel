# GTM Revenue Intel

A Gong + Salesforce MCP stack with 14 pre-built AI skills for revenue teams — built to run entirely on your own machine with your own credentials.

**What you get:**
- **Gong MCP** — keyword search, transcript analysis, speaker attribution, SQLite caching
- **Salesforce Analytics MCP** — win/loss, churn, pipeline, and renewal tools
- **8 Skills** — ready-to-use slash commands for AEs, CSMs, product, and leadership

**Safe for strict security laptops** — no global installs, no admin rights, no shared credentials. All dependencies run in isolated Python virtual environments on your own machine.

---

## Quick start

### Mac
```bash
bash setup-mac.sh
```

### Windows (PowerShell)
```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.\setup-windows.ps1
```

---

## Prerequisites

| Tool | Where to get it | Required? |
|---|---|---|
| Python 3.10+ | python.org/downloads | ✅ Required |
| Salesforce CLI (`sf`) | developer.salesforce.com/tools/salesforcecli | ✅ Required |
| Claude Desktop | claude.ai/download | For Cowork skills |
| Claude Code CLI | `npm install -g @anthropic-ai/claude-code` | For CLI use |

After installing `sf`, authenticate once:
```bash
sf org login web
```

---

## Folder structure

```
gtm-revenue-intel/         ← this folder (put in ~/Claude Code/)
├── setup-mac.sh
├── setup-windows.ps1
├── install_skills.py
├── warm-up-prompt.txt
├── gong-mcp/
│   ├── server.py          ← Gong MCP (10 tools)
│   ├── requirements.txt
│   └── .env.template      ← Copy to .env and fill in your Gong keys
├── sf-sibling-mcp/
│   ├── server.py          ← Salesforce MCP (7 tools)
│   └── requirements.txt
└── skills/                ← 8 skill SKILL.md files
    ├── gong-analysis/
    ├── salesforce-analysis/
    ├── salesforce-gong-analysis/
    ├── gong-salesforce-analysis/
    ├── leadership-brief/
    ├── ae-pipeline-review/
    ├── csm-account-health/
    └── product/
```

---

## After setup

1. **Restart Claude Desktop**
2. **Warm up permissions** — paste `warm-up-prompt.txt` into a new Cowork session, click "Allow always" on every popup (~16 total, ~1 minute). After this, no more permission prompts.
3. **Test it** (run these in a new Cowork or Claude Code session):
   ```
   /gong-analysis Show me what customers mentioned most this quarter
   /salesforce-analysis Show me lost deals in the last 90 days
   /leadership-brief Give me a top-line revenue summary
   ```

---

## Customizing for your Salesforce org

Your org's custom field names go in `sf-sibling-mcp/server.py` at the top, in the `CUSTOMIZE` block:

```python
FIELD_LOSS_REASON        = "Loss_Reason__c"
FIELD_COMPETITION        = "Competition__c"
FIELD_SUBSCRIPTION_PLAN  = "Subscription_Plan__c"
# etc.
```

To find your field names: **SF Setup → Object Manager → Opportunity → Fields & Relationships** → copy the "Field Name" column. Set any field to `None` to exclude it.

After editing, restart the MCP server (restart Claude Desktop).

## Skills reference

| Skill | What it does | Who uses it |
|---|---|---|
| `/gong-analysis` | Call transcripts, quotes, conversation themes | Anyone |
| `/salesforce-analysis` | CRM deals, pipeline, churn, renewals | Anyone |
| `/salesforce-gong-analysis` | WHY deals were won/lost (SF + calls) | AE, leadership |
| `/gong-salesforce-analysis` | Size demand from call themes | PM, leadership |
| `/leadership-brief` | One-page exec brief | Leadership |
| `/ae-pipeline-review` | Personal AE pipeline review | AE |
| `/csm-account-health` | Personal CSM book health | CSM |
| `/product` | Weekly FR/pain-point digest from calls | PM |

---

## Troubleshooting

**"MCP server not found"** — Restart Claude Desktop after running the setup script.

**"sf: command not found"** — Close all terminal windows, open a new one, try again. If still failing, reinstall Salesforce CLI.

**"Python 3.x.x is too old"** — Download Python 3.10+ from python.org and restart your terminal.

**"Gong credentials invalid"** — Delete `gong-mcp/.env` and re-run the setup script to re-enter credentials.

**"No Salesforce org found"** — Run `sf org login web` to authenticate, then re-run setup.

**Skills not showing in Cowork** — Run `python3 install_skills.py` (Mac) or `python install_skills.py` (Windows) and restart Claude Desktop.
