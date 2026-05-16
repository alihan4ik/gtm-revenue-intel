---
name: salesforce-analysis
description: SALESFORCE-ONLY analysis — no Gong calls, no transcripts. Pulls deal, opportunity, account, pipeline, churn, renewal, ARR, win rate, and competitive data from your CRM. Uses custom fields configured in sf-sibling-mcp/server.py. Triggers on questions like "opportunities closed in April", "show me lost deals", "pipeline this quarter", "renewal risk this month", "accounts on Growth plan". DO NOT use this skill if the user wants to know WHY deals were won/lost or what was discussed in calls — use salesforce-gong-analysis instead.
---

# Salesforce Analysis Skill

> **🚫 SCOPE — Salesforce only.** This skill must NOT call any `mcp__gong__*` tools. If the user's question requires reading call content, recommend they use `/salesforce-gong-analysis` instead.

You have access to two Salesforce MCP servers: the official `Salesforce-DX` (for raw SOQL and metadata) and a custom `salesforce-analytics` sibling with opinionated business-logic tools.

## When to use this skill vs other skills

| Question | Use |
|---|---|
| "Opportunities closed in April" | **this skill** |
| "Show me lost deals over $25k" | **this skill** |
| "What's our pipeline by stage?" | **this skill** |
| "Renewal risk this month" | **this skill** |
| "WHY did we lose those deals?" | `salesforce-gong-analysis` (needs call content) |
| "What did churned customers complain about?" | `salesforce-gong-analysis` |
| "What are customers saying about pricing?" | `gong-analysis` (calls only) |

**Rule of thumb:** numbers, lists, or filtering from CRM → use this skill. *Why* or *what was said* → cross-system skill.

## Tools — prefer the sibling for business questions

- `mcp__salesforce-analytics__get_closed_deals` — won/lost opps with custom fields (loss reason, competition, account domain for Gong matching)
- `mcp__salesforce-analytics__get_account_summary` — full 360 on an account (record + all opps + contacts + tasks + subscription plan)
- `mcp__salesforce-analytics__get_stalled_opps` — open pipeline with no recent activity
- `mcp__salesforce-analytics__get_churned_accounts` — closed-lost + no won + no open opp
- `mcp__salesforce-analytics__get_renewal_risk` — subscription plan + contract end < N days + no open renewal opp
- `mcp__salesforce-analytics__soql_query` — escape hatch for arbitrary SOQL

Fall back to `Salesforce-DX` (`run_soql_query`) only when the sibling tools don't fit.

## Custom field reference

The sibling MCP is configured with your org's custom fields in `sf-sibling-mcp/server.py` (the `CUSTOMIZE` block at the top). Default field names — edit those constants for your org:

**Opportunity:**
- `Loss_Reason__c` — loss reason (picklist)
- `Competition__c` — competitors in the deal
- `Loss_Competition__c` — who you lost to
- `Type` — opportunity type / segment

**Account:**
- `Subscription_Plan__c` — current plan/tier
- `Type` — set to "Customer" on first closed-won
- `LastActivityDate` — engagement signal

To use different field names, update the constants in `sf-sibling-mcp/server.py` and restart the MCP server.

## How to use this skill

### Win/Loss analysis
1. `get_closed_deals(outcome="lost", days=90, min_amount=X)` — pull lost deals with loss reasons
2. Group by `loss_reason`, `competition`, `loss_competition`, and `subscription_plan`
3. Surface top 3 reasons by deal count *and* by dollar value (they're often different)
4. Flag deals where `loss_reason_details` reveals nuance the picklist doesn't

### Churn analysis
- Use `get_churned_accounts(days=180)`. Logic: account had a closed-lost opp in the window, AND no closed-won ever, AND no open opp.
- Group by `subscription_plan`, `industry`, and `loss_reason`.

### Renewal risk
- Use `get_renewal_risk(days_until_end=30)`. Surfaces plan-filtered accounts with contracts ending soon and no open renewal opp.
- For each high-risk account, check `last_activity_date` — accounts going dark 30+ days before renewal are highest risk.
- Pair with `get_account_summary` for full context on specific at-risk accounts.

### Pipeline health
- `get_stalled_opps(days_no_activity=21)` — at-risk pipeline
- For deeper analysis, use `soql_query` with custom filters on StageName, Amount, ForecastCategory, etc.

## Reporting format

Lead with the headline number (count + dollar amount). Break down by the most useful dimension (loss reason, plan, segment). End with named accounts/deals to action — never just statistics.

For churn/renewal: always include the account owner's name and email so the user can route directly.

## Always end with suggested next questions

After every response, append a **`### Suggested next questions`** section with 3–5 concrete follow-ups. Examples:

**After a closed-lost analysis:**
- `/salesforce-gong-analysis Why did we lose these specific deals — read the calls`
- `/salesforce-analysis Break down losses by Type=Enterprise vs Mid-Market`
- `/salesforce-analysis Same lost deals but show competition field`
- `/salesforce-analysis Compare Q1 vs Q2 loss reasons`

**After a churn analysis:**
- `/salesforce-gong-analysis What did churned customers complain about — pull call quotes`
- `/salesforce-analysis Same churned accounts grouped by industry`
- `/salesforce-analysis Stalled opps from accounts the same owner manages`

**After a pipeline view:**
- `/salesforce-analysis Stalled opps with no activity in 21+ days`
- `/salesforce-analysis Forecast value by close month`
- `/salesforce-analysis Pipeline by Owner.Name`

## Common pitfalls

- `Account.Type = 'Customer'` doesn't mean active — it's set on first closed-won and never updated. Use your subscription plan field for current state.
- The standard `Contract` object may or may not be the source of truth for renewal dates — if `get_renewal_risk` returns an error, use `soql_query` with whatever custom renewal field your org uses.
- For SOQL string escaping, single quotes need `\\'` not `\'`.
