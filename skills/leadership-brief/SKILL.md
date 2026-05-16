---
name: leadership-brief
description: EXEC SUMMARY for CEO / Head of Sales / Head of CS / VPs. One-page strategic brief covering bookings, win rate, churn, renewal risk, top win/loss reasons, and top customer themes from calls. Use ONLY when the user explicitly wants a high-level / leadership / exec / board / strategic view (e.g. "leadership brief", "exec summary", "board prep", "what's the top-line"). DO NOT use for personal pipeline reviews — those go to /ae-pipeline-review or /csm-account-health.
---

# Leadership Brief Skill (CEO / Head of Sales / Head of CS / VP)

> **🎯 Audience.** Leadership only. Sees ALL data — no per-user filtering. Strategic, aggregate, KPI-first.

> **🚫 SCOPE.** Orchestrates the data-layer skills — does not invent new tools. Aggregate, summarize, surface patterns.

## Step 0 — Detect role first

Call `mcp__salesforce-analytics__get_current_user`. If `detected_role` is `"ae"` or `"csm"`, gently note this is a leadership view and offer to switch:

> "Looks like your title is `<Title>` — this is the leadership/exec view (sees all data). For your personal pipeline, try `/ae-pipeline-review` (AE) or `/csm-account-health` (CSM). Continue here?"

If user says continue, proceed. If `detected_role` is `"leadership"` or `"unknown"`, proceed silently.

## The brief — pull these in parallel

Time window defaults to **trailing 90 days** unless the user specifies otherwise.

### KPI block (Salesforce only)

1. `mcp__salesforce-analytics__get_closed_deals(outcome="won", days=90)` — bookings + won-deal count
2. `mcp__salesforce-analytics__get_closed_deals(outcome="lost", days=90)` — win rate denominator + top loss reasons
3. `mcp__salesforce-analytics__get_renewal_risk(days_until_end=30)` — high-risk count
4. `mcp__salesforce-analytics__get_stalled_opps(days_no_activity=21, min_amount=25000)` — at-risk pipeline $
5. `mcp__salesforce-analytics__get_churned_accounts(days=90)` — recent churn count

### Theme block (Gong only)

6. `mcp__gong__get_top_topics(days=90)` — what's coming up most in conversations
7. *Optional:* `mcp__gong__find_topic_trends(keywords=[<top-1 topic>], bucket="month")` — is it accelerating

## Output format — strict 1-page exec brief

```
# Leadership Brief — [Date range]

## Bookings
- Won deals: $[total] across [count] deals
- Win rate: [won / (won + lost)]% (over [n] decided)
- Top winning segment: [Type] ($[amount])

## Lost & At-Risk
- Lost deals: $[total] across [count]
- Top 3 loss reasons (by deal count):
  1. [reason] — [n] deals, $[total]
  2. [reason] — [n] deals, $[total]
  3. [reason] — [n] deals, $[total]
- Top competitor we're losing to: [name] ([n] losses)

## Pipeline Health
- High-risk renewals (next 30d): [n] accounts, $[ARR exposure]
- Stalled enterprise pipeline (21+ days no activity): $[total]
- Churned accounts last 90d: [n]

## Strategic Themes (from calls)
- Top customer themes (Gong tagged):
  1. [topic] — [n] calls
  2. [topic] — [n] calls
  3. [topic] — [n] calls
- Notable trend: [if a single topic is clearly intensifying]

## What I'd watch / take to the team
- [1-3 concrete strategic observations]
```

Keep it dense. No fluff. Every number should fit on one screen.

## Suggested next questions

- `/salesforce-analysis Compare Q-to-date vs prior quarter — same KPIs`
- `/salesforce-gong-analysis Why are we losing to [top competitor] — read the calls`
- `/salesforce-analysis Win rate by segment (Type) and rep (Owner)`
- `/gong-analysis Trend "[top theme]" over the past 6 months`
- `/leadership-brief Same brief but for the past 30 days only`

## Common pitfalls

- Don't drown in deal-level detail — leadership wants signal, not transactions
- If a percentage looks weird (e.g. 0% win rate), note the denominator — small samples mislead
- Don't recommend tactical actions ("call this account") — those belong in AE/CSM views
- If a number is surprising, flag it with "▲" or "▼" so the leader notices
