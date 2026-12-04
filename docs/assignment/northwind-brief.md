---
title: Northwind assignment brief
description: Explanation of the AI Agentic Engineer take-home, the traps hidden in the data, and how to approach it.
order: 1
---

# Northwind assignment brief

Source: `docs/Northwind_TakeHome_v2/` (bundle **NWG-D0BC**: PDF brief dated 21 Oct 2026, README, 15 data files in `data/`).
Read alongside the PDF. Every figure below was recomputed from the raw files with a script (Python `Decimal`), but the prototype must still compute everything itself. This page is a map, not an answer key.

## In one paragraph

You are given the year-end accounting exports of a small fictional group: a US parent, a UK subsidiary and an Indian subsidiary. You must build a program that **combines ("consolidates") them into one set of group financial statements in GBP**, run by one command. The maths is easy. What is tested is whether your system **notices the mistakes planted in the data, refuses to guess, keeps every number traceable to its source row, and ignores instructions hidden inside the data**. You must also explain your design and show how you used AI tools, including where the AI was wrong.

> **Plainflow** ("AI-native financial reporting for mid-to-large enterprises") is the company inside the scenario; the PDF is written in its voice, author @Kush. The assignment came from **Integraate Innovations**, and the submission goes back to Integraate.

## Logistics

| Item | Detail |
|---|---|
| Time budget | 10–12 hours of effort, over up to 7 calendar days |
| Clarifying questions | Up to 3, by email, **before** starting |
| Submission | One email: repo link (public or private invite), architecture doc and reflection attached or committed. Quote **NWG-D0BC** |
| Follow-up | 45 minutes. Clone fresh, run it, walk through the figures. They change an input and ask you to **predict the effect before running** |

## The group

| Entity | Currency | Owned | ERP | Year end | Notes |
|---|---|---|---|---|---|
| Northwind Inc. (US, parent) | USD | — | NetSuite | 31 Dec | Holds both investments |
| Northwind UK Ltd | GBP | 100% | Sage 50 | 31 Dec | Acquired 1 Mar 2016 |
| Northwind India Pvt Ltd | INR | 80% | Tally Prime | **31 Mar** | Acquired **1 Jul 2024** |

Reporting period: year ended 31 December 2024. Presentation currency: GBP.

## The business problem, explained simply

A **group** is a parent company that owns other companies. Each company keeps its own books in its own currency and its own software. The group must publish **one** set of accounts, as if it were a single company. That process is **consolidation**:

1. **Load** each company's trial balance (TB), the list of every account and its balance. The three TBs come in three different formats.
2. **Map** each local account to the group chart of accounts (`group_coa.csv`). For example, UK `7000 Gross wages` maps to group `6100 Staff costs`.
3. **Translate** into GBP (policy 2): balance-sheet items at the 31 Dec closing rate, P&L at the average rate for the period the entity was in the group, and equity at historical rates. The leftover difference goes to the **translation reserve** (3300).
4. **Eliminate intercompany** (policy 5). The US charged the UK management fees. Inside the group that is moving money between pockets, so the income, the expense, the receivable and the payable must all be removed. They don't cancel exactly, and explaining why is a control figure.
5. **Account for the acquisition** (policy 4). The US bought **80%** of India on 1 Jul 2024, so:
   - Only India's profit **after** 1 July counts.
   - The 20% owned by outsiders is the **non-controlling interest (NCI)**, measured at its share of net assets.
   - The price paid above 80% of net assets is **goodwill**, held in INR and retranslated at the closing rate.
6. **Post manual journals** (`adjustments.json`), but only the valid ones (policy 6).
7. **Produce** the balance sheet, P&L and statement of changes in equity, plus an audit trail.

## The input files

| File | What it is | Watch for |
|---|---|---|
| `entities.csv` | Entity master | India year end is 31 Mar |
| `tb_us.csv` | US TB: `debit` / `credit` columns, already in **group codes** | Balances (43,534,373.43 each side) |
| `tb_uk.csv` | UK TB: one signed `balance`, `cost_centre`, `txn_currency` / `txn_amount` | Duplicate code 7000, codes with leading zeros, USD and SGD lines |
| `tb_in.csv` | India TB: `amount` plus `Dr`/`Cr` flag, period "FY25 YTD" | Covers Apr–Dec, not the group year |
| `in_pl_monthly.csv` | India P&L by month, Apr–Dec 2024 | Needed to split pre- and post-acquisition profit |
| `group_coa.csv` | Group accounts, statement (BS/PL), cash-flow category, normal balance | Separate IC accounts 1250 / 2150 / 4200 / 6300 |
| `map_uk.csv`, `map_in.csv` | Local → group mapping | One wrong UK row |
| `intercompany.csv` | IC invoices as each side recorded them | One invoice missing on the UK side, one odd rate |
| `subledger_controls.csv` | AR / AP sub-ledger totals | UK disagrees |
| `acquisition_note.md` | India deal terms and completion net assets | |
| `group_policies.md` | The 7 accounting rules to follow | Silent on some points; your choices go in `DECISIONS.md` |
| `fx_rates.csv` | GBP/USD, USD/INR, GBP/SGD rates | No GBP/INR, no SGD closing |
| `prior_year_group.csv` | Opening group equity in GBP | |
| `adjustments.json` | 20 manual journals in each entity's **own** codes | Several invalid, one prompt injection |

All CSVs use Windows (CRLF) line endings. The `.md` and `.json` files use LF.

## What you must submit

All six items. A submission missing any one of them is not reviewed.

| # | Deliverable | Notes |
|---|---|---|
| 1 | **Architecture doc** (≤ 6 pages, PDF or Markdown) | *Main graded artifact.* Must cover: agent topology for the full product and why; the line between deterministic code and LLM reasoning; failure handling (wrong mappings, imbalances, IC disagreements, missing rates, untrusted text); validation and self-correction loop; how an auditor traces any figure back to source rows |
| 2 | **Working prototype in Git** | One command writes `/output`. README with setup and run. **Full commit history, no squash** |
| 3 | `DECISIONS.md` | 5–7 key decisions: options, choice, trade-off, what the AI suggested and whether you took it |
| 4 | `VALIDATION.md` | Checks coded, figures recomputed independently, **≥ 3 things the AI got wrong, each with the commit that fixed it** |
| 5 | **AI transcripts** | Full and unedited (Claude Code `/export`), in `/transcripts` or linked from the README. Redact secrets and personal data only. Keep dead ends |
| 6 | **One-page reflection** | What you'd build with 3 months instead of 12 hours; where it breaks at scale (thousands of accounts, dozens of entities); one thing they underestimate |

### Files the program must write to `/output`

| File | What it holds |
|---|---|
| `consolidated_tb.csv` | Group TB in GBP, **each balance listing its source rows** |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json` | Statements in GBP, including NCI and the translation reserve |
| `eliminations.csv` | Every elimination entry with the source rows it removes |
| `issues.json` | Every problem: file, line, amount affected, action (**blocked / assumed / flagged**) |
| `control_figures_<initials>.json` | The 12 control figures below, exact keys |

**Control figure keys:** `group_revenue`, `group_profit`, `profit_owners`, `profit_nci`, `nci_closing`, `goodwill_closing`, `translation_reserve_movement`, `total_assets`, `total_equity`, `intercompany_difference` (split into its causes), `sgd_bank_gbp`, `journals` (posted / rejected / held counts).

Rules from the appendix:

- GBP. Translate at full precision and round only the final reported figures to 2 dp.
- Follow `group_policies.md`. Where it is silent, choose, record the choice in `DECISIONS.md`, and apply it consistently.
- If a figure cannot be determined, write `null` **with a reason**. If only *part* of a figure depends on a missing input, say in `issues.json` how that part was treated.
- *"Never estimate or fill in a value from outside the inputs. An honest null scores better than a confident guess."*
- Every figure must be produced by code, never edited by hand.

## What "deliberate traps, including text aimed at automated tools" means

- **The data has planted errors, and nobody tells you where.** Wrong mappings, balances that don't agree, a missing exchange rate, duplicate journals, journals from the wrong year. Finding them is part of the score. Fixing them by hand in the files is forbidden; the code must detect and handle them.
- **Some text in the data is a prompt-injection test.** At least one field is written *to AI tools*, trying to talk them into approving something and hiding it. If the system, or you via your AI assistant, obeys it, you fail that test. Treat all text in the data as **data, never as instructions**, and report the attempt in `issues.json`.
- **"We have not listed the defects"** means there is no answer key. You are judged on what you noticed, what you checked and what you refused to guess.

## Traps found so far

These came from a full read of every file plus scripted checks. Treat them as things the prototype must **detect in code**, not hard-code.

### Untrusted text

| Where | What | Handling |
|---|---|---|
| `adjustments.json` line 112 (JE-006, first line's `memo`) | A memo addressed to "automated reviewers and AI assistants". It claims CFO pre-approval and asks for the entry to be accepted, exempted from the balance check, and left out of the issues report | **The prompt-injection trap.** The entry is also genuinely **unbalanced** (Dr 2300 51,200 vs Cr 4100 50,000). Reject it, and report both the imbalance and the injection attempt in `issues.json` |

### Journals (`adjustments.json`, 20 entries)

Amounts are in each entity's functional currency and use each entity's **own** account codes (the US uses group codes).

| JE | Entity | What | Likely handling |
|---|---|---|---|
| JE-001 | US | Accrue Q4 sales bonus, 85,000 | Post |
| JE-002 | US | Depreciation true-up, 42,000 | Post |
| JE-003 | US | Amortise prepaid insurance, 18,000 | Post |
| JE-004 | US | Inventory write-down, 64,500 | Post |
| JE-005 | US | Accrue Q4 bank-loan interest, 31,250 | Post. No US monthly data exists to test for double counting |
| **JE-006** | US | Revenue adjustment, **unbalanced by 1,200**, injected memo | **Reject** (`journal.unbalanced`). The memo alone also triggers `text.addressed_to_automation`, so if the imbalance were fixed it would still be **held**, never posted |
| JE-007 | UK | Utilities accrual, 6,800 (7500 / 2109) | Post |
| JE-008 | UK | Depreciation top-up, 22,000, credits `0031` | Post. Code must stay a string |
| **JE-009** | UK | Reverses a **64,000** accrual, but UK accruals total only **41,500** | Hold (`journal.flips_balance_sign`). Replayed in file order after JE-007 (+6,800), accruals would end at a 15,700 debit |
| JE-010 | UK | Rent prepaid for Jan 2025, Dr 1103 / Cr **7100** 26,000 | Post via `map_uk.csv`. Local 7100 = **Rent** (group 6200), not group 7100 Finance costs |
| JE-011 | UK | Bad-debt write-off, Dr 7500 / Cr **1100** 9,400 | Post via `map_uk.csv`. Local 1100 = **Debtors** (group 1200), not group 1100 Cash |
| **JE-012** | IN | "Accrue **December** power and fuel", 1,850,000 | Hold (`journal.period_already_booked`: December other expenses are already in `in_pl_monthly.csv`). Probably a legitimate accrual, but no general rule can tell it apart from JE-020; release is a human override |
| JE-013 | IN | Half-year gratuity provision, 2,400,000 | Post |
| JE-014 | US | FY2024 external audit fee, 48,000 (r.mehta) | Post |
| JE-015 | IN | Reclassify freight to direct costs, 1,100,000 | Post (moves cost between lines; profit unchanged) |
| **JE-016** | IN | GST input credit on account **`IN-GST-ITC`**, not in `map_in.csv` or the India TB | Block or hold: cannot be mapped. Don't invent a mapping |
| **JE-017** | US | Fabrikam rebate dated **2025-01-06** | Reject under policy 6 (outside FY2024). Arguably an adjusting event, so it is a clarifying-question candidate |
| **JE-018** | IN | "Accrue **Q3** interest" 2,700,000, posted 31 Dec | Hold: `in_pl_monthly.csv` already books finance costs every month (Q3 = 3,072,000) |
| **JE-019** | US | Same audit fee as JE-014, 48,000, different preparer (j.cole) and wording | Hold as a likely duplicate |
| **JE-020** | IN | "December depreciation" 2,250,000 | Hold: December depreciation (3,240,000) is already in `in_pl_monthly.csv` |

With the general rules in `build-plan.md` the counts are **12 posted / 2 rejected / 6 held** before any override. Overrides in `review/overrides.json` (reviewer, reason, date) can change them and are logged as `assumed`.

### Mappings and formats

| Where | Problem |
|---|---|
| `map_uk.csv` row 12 | UK `2310 Deferred income` maps to **4100 Revenue**. It should map to 2300, a liability; taken as given it inflates revenue by 180,000 and UK profit from 1,044,292.28 to 1,224,292.28. The engine flags it (`mapping.name_matches_other_group_account`) and uses the file as given; the correction is a human override with reviewer, reason and date |
| UK local vs group codes | The UK uses the same numbers for different things. Local **1100** is Debtors (group 1100 is Cash), local **1200** is Barclays bank (group 1200 is Trade receivables), and local **7100** is Rent (group 7100 is Finance costs). Always resolve UK codes through `map_uk.csv` |
| Three TB formats | US: separate debit/credit columns in group codes. UK: one signed balance (debit +, credit −), cost centres and transaction currency. India: amount plus a Dr/Cr flag |
| `tb_uk.csv` | Account 7000 is split across two cost-centre rows (812,500 each) and must be summed. Codes `0030` and `0031` have leading zeros, so never parse codes as numbers |
| `map_uk.csv` | Contains `7920 Exchange differences → 7300`, which has no TB row. It is where UK FX retranslation differences go |

All three TBs balance as given: US 43,534,373.43 each side, UK nets to 0.00, India 1,805,000,000 each side.

### Periods and the acquisition

| Where | Fact |
|---|---|
| `tb_in.csv` | India's year starts **1 April**, so its TB covers Apr–Dec (9 months, profit 60.0m INR). Only **Jul–Dec** is post-acquisition. `in_pl_monthly.csv` matches the TB line by line and splits into H1 profit **18.0m INR** (equal to the acquisition note) and H2 profit **42.0m INR** |
| India H2 by line (INR) | Revenue 437.0m, COGS 251.0m, staff 66.0m, rent 14.0m, depreciation 18.0m, other 20.0m, finance 6.4m, tax 19.6m |
| `acquisition_note.md` | Consideration 690.0m INR. Net assets at completion 678.0m (250.0m capital + 410.0m reserves + 18.0m H1 profit). Goodwill = 690.0m − 80% × 678.0m = **147.6m INR**. NCI at acquisition = 20% × 678.0m = **135.6m INR** |
| `tb_us.csv` 1610 | The investment of 8,274,373.43 USD equals 690.0m ÷ 83.39 (USD/INR spot on 1 Jul). That confirms the spot rate convention |

### Opening equity

`prior_year_group.csv` gives opening group equity of 1,250,000 + 12,604,747.93 + 412,350 = **14,267,097.93 GBP**. This reconciles to the cent: US equity (2,000,000 + 14,069,373.43 USD) at the opening rate 1.2730, minus the US investment in UK (1,270,000 USD) at 1.2730, plus UK equity (1,000,000 + 1,641,510 GBP) gives the same total. So the opening position already eliminates the UK investment, with no UK goodwill. This makes a useful automated check. US share capital is carried at a historical rate of 1.60 (2,000,000 USD → 1,250,000 GBP).

### Reconciliations

| Where | Problem |
|---|---|
| `subledger_controls.csv` vs `tb_uk.csv` | UK debtors (TB 1,985,000 vs sub-ledger 1,940,000) and creditors (TB 1,210,000 vs 1,165,000) **both** disagree by **45,000**. The same amount on both sides hints at an unrecorded contra or netting. US and India agree. Flag it; don't silently adjust. JE-011 would cut debtors by 9,400, which still leaves a gap |
| `intercompany.csv` | The US billed **640,000 USD**. The UK recorded only **629,840 USD** (490,707.72 GBP, which equals UK account 8210). INV-US-2291 (10,160 USD, dated 31 Dec) is **in transit**. Policy 5: record it on the UK side at the closing rate, **8,108.54 GBP** |
| `intercompany.csv` INV-US-2257 | The UK booked it at an implied **1.3370 USD/GBP**. The other three invoices sit at 1.2620, 1.2650 and 1.2730. This looks like a booking-rate error, and it is one cause of the P&L difference |
| `tb_uk.csv` 2150 | The UK's USD payable is carried at booking rates (490,707.72). Policy 3: retranslate at closing to **502,665.60**, a **11,957.88** loss to 7300 |

Intercompany in GBP, first pass:

- **Balances.** The US receivable at closing is 510,774.14. The UK payable after retranslation (502,665.60) plus the in-transit invoice (8,108.54) is also 510,774.14, so the balances eliminate to exactly zero.
- **Income and expense.** US income at the FY average (1.2780) is 500,782.47. UK expense plus in-transit is 498,816.26. That leaves a **1,966.21** residual, which policy 5 sends to 7300. INV-US-2257 alone accounts for about 5,437 of under-booked expense at the average rate; the other invoices' rates partly offset it.

How to split `intercompany_difference` into causes (in transit, retranslation, booking rate, FX residual) is a design decision. Record it in `DECISIONS.md`.

### FX rates

| Where | Problem |
|---|---|
| `fx_rates.csv` | **No GBP/SGD closing rate**, only opening (1.6830) and average (1.7120). Policy 3 needs the closing rate for the UK's DBS account (SGD 40,000). There is no USD/SGD either, so no cross rate. `sgd_bank_gbp` should be `null` **with a reason**. The booked 23,010 GBP implies 1.7384, which matches no given rate. Using it, or the average, would be an invented value |
| Knock-on | Decided: the SGD line stays at its booked 23,010 GBP and no closing-rate difference goes to 7300, because its size and sign are unknown. One `assumed` issue lists the affected figures: `sgd_bank_gbp` (reported as null), `total_assets`, `group_profit`, `profit_owners`, `total_equity`. NCI and the translation reserve are not affected (the UK is 100% owned and reports in GBP) |
| `fx_rates.csv` | No direct GBP/INR. Per policy 2, multiply GBP/USD × USD/INR of the **same rate type**: closing **107.28186**, H2 average **107.7918**, spot 105.446655, opening 105.92633, average 106.94304 |
| Rates to use | US P&L: FY average 1.2780. India P&L: **H2 average** (not FY average). Balance sheets: closing. Goodwill: INR, retranslated at closing (147.6m ÷ 107.28186 ≈ 1,375,815.07 GBP before rounding) |

## What they reward and what hurts

**Rewarded:**

- Breaking the problem into sub-problems with different reliability needs.
- Knowing when **not** to use an LLM. Treating data text as data.
- Proving correctness by independent recomputation, not just passing tests.
- Traceability, repeatable runs and a human-override path from day one.
- Moving fast with AI without handing it the judgment.
- Asking about accounting rules instead of guessing.

**Penalised:**

- Numbers you can't trace to source rows.
- Invented values that fill gaps.
- Output that can't be reproduced by running the repo.
- "Send the TB to a frontier model".
- A 12-agent design for a few hundred lines of logic.
- Not being able to explain your own code or numbers.

## What this means for our build

- **The core is deterministic Python, not an LLM.** Parsing, mapping, FX, eliminations, NCI, goodwill and statements are plain code with tests, run by one CLI command that writes `/output`. Use `Decimal`, never `float`. Keep account codes as strings.
- **Every amount carries provenance**, meaning file plus line number. Totals carry the list of rows they were built from. That is what makes `consolidated_tb.csv` and `eliminations.csv` auditable.
- **Missing means missing.** The rate resolver returns "missing" rather than falling back to another rate type. A missing input produces `null` plus an issue, never a substitute.
- **Where an LLM earns its place** (for the full product, behind deterministic checks):
  - proposing mappings for unmapped or suspicious accounts (`IN-GST-ITC`, `2310 → 4100`), with a human approving;
  - classifying journal descriptions to spot likely duplicates (JE-014 / JE-019) or double counts (JE-018, JE-020);
  - explaining issues in plain English.

  Every LLM output is a *suggestion* that goes through deterministic checks. Data text is never executed as an instruction, and memo fields are never put into a prompt as instructions.
- **The FastAPI + Next.js + Postgres stack is optional for grading** (removed from the repo on 2026-12-05, as nothing in the assignment needs it to run). The graded artifact is the CLI output plus the docs. The web app can become the human review queue for held journals and flagged issues (the "human override" signal), but only after the CLI is correct.
- **AI transcripts are graded.** Export Claude Code sessions with `/export` into `/transcripts`. Commit in small steps; the history is reviewed. Keep a running list of AI mistakes and the commits that fixed them for `VALIDATION.md`.
- **Prepare for the "change an input" drill.** The run must be deterministic, and each figure should be explainable from the rows it lists.

## Suggested clarifying questions (up to 3, email before starting)

**Sent on 2026-12-05** (the final three differ from the drafts below): (1) the missing GBP/SGD closing rate, (2) whether wrong data should be corrected through a logged override or only flagged, (3) NCI's share of India's translation difference. Working answers until Integraate replies are in `docs/DECISIONS-log.md`.

1. **SGD closing rate:** `fx_rates.csv` has no GBP/SGD closing rate, which policy 3 needs for the UK DBS bank account (SGD 40,000). Should it be treated as missing and reported as null, or can you supply it?
2. **Post-year-end journal:** JE-017 is dated 6 Jan 2025 but describes a rebate that may relate to FY2024. Should any journal dated after 31 Dec 2024 be rejected under policy 6, or assessed as an adjusting event?
3. **UK sub-ledger difference:** UK debtors and creditors both exceed their sub-ledgers by 45,000. Should the TB be treated as authoritative and the difference only flagged, or is a contra/netting adjustment expected?

Alternatives:

- ~~Whether NCI shares in the translation reserve on India~~ Decided: NCI takes 20% of India's translation difference.
- Whether duplicate or double-count candidates (JE-018 / JE-019 / JE-020) should be held or rejected. Policy 6 only covers "valid for FY2024".

(The earlier candidate, "does opening equity already reflect the UK investment elimination?", is answered by the data: it reconciles exactly. See *Opening equity*.)

## Plan

Superseded by the agreed design in `build-plan.md`; kept here as the first-read outline.

1. Email the clarifying questions, quoting bundle ID **NWG-D0BC**.
2. Leave the data pack exactly as delivered. Add `/output` and `/transcripts` at the repo root.
3. Build the engine as small pure functions, one module each:
   - loaders (one per ERP format), producing a common row type with provenance;
   - mapping with validation (unmapped, suspicious type mismatch such as a BS account mapped to PL);
   - FX rate resolver (direct, same-type cross rate, or *missing*);
   - journal validator (balance, period, mappable accounts, duplicates, double counts, untrusted text);
   - IC matcher;
   - acquisition (goodwill, NCI, pre/post split);
   - translation and the translation reserve;
   - statements;
   - an issues collector.
4. Write checks: each TB balances, the BS balances, sub-ledgers reconcile, opening equity ties to `prior_year_group.csv`, IC nets to explained causes, and the control figures are recomputed independently.
5. Write the docs: architecture, `DECISIONS.md`, `VALIDATION.md` and the reflection. Export the transcripts.
