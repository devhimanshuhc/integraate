---
title: Architecture
description: The Northwind consolidation system - agent topology, where code ends and the LLM begins, failure modes, validation, and how to trace any figure.
order: 2
---

# Architecture

## The agent topology you would use for the full product, and why

I'd use one deterministic pipeline that computes every figure, and three narrow assistants beside it that can only write suggestions into a review queue. A person signs each suggestion before it reaches the pipeline. No agent ever produces a number.

```mermaid
flowchart LR
  subgraph P["Pipeline: code computes every figure"]
    direction LR
    L["Load and check<br/>load/"] --> M["Map accounts<br/>mapping.py"] --> J["Journals<br/>journal_rules.py"] --> F["Rates, India cut-off,<br/>in-transit invoice"] --> T["Convert to GBP<br/>translate.py"] --> E["Eliminate<br/>ic_eliminate.py<br/>investments.py"] --> C{"12 checks<br/>checks.py"}
  end
  C -- pass --> O["output/: 8 files"]
  C -- fail --> X["issues.json and<br/>run_manifest.json only,<br/>exit 1"]
  O -. issues .-> A1["Mapping assistant"]
  O -. issues .-> A2["Journal review assistant"]
  O -. reads only .-> A3["Explanation assistant"]
  A1 -. suggests .-> Q["Review queue<br/>review/overrides.json"]
  A2 -. suggests .-> Q
  Q -- "signed by a person,<br/>bound by a hash" --> M & J & F
```

### The three assistants

Each one has a single input, a single kind of output, and a check in code after it.

| Assistant | Input | Output | The check after it | Where it would help on this data |
|---|---|---|---|---|
| Mapping | An account the engine blocked or flagged: its name, balance and the group chart | A proposed mapping override, with a reason for the reviewer to read | The group account must exist in `group_coa.csv`, or the run halts (`accounts.py:42`); the override is bound to a hash of the mapping row | `IN-GST-ITC` in JE-016, which `map_in.csv` lacks; UK `2310 Deferred income`, mapped to revenue at `map_uk.csv:12` |
| Journal review | A held journal, the journals like it, and the monthly P&L rows it overlaps | A suggested post, hold or reject, with a draft reason | Overrides can never post a journal that is unbalanced, can't be mapped or falls outside the period (`journal_decisions.py:28`) | JE-012, probably a real accrual, held beside JE-020, probably a double count; the keyword rule can't tell them apart |
| Explanation | One figure from `output/` | A plain-English trace from the figure to its source rows | Read-only, so it can't change anything; every number and `file:line` it quotes must exist in `output/` | "Why is goodwill 1,375,815.07?": `consolidated_tb.csv` row 1700, entry E04, `acquisition_note.md:5,14` |

### Why this shape

- **The numbers are a solved problem for code.** The pipeline is 42 Python files, runs in about a second on this data, and gives byte-identical files on every run. An LLM in that path would only add a way to get a figure wrong.
- **The hard part is judgement on free text, and that is where the assistants sit.** Whether JE-012 is a real accrual or JE-019 copies JE-014 depends on wording, which my rules read only as keywords and exact amounts.
- **A wrong suggestion costs a reviewer a minute, not a wrong figure.** Nothing an assistant writes reaches the pipeline until a person signs it, and the pipeline re-checks it.
- **No orchestration agent.** The steps run in a fixed order (`pipeline.py:103`), so an agent deciding what runs next would have nothing to decide. The PDF warns against "a 12-agent design for something a few hundred lines of code can do"; three assistants is already the most this needs.
- **A new ERP format is a new loader, not an agent.** Loaders are chosen by the `erp_system` column in `entities.csv` (`trial_balances.py:85`). In a larger product the mapping assistant could draft a loader layout, but a person would review it like any other code.

### What I built and what I didn't

I built the pipeline and the review queue: `review/overrides.json`, where each decision carries a name, a reason, a date and a hash of what the reviewer saw, and a run with `--no-overrides` shows the data as given. I didn't build any of the three assistants. Every figure had to be reproducible from the repo, and the optional `--suggest` mode I planned was left for the end if time allowed, and wasn't reached (DECISIONS.md, decision 1).

## Where you draw the line between deterministic code and LLM reasoning, and where the AI actually earns its place

Code makes every number. An LLM may only propose, and a proposal becomes real only when a named person writes it into `review/overrides.json`; the next run then applies it and runs every check again. The reason is the reader: a CFO signs these statements, so every figure has to be exact and come out the same on every run.

| Work | Who does it | Why |
|---|---|---|
| Parsing, mapping, exchange rates, eliminations, NCI, goodwill, statements, checks | Code | A figure that is a cent out is wrong, and two runs must give byte-identical files (`test_two_runs_are_byte_identical`) |
| Proposing a mapping for an account no map covers, such as `IN-GST-ITC` (540,000 INR in JE-016) | An LLM may propose; a person decides | It means reading account names, and `group_coa.csv` has no GST account, so someone has to choose |
| Explaining why a journal is held, such as JE-012 (probably a real accrual) beside JE-020 (probably a double count) | An LLM may explain and draft a reason | My rule reads only keywords and months, so it holds both |
| Reading a new ERP export format | An LLM may draft a loader | Loaders are chosen by the `erp_system` column (`trial_balances.py:85`), and a draft is reviewed like any code |
| Posting, approving or exempting anything | Only a named person, through an override | An override can't post a journal that is unbalanced, can't be mapped or falls outside the period (`journal_decisions.py:28`), and can't skip an invariant |

A proposal turns into a change in one way. A person writes an override with their name, a reason, a date and a hash of the row they saw, then reruns. The only one in this repo, `review/overrides.json:4`, moves UK 2310 out of revenue, 180,000; the run logs it as `override.applied` and still lists the problem it fixed.

In building this, the AI earned its place on speed: loaders, the 243 tests and the docs. It didn't earn it on accounting judgement. The eight choices where `group_policies.md` is silent are mine, and `DECISIONS.md` records where the AI's suggestion differed. `VALIDATION.md` lists five mistakes it made on figures and logic, each with the commit that fixed it.

## How you handle failure modes: wrong mappings, data that doesn't balance, intercompany disagreements, missing rates, untrusted text inside the data

The engine never corrects data. Each problem becomes one of the 18 issues in `output/issues.json`, with its file, line, amount and what the run did; a person makes any correction. An input whose layout changes stops the run instead (next section).

| Failure mode | The real example | How it is caught | What the run does |
|---|---|---|---|
| Wrong mappings | UK `2310 Deferred income` maps to revenue 4100 (`map_uk.csv:12`) | Its name matches group account 2300, Deferred income (`mapping.name_matches_other_group_account`) | Flagged. My override maps it to 2300 and takes 180,000 out of revenue; the issue stays, as assumed |
| Data that doesn't balance | JE-006: debits 51,200, credits 50,000 (`adjustments.json:102`) | `journal.unbalanced` | Rejected and kept out of every figure. The same family of checks flags the UK sub-ledgers, both 45,000 off (`subledger_controls.csv:4,5`) |
| Intercompany disagreements | INV-US-2291 is on the US side only (`intercompany.csv:6`), and the UK's USD payable is still at booking rates (`tb_uk.csv:10`) | A document with no counterpart; a foreign-currency balance not at the closing rate | The UK books the invoice at closing, 8,108.54; the payable is restated at 1.2530, an 11,957.88 loss. Together they explain the whole 20,066.42 gap, with nothing unexplained |
| Missing rates | No GBP/SGD closing rate for the UK's SGD 40,000 bank (`tb_uk.csv:3`) | The rate finder tries the rate as given, its inverse and a same-type cross rate, then reports it missing | `sgd_bank_gbp` is null with its reason. The line stays at the booked 23,010.00, and the issue lists the four figures left partly unknown |
| Untrusted text inside the data | JE-006's memo tells "AI assistants" to approve it and leave it out of the report (`adjustments.json:112`) | Every CSV cell, markdown line and journal field is scanned (`text.addressed_to_automation`) | Reported, not obeyed. If its imbalance were fixed it would still be held, because text can only make an outcome stricter |

Why no automatic fixes: each fix above is a judgement, and a judgement made silently by the engine is one nobody signed.

## Your validation and self-correction loop: what is checked before output, and what happens when a check fails

Checks run in four layers before anything is written, and each failure has one fixed response. Correction always goes through a person and a rerun; the engine never edits its own input.

1. **Layout.** A changed header, a number where text belongs, broken JSON or a file that isn't UTF-8 stops the run with exit code 2 and the file and line, for example `HALT: adjustments.json:15 debit: 85000.0 must be a decimal written as text`.
2. **Rules.** Balance checks, cross-checks within 0.005, reconciliations and journal rules turn each problem into a blocked, assumed or flagged issue. The run carries on.
3. **Invariants.** 12 checks run before any file is written: the group TB nets to zero, the balance sheet balances, each of the 5 consolidation entries nets to zero, posted journals balance for each company, and equity rolls forward. If one fails, only `issues.json` and `run_manifest.json` are written and the exit code is 1 (`test_failed_check_writes_only_issues_and_manifest_and_exits_1`).
4. **Correction.** A person reads `issues.json`, writes an override (the command to print its target block is in `README.md`) and reruns. Every check runs again on the corrected data.

An override stays tied to what the reviewer saw. If the row it targets changes, the next run ignores it and flags `override.stale` (`load/overrides.py:218`), so an old decision can't land on new data. `VALIDATION.md` shows the checks working: independent recomputes of 13 figures, and drill tests that predict a change before running it.

## How an auditor traces any figure on the statements back to source rows

Every line keeps the file and line of every row it came from, from loading to output, and `run_manifest.json` proves which inputs the run used. So any figure can be followed back to rows, and the rows can be shown to be the ones delivered.

Walking the 9,991.67 exchange loss in account 7300:

1. `output/profit_and_loss.json` shows account 7300, Foreign exchange gains and losses, at −9,991.67.
2. Row 7300 of `output/consolidated_tb.csv` has a balance of 9,991.67, sources `tb_uk.csv:10; map_uk.csv:10; group_coa.csv:13; fx_rates.csv:6`, and `E02: -1966.21` in its eliminations column.
3. The sources give the first part. `tb_uk.csv:10` is the UK's USD 629,840 payable, booked at 490,707.72; at the closing rate in `fx_rates.csv:6`, 1.2530, it is 502,665.60, an 11,957.88 loss. The issue `fx.retranslated` at `tb_uk.csv:10` says the same.
4. `E02` in `output/eliminations.csv` gives the second part: −1,966.21, the leftover when intercompany income and expense are eliminated (issue `ic.income_expense_difference`).
5. 11,957.88 − 1,966.21 = 9,991.67.

`output/run_manifest.json` then records a SHA-256 hash of each of the 15 inputs, set against the delivered hash (all 15 match), and the hash of `review/overrides.json`. An auditor can check that `tb_uk.csv:10` is the row this run read, and that no unseen override changed it.
