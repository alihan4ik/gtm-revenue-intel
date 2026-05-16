---
name: ae-pipeline-review
description: PERSONAL pipeline review for an Account Executive. Filters to opps the user OWNS — their open pipeline, slipping deals, upcoming closes, calls they recently had. Use ONLY when the user is an AE asking about their week, their deals, their pipeline (e.g. "my pipeline", "my deals slipping", "what should I work on this week", "AE review"). DO NOT use for leadership / aggregate views — that's /leadership-brief. DO NOT use for CS / renewals — that's /csm-account-health.
---

# AE Pipeline Review Skill (Account Executive)

> **🎯 Audience.** A single AE asking about their own book. ALL queries filter by `Owner.Id = currentUser`. Output is "what to focus on this week" — actionable, ordered by priority.

> **🚫 SCOPE.** Personal pipeline only. Do NOT show team aggregates or other AEs' deals.

## Step 0 — Detect the current user (always first)

Call `mcp__salesforce-analytics__get_current_user`. Capture:
- `id` → use as Owner Id in SOQL
- `email` → for cross-system matching
- `name` → for the header
- `detected_role` → if not `"ae"`, gently note and offer to switch

## The review — all queries scoped to this user

### 1. Open opportunities

```sql
SELECT Id, Name, Account.Name, Amount, CloseDate, StageName,
       LastActivityDate, ForecastCategoryName, Type
FROM Opportunity
WHERE Owner.Id = '<user_id_from_step_0>'
  AND IsClosed = FALSE
ORDER BY CloseDate ASC
```

Bucket into:
- **Closing this week** (CloseDate within 7 days)
- **Closing this month** (CloseDate within 30 days)
- **Slipping** (LastActivityDate older than 21 days OR null)
- **Out months** (CloseDate > 30 days, healthy activity)

### 2. Recent calls on top accounts

For the top 5 by-amount open opps, pull the most recent call:

`mcp__gong__find_calls_by_account(account=<account_domain>, days=60)` per top opp.
Then `mcp__gong__get_call_brief(call_id=<latest>)` for context.

### 3. Stalled deals

```sql
SELECT Id, Name, Account.Name, Amount, StageName, LastActivityDate
FROM Opportunity
WHERE Owner.Id = '<user_id>'
  AND IsClosed = FALSE
  AND (LastActivityDate < LAST_N_DAYS:21 OR LastActivityDate = NULL)
  AND Amount > 0
ORDER BY Amount DESC
```

## Output format — your week ahead

```
# Your Pipeline — [User Name], [Date]

## 🔥 Closing this week ([n] deals, $[total])
| Account | Stage | Amount | Close | Last Activity | Last Call Summary |
|---|---|---|---|---|---|

## 📅 Closing this month ([n] deals, $[total])
[same table format]

## ⚠️ Slipping — needs your attention ([n] deals, $[total])
[deals with no activity in 21+ days, ordered by Amount DESC]

## 📊 Pipeline summary
- Total open: $[total] across [n] deals
- This-quarter close: $[total] (forecast)
- Slipping %: [n / total]

## 💡 Top 3 actions for this week
1. [Specific action — "Send pricing follow-up to <Account> — last conversation 12 days ago"]
2. [Specific action]
3. [Specific action]
```

## Suggested next questions

- `/ae-pipeline-review Show only deals with CloseDate this quarter`
- `/salesforce-gong-analysis Why am I losing — pull calls from my closed-lost in last 60 days`
- `/gong-analysis What did <top account> say in their last call — pull full brief`
- `/ae-pipeline-review What's the #1 thing I should work on tomorrow`

## Common pitfalls

- Don't show team aggregates
- Don't show other AEs' deals even if they appear in the data
- For Gong call briefs, only pull for the top 5 deals
- `LastActivityDate = NULL` means stale, not fresh — null usually means no logged activity
