---
name: csm-account-health
description: PERSONAL account-health view for a Customer Success Manager. Filters to accounts the user OWNS — renewal risk, low engagement signals, recent customer complaints, expansion opportunities. Use ONLY when the user is a CSM asking about their book ("my accounts", "my customers at risk", "renewal risk on my accounts", "CSM review"). DO NOT use for leadership / aggregate views — that's /leadership-brief. DO NOT use for AE / sales pipeline — that's /ae-pipeline-review.
---

# CSM Account Health Skill (Customer Success Manager)

> **🎯 Audience.** A single CSM asking about their own book. ALL queries filter by `Account.OwnerId = currentUser`. Output is "which accounts need attention this week" — ranked by risk, with concrete next actions.

> **🚫 SCOPE.** Personal book only. Do NOT show team aggregates or other CSMs' accounts.

## Step 0 — Detect the current user (always first)

Call `mcp__salesforce-analytics__get_current_user`. Capture `id`, `email`, `name`, `detected_role`.

If `detected_role` suggests AE or leadership, offer to switch to the appropriate skill.

## The health check — queries scoped to this user's book

### 1. Account list with engagement signals

```sql
SELECT Id, Name, Website, Industry, Type,
       Subscription_Plan__c, NumberOfEmployees, AnnualRevenue,
       LastActivityDate, CreatedDate
FROM Account
WHERE OwnerId = '<user_id_from_step_0>'
  AND Type = 'Customer'
ORDER BY LastActivityDate ASC NULLS FIRST
```

*(Replace `Subscription_Plan__c` with your actual field name from sf-sibling-mcp/server.py)*

Accounts with no activity 30+ days go to the top of the at-risk list.

### 2. Renewal risk (their book only)

Use `mcp__salesforce-analytics__get_renewal_risk(days_until_end=60)` and post-filter client-side to accounts where `account_id` is in the user's list from step 1. For each at-risk account capture:
- `contract_end_date`
- `last_activity_date`
- `risk_flag` (HIGH if no open renewal opp)

### 3. Recent calls on top at-risk accounts

For the top 5 highest-risk accounts:

`mcp__gong__find_calls_by_account(account=<account_domain>, days=60)`

Then `mcp__gong__get_call_brief(call_id=<latest>)` for each.

Pull concerning quotes:
`mcp__gong__get_keyword_context(keywords=["cancel", "switch", "leaving", "frustrated", "not working", "broken", "alternative"], days=60, speaker_role="prospect")` — filter to this user's accounts.

### 4. Expansion candidates

```sql
SELECT Id, Name, Subscription_Plan__c, AnnualRevenue, NumberOfEmployees
FROM Account
WHERE OwnerId = '<user_id>'
  AND Type = 'Customer'
  AND Subscription_Plan__c IN ('Starter', 'Growth')
  AND LastActivityDate >= LAST_N_DAYS:30
```

*(Adjust plan tier values to match your org's subscription_plan field values)*

## Output format — book health

```
# Your Book — [User Name], [Date]

## 🚨 At-risk accounts ([n] flagged)

### [Account Name] — [Plan] — Renewal: [date] — Risk: HIGH/MED
- Last activity: [N] days ago
- Last call: [date] — [1-line brief]
- Concerning signal: [verbatim quote if any]
- Recommended action: [specific]

## ✅ Healthy book ([n] accounts)
- Total ARR managed: $[total]

## 🌱 Expansion candidates ([n])
| Account | Plan | Last Activity | Notes |

## 📋 This week's checklist
1. [Top at-risk action]
2. [2nd at-risk action]
3. [Expansion outreach]
```

## Suggested next questions

- `/csm-account-health Show full call summary for <top at-risk account>`
- `/gong-analysis What are my customers asking about most this quarter?`
- `/salesforce-gong-analysis What are common churn reasons in my book — read the calls`
- `/salesforce-analysis Stalled expansion opps in my book over $10k`

## Common pitfalls

- Don't show accounts the CSM doesn't own
- Treat `get_renewal_risk` output as a superset — always post-filter to this user's book
- Customer complaints from calls are HIGH-signal — always include verbatim quote + attribution
- Subscription plan being non-NULL doesn't always mean active — also check `LastActivityDate`
