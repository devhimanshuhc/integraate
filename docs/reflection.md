---
title: Reflection
description: What I'd build with three months, where the prototype breaks at scale, and what I think is underestimated.
order: 4
---

# Reflection

## What you would build differently with 3 months instead of 12 hours

I'd build the three assistants and a proper review queue, because the engine already gets the numbers right and the gaps are all judgement.

- **The assistants**, each tested against this pack's traps before it ships: mapping proposals (`IN-GST-ITC`), journal review (JE-012) and a read-only explainer.
- **A review app instead of a JSON file.** Today a reviewer edits `review/overrides.json` by hand; I'd add approvals, a second signature above a threshold, and a change history.
- **Intercompany matched pair by pair.** It is matched group-wide by account today (`ic_eliminate.py:183`), which only works because the US and the UK are the only pair.
- **More than one year.** The year is fixed at FY2024 (`period.py:8-9`), and opening equity comes from a file rather than last year's run.

## Where your prototype would break at scale (thousands of accounts, dozens of entities)

The arithmetic would hold. What breaks is anything I wrote for exactly this pack.

| What breaks | Where | Why |
|---|---|---|
| Adding an entity | `pack.py:24`, `load/reference.py:126` | Only the 15 files the PDF lists are read, so a fourth TB means a code change |
| Duplicate checking | `journal_rules.py:216` | Each journal is compared with every earlier one: 20 journals is 190 comparisons, 10,000 is about 50 million |
| Intercompany | `ic_transit.py:17-18` | Four fixed group accounts and one group-wide match can't say which pair of dozens disagrees |
| Acquisitions | `acquisition.py:57` | One note, one acquired company, parsed from one layout |
| Mapping checks | `mapping.py:79` | A bad mapping is caught only when its name exactly matches another group account; most won't |
| Source rows | `output/consolidated_tb.csv` | Each balance lists every source row in one cell, unreadable at thousands of rows |

## One thing about this problem you think we are underestimating

How much of the result is accounting judgement that nobody wrote down. `group_policies.md` has seven rules for three companies, and I still had to choose in eight places it is silent (`DECISIONS.md`). Each choice moves a figure:

- NCI's share of India's translation loss: 21,648.85
- who owns the intercompany leftover: 1,966.21
- whether JE-012 posts: 1,850,000 INR
- checking sub-ledgers before or after journals: a gap of 45,000 or 35,600

None of these is arithmetic, and no test can say which answer is right. With dozens of entities these silent points multiply, and the risk becomes a judgement an engineer made once that no accountant saw. I'd record every such choice as a decision with an owner, as the overrides file does for corrections.
