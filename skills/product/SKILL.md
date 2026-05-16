---
name: product
description: PRODUCT TEAM view — weekly digest of feature requests, pain points, and use cases from customer calls in Gong. Use when a Product Manager asks what customers are saying about your product, what feature requests are coming up, or what pain points are emerging. Triggers on "weekly FR digest", "product feedback this week", "what are customers asking about", "top FRs from calls", "what's top of mind for customers". DO NOT use for sales pipeline (/ae-pipeline-review), customer success (/csm-account-health), exec summary (/leadership-brief), or pure call analysis (/gong-analysis).
---

# Product Skill (Product Manager)

> **🎯 Audience.** Product Managers surfacing customer signal from calls each week.

> **⚙️ CONFIGURE:** Update the `keywords` list in Step 1 to match your product's terminology before first use.

## Step 0 — Role check

Call `mcp__salesforce-analytics__get_current_user`. If `detected_role` doesn't look like product, offer to switch to the appropriate skill. If user says continue, proceed.

## The weekly FR digest

Default to **trailing 7 days** unless the user specifies otherwise.

### Step 1 — Pull product-related call mentions

Update these keywords to match your product's surface area, then run:

```python
mcp__gong__get_keyword_context(
    keywords=[
        # CUSTOMIZE: Replace with keywords relevant to your product
        "your feature name", "your product area",
        "workflow", "integration", "export", "import",
        "performance", "slow", "broken", "wish it could",
        # Add more synonyms as needed
    ],
    days=7,
    speaker_role="prospect",
    external_only=True,
    context_sentences=3,
)
```

### Step 2 — Cluster mentions into three buckets

1. **Feature requests** — explicit asks ("can it do X?", "I wish it could", "we need this to support")
2. **Pain points** — frustration, blockers ("doesn't work for", "frustrating", "limited because")
3. **Workflow / use case descriptions** — context about what they're trying to do

Drive-by mentions with no substantive content go in a "low-signal mentions" count, not the main groupings.

### Step 3 — Rank within each bucket

Group by **theme** (not exact wording). Rank themes by **unique account count** — not raw mention count.

## Output format — weekly digest

```
# Product Customer Voice — Week of [date range]

## 📊 Summary
- N calls referenced [product area]
- M unique accounts (X customers, Y prospects)
- Z high-signal substantive mentions (excluding drive-bys)

## 🔧 Feature requests (top 3 by accounts)
### 1. [Theme] — [n] accounts
- "[Verbatim quote]" — [Speaker name, Account, Date]
- Why this matters: [1 sentence — what job is the user trying to do]

## ⚠️ Pain points (top 3 by accounts)
[same format]

## 💡 Use cases / workflow context (top 3 by accounts)
[same format]

## 🎯 What I'd take to product this week
- [1-3 concrete observations]
```

## Suggested next questions

- `/product Same digest but past 30 days — see if themes are intensifying`
- `/gong-analysis Trend "[top FR theme]" over the past 6 months`
- `/gong-salesforce-analysis For [top FR theme] — which accounts have open opps and how much $ is at stake`
- `/product Compare this week's FRs vs last week — what shifted`

## Common pitfalls

- **Don't paraphrase quotes** — verbatim or skip. Product needs the customer's exact words.
- **Account-level not mention-level** — one customer mentioning the same thing in 5 calls = one data point per theme.
- **Distinguish FRs from pain points** — "I wish I could do X" ≠ "X doesn't work".
- **Use the customer's framing for themes**, not internal product terminology.
- **Flag thin signal** — if you only got 3 mentions, say so up front.
