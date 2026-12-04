---
title: Architecture
description: The Northwind consolidation system - agent topology, where code ends and the LLM begins, failure modes, validation, and how to trace any figure. Outline only for now.
order: 2
---

# Architecture

Outline: one line per section saying what it will say. Word budgets add up to 2,800, about 6 pages (`docs/WRITING-RULES.md`).

## The agent topology you would use for the full product, and why

(~650 words) I'd keep one deterministic pipeline that computes every figure, with three narrow assistants beside it (mapping proposals, journal review, figure explanation) that only write suggestions to a human review queue. I'll show it in the doc's one diagram, and argue that each assistant having one input, one output and a code check after it beats a large agent graph for work that the 42 Python files in `apps/server/consolidation/` already do; the prototype ships none of the three, because every figure must be reproducible (D1).

## Where you draw the line between deterministic code and LLM reasoning, and where the AI actually earns its place

(~450 words) Code does everything that produces a number (parsing, mapping, FX, eliminations, NCI, goodwill, statements, checks), an LLM may only suggest where judgement on free text is needed (is JE-019 a copy of JE-014, is JE-012 an accrual), and nothing but a named human in `review/overrides.json` can post, approve or exempt; in building this the AI earned its place on loaders, tests and docs and lost it on accounting judgement, which `docs/AI-mistakes.md` records with commits.

## How you handle failure modes: wrong mappings, data that doesn't balance, intercompany disagreements, missing rates, untrusted text inside the data

(~900 words across the five parts below) The engine never corrects data: it blocks, assumes or flags each problem in `output/issues.json` (17 issues on the delivered pack), halts with file and line when an input's layout changes, and leaves corrections to a reviewer.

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

(~500 words) Before anything is written the run passes strict loaders, cross-checks at 0.005, reconciliations and 12 invariants (`checks.py`, among them group TB nets to zero and the balance sheet balances); if one fails, only `issues.json` and `run_manifest.json` are written and the exit code is 1. Self-correction goes through a human, not the engine: a reviewer's override is tied to a hash of what they saw and ignored if that changes. 243 tests include independent recomputes and a change-an-input test that predicts +111.39 before running.

## How an auditor traces any figure on the statements back to source rows

(~300 words) I'll walk one figure end to end: `goodwill_closing` 1,375,815.07 in `control_figures_hc.json` → account 1700 in `balance_sheet.json` → row 1700 of `consolidated_tb.csv` with its sources and `E04` → entry E04 in `eliminations.csv` → `acquisition_note.md:5,14`, `entities.csv:4` and `fx_rates.csv:6,11`, and show that every issue names the same rows.
