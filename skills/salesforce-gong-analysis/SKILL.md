---
name: salesforce-gong-analysis
description: CROSS-SYSTEM (SF → Gong) analysis. Use ONLY when the user explicitly wants to understand WHY deals were won/lost/churned by reading actual call conversations. Triggers on "why did we lose", "post-mortem", "what did churned customers say", "deal review with call evidence", "competitive teardown". DO NOT use for plain CRM listings ("show me lost deals", "opportunities closed in April") — those go to salesforce-analysis. DO NOT use for pure call analysis — those go to gong-analysis. The user must want BOTH the numbers AND verbatim conversation evidence.
---

# Salesforce → Gong Cross-System Analysis

The flow is always: **CRM identifies the deals/accounts → Gong reveals the conversations → you reason across both.**

## The standard playbook

### Pattern 1: Loss analysis (why did we lose these deals?)

1. **Pull lost deals from SF**
   `mcp__salesforce-analytics__get_closed_deals(outcome="lost", days=90, min_amount=25000)`
   Returns: account name, **account_domain**, loss_reason, competition, owner, primary contact

2. **For each deal, find the matching Gong calls**
   `mcp__gong__find_calls_by_account(account=<account_domain>, days=120)` — use the domain, not the name (more reliable). Search a longer window than the SF window since calls happen *before* close.

3. **Pull rich context for each call**
   `mcp__gong__get_call_brief(call_id=...)` — fast read on outcome and key points
   OR `mcp__gong__get_keyword_context(keywords=["price", "pricing", "expensive", "budget"], speaker_role="prospect")` for theme-specific analysis

4. **Synthesize**
   Group findings by `loss_reason` from SF, then cross-reference what was *actually said* in calls. Often the SF picklist says one thing and the call reveals another — surface that mismatch.

### Pattern 2: Churn root-cause

1. `mcp__salesforce-analytics__get_churned_accounts(days=180)` — accounts that went cold
2. For each, `find_calls_by_account` → `get_call_brief` for the most recent 2-3 calls
3. Look for: feature gaps, integration failures, pricing complaints, competitor switching language, low engagement signals (short calls, missed follow-ups)
4. Cluster by theme. Output: top 5 churn drivers, each backed by 2-3 verbatim quotes from named accounts.

### Pattern 3: Renewal at-risk triage

1. `mcp__salesforce-analytics__get_renewal_risk(days_until_end=45)`
2. For each high-risk account, `find_calls_by_account` for the past 90 days
3. Run `get_keyword_context(keywords=["renewal", "contract", "value", "ROI", "cancel", "switch"], speaker_role="prospect")`
4. Surface specific at-risk accounts with: who to contact (owner_email from SF), what they last said about value, recommended next action

### Pattern 4: Win analysis (what's making deals close?)

1. `get_closed_deals(outcome="won", days=90, segment="Enterprise")`
2. For each, find the call(s) closest to close date via `find_calls_by_account`
3. `get_call_brief` to extract winning moments — highlights and key points
4. Common thread: pricing flexibility, specific feature wins, champion behaviors, ROI articulation

## Critical handoffs between systems

The **account_domain** field from SF deals is the join key — feed it into `find_calls_by_account`. Gong matches against participant email domains, which is the most reliable identifier (more reliable than account name, which often has spelling variants).

If `find_calls_by_account` returns 0 results for a domain that should have calls, fall back to the account name. If still 0, check `Account.Website` in SF — sometimes domain is empty.

## Reporting format

```
[Headline finding — e.g., "12 of 18 lost enterprise deals cited pricing"]

Top patterns (ranked by frequency, then dollar value):
1. [Theme]
   - Evidence: [quote] — [Speaker, Account, Call date]
   - SF context: [what loss_reason said] vs [what call revealed]
   - Affected deals: [N deals, $X total]

[Per-deal table: Account | Amount | SF Loss Reason | Actual Call Theme | Owner]
```

Always end with concrete next actions tied to specific deals/accounts.

## Common pitfalls

- **Time alignment**: SF `CloseDate` and Gong call dates rarely match. Search a wider Gong window. Lost deals usually have their critical conversations 30-90 days before close.
- **Empty domains**: Some SF accounts have no Website. Fallback to account name match.
- **Speaker role**: `get_keyword_context` with `speaker_role="prospect"` excludes reps. For competitive analysis, also check `speaker_role="rep"` to see how your team positioned against competitors.
- **Don't trust SF loss reasons alone**: Picklist fields are often picked for hygiene. Free-text details and actual call content are richer signals.
