---
name: gong-salesforce-analysis
description: CROSS-SYSTEM (Gong → SF) analysis. Use ONLY when starting from a call/conversation theme and EXPLICITLY needing to attach SF deal/account context. Triggers on "customers asking for X — are they paying", "size demand", "which accounts mention competitor Y", "feature requests + ARR tied to them". DO NOT use for plain call analysis ("how often is X mentioned") — those go to gong-analysis. DO NOT use for plain CRM listings — those go to salesforce-analysis. The user must want BOTH conversation themes AND deal/account dollars attached.
---

# Gong → Salesforce Cross-System Analysis

The flow is: **Gong reveals what customers are saying → SF reveals who they are commercially → you size the opportunity.**

## When to use this skill (vs the other direction)

- Use **this skill** when the question starts in conversations: "what are customers asking about lately", "which feature requests are coming up", "ROI signals in calls"
- Use **salesforce-gong-analysis** when the question starts in deals: "why did we lose", "churn analysis", "renewal triage"

## Step 0 — Always ask for clarification (if not specified)

If the user hasn't pinned down BOTH speaker and time window, pause and ask BOTH at once:

> Quick clarification before I run this:
>
> **1. Who do you want to hear from?**
> - **A)** Prospects / customers only *(external)*
> - **B)** Your team only *(internal)*
> - **C)** Both
> - **D)** Specifically AEs *(narrows B by title)*
> - **E)** Specifically CSMs *(narrows B by title)*
>
> **2. What time window?**
> - **1)** This week *(7 days)*
> - **2)** Last month *(30 days)*
> - **3)** This quarter to date
> - **4)** Last quarter *(previous full Q)*
> - **5)** Year to date
> - **6)** Last 12 months
> - **7)** Custom — give me the date range
>
> Reply like **"A 3"** or **"prospects, last quarter"** — default is **A + 3**.

Skip if the user pre-answered. Translate: A → `speaker_role="prospect"`, B/D/E → `"rep"`, C → `"any"`.

## The standard playbook

### Pattern 1: Demand signal sizing

You found N customers asking for feature X. Now: who are they, are they paying, what's their ARR?

1. **Find the calls in Gong**
   `mcp__gong__get_keyword_context(keywords=["feature x", "synonym 1", "synonym 2"], days=90, speaker_role="prospect")`
   Extract unique account names + email domains from participants.

2. **For each unique account, pull SF context**
   `mcp__salesforce-analytics__get_account_summary(account_name=<name>)`
   Returns: subscription plan, all opps (open + closed), revenue, owner

3. **Bucket by commercial status**
   - Active customers (subscription_plan set, type=Customer): existing demand → product roadmap priority
   - Open opportunities (any IsClosed=FALSE opp): demand-as-requirement → could unblock deals
   - Closed-lost (no current opp): missed opportunities → re-engagement candidates
   - Cold/unknown: lower-priority signal

4. **Output**: total demand count + total $ tied to it (sum open opp amounts + ARR of asking customers)

### Pattern 2: Competitive intelligence

1. `mcp__gong__get_keyword_context(keywords=["[competitor]"], days=120, speaker_role="any")`
2. Extract account names → `get_account_summary` to check opp status
3. Cross-reference: `mcp__salesforce-analytics__get_closed_deals(outcome="lost", days=120)` — filter where competition mentions that competitor
4. Output: how often the competitor comes up vs how often you lose to them. The gap shows where you're winning despite mentions vs losing because of them.

### Pattern 3: Pricing & packaging signals

1. `mcp__gong__get_keyword_context(keywords=["pricing", "expensive", "budget", "cost", "tier", "plan", "package", "discount"], days=90, speaker_role="prospect")`
2. Extract accounts → `get_account_summary` for each — capture `subscription_plan`, employees, revenue, current Type
3. Pivot: pricing complaints by current plan tier
4. Cross-reference with `get_closed_deals(outcome="lost", days=90)` to see which pricing complaints killed deals

### Pattern 4: Feature ROI articulation

1. `get_keyword_context(keywords=["analytics", "ROI", "metrics", "measure", "dashboard"], speaker_role="prospect")`
2. Group quotes by which feature/value-driver was named
3. For each account, `get_account_summary` — check whether opp is moving (recent stage changes, recent activity)
4. Surface: features customers articulate ROI for vs features mentioned without ROI framing — the former close, the latter stall

## Critical handoffs

The join key is **account name OR email domain**. From `get_keyword_context`, each result includes `external_participants[].email`. Strip the domain and look up the account in SF by website match, or by name if the domain is generic (gmail.com, etc.).

`get_account_summary` does substring match on Account.Name — be tolerant with variants (Acme vs Acme Corp).

## Reporting format

```
[Feature/topic] is being raised in N calls across M unique accounts.

Commercial breakdown:
  - Active customers: A accounts ($X ARR)
  - Open opportunities: B accounts ($Y pipeline)
  - Closed-lost (re-engagement): C accounts
  - Cold/prospect: D accounts

Top voices (sharpest quotes from accounts with biggest commercial weight):
  1. [Account] ($Z) — [quote] — [date]

Recommended action: [based on which bucket dominates]
```

## Common pitfalls

- A single call has multiple participants — strip duplicates before enumerating "unique accounts"
- Gmail/personal email domains won't match SF accounts — flag those separately
- Prospect-side requests from active *customers* are highest-value signal. Don't lump them with prospect demand.
- Don't double-count: a customer mentioning a feature 5 times in one call = one account data point
