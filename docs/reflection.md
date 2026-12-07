---
title: Reflection
description: What I'd build with three months, where the prototype breaks at scale, and what I think is underestimated.
order: 4
---

# Reflection

## What you would build differently with 3 months instead of 12 hours

Judgement, not arithmetic. The engine already gets the numbers right.

- **A real eval set.** The agent is scored on 6 items from one pack (`VALIDATION.md`). I'd want hundreds across many packs.
- **A discovery pass** for problems no rule covers.
- **A review app** with a second signature above a threshold.
- **Intercompany matched pair by pair**, not group-wide (`ic_eliminate.py:183`).

## Where your prototype would break at scale (thousands of accounts, dozens of entities)

The arithmetic holds. What breaks is code written for this pack.

| What breaks | Where | Why |
|---|---|---|
| Adding an entity | `pack.py:24` | Only the 15 files the PDF lists are read |
| Duplicate checking | `journal_rules.py:216` | Each journal is compared with every earlier one. 10,000 journals is about 50 million comparisons |
| Intercompany | `ic_transit.py:17-18` | Fixed group accounts can't say which of dozens of pairs disagrees |
| The review agent | `review_agent/review.py` | One model call and one approval per flagged item |

## One thing about this problem you think we are underestimating

How much of the result is accounting judgement nobody wrote down. `group_policies.md` is silent in eight places I had to decide (`DECISIONS.md`). Each moves a figure. Two are NCI's share of India's translation loss (21,648.85) and who owns the intercompany leftover (1,966.21). A third is whether JE-012 posts (1,850,000 INR). No test can say which answer is right. At dozens of entities these multiply. So I'd record every such choice as a decision with an owner, as the overrides and approvals do.
