---
title: Architecture
description: The Northwind consolidation system - agent topology, where code ends and the LLM begins, failure modes, validation, and how to trace any figure. The first section is written; the rest are still one-line outlines.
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

Code does everything that produces a number (parsing, mapping, FX, eliminations, NCI, goodwill, statements, checks), an LLM may only suggest where judgement on free text is needed (is JE-019 a copy of JE-014, is JE-012 an accrual), and nothing but a named human in `review/overrides.json` can post, approve or exempt; in building this the AI earned its place on loaders, tests and docs and lost it on accounting judgement, which `docs/AI-mistakes.md` records with commits.

## How you handle failure modes: wrong mappings, data that doesn't balance, intercompany disagreements, missing rates, untrusted text inside the data

The engine never corrects data: it blocks, assumes or flags each problem in `output/issues.json` (18 issues on the delivered pack), halts with file and line when an input's layout changes, and leaves corrections to a reviewer.

### Wrong mappings

UK `2310 Deferred income` maps to revenue (`map_uk.csv:12`), which `mapping.name_matches_other_group_account` flags because the name matches group account 2300, and the 180,000 is corrected only by a reviewer's override bound to a hash of that row; an account that can't be mapped (`IN-GST-ITC` in JE-016) is held, never guessed.

### Data that doesn't balance

I check each TB, each journal, the sub-ledgers and opening equity, and say what each one found: JE-006 is out by 1,200 and rejected, UK debtors and creditors both exceed their sub-ledgers by 45,000 (`subledger_controls.csv:4,5`, flagged, not adjusted), and opening equity ties to `prior_year_group.csv` to the cent.

### Intercompany disagreements

The 20,066.42 GBP gap between the US receivable and the UK payable splits into 8,108.54 for INV-US-2291 in transit (`intercompany.csv:6`, booked by the UK at closing, policy 5) and 11,957.88 for a payable not retranslated (policy 3), with nothing unexplained; the 1,966.21 left on income and expense goes to 7300, and the odd booking rate on INV-US-2257 (`intercompany.csv:9`) is flagged.

### Missing rates

The rate finder takes an override, then the rate as given, its inverse, or a same-type cross rate, and otherwise reports it missing, never another rate type; there is no GBP/SGD closing rate, so `sgd_bank_gbp` is null with its reason, the line stays at its booked 23,010.00 (`tb_uk.csv:3`) and the issue lists the four figures left partly unknown.

### Untrusted text inside the data

Every CSV cell, markdown line and journal field is scanned for text aimed at automated tools; the JE-006 memo (`adjustments.json:112`) asks to be approved and left out of the report, so it is reported, the journal stays rejected, and if its imbalance were fixed it would still be held, because text can only make an outcome more cautious.

## Your validation and self-correction loop: what is checked before output, and what happens when a check fails

Before anything is written the run passes strict loaders, cross-checks at 0.005, reconciliations and 12 invariants (`checks.py`, among them group TB nets to zero and the balance sheet balances); if one fails, only `issues.json` and `run_manifest.json` are written and the exit code is 1. Self-correction goes through a human, not the engine: a reviewer's override is tied to a hash of what they saw and ignored if that changes. 243 tests include independent recomputes and a change-an-input test that predicts +111.39 before running.

## How an auditor traces any figure on the statements back to source rows

I'll walk one figure end to end: `goodwill_closing` 1,375,815.07 in `control_figures_hc.json` → account 1700 in `balance_sheet.json` → row 1700 of `consolidated_tb.csv` with its sources and `E04` → entry E04 in `eliminations.csv` → `acquisition_note.md:5,14`, `entities.csv:4` and `fx_rates.csv:6,11`, and show that every issue names the same rows.
