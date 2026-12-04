---
title: Architecture
description: How the Northwind consolidation system is built, where an LLM does and does not belong, how it handles failure, how it validates itself, and how an auditor traces any figure. Outline only for now.
order: 2
---

# Architecture

> **Status: outline.** Headings, the points each section will make, and the evidence it will cite. Text to come. Budget: 6 pages at most (PDF §3.1), shown per section.

## 1. Summary (½ page)

- The problem in two sentences: three entities, three currencies, an acquisition in the year, messy inputs with planted traps.
- What runs: `pnpm consolidate` writes eight files to `output/` in about a second; the same inputs give byte-identical files.
- The shape: a deterministic Python pipeline does every figure; humans decide through a hashed overrides file; no LLM touches a number.
- Headline figures from the run, quoted from `control_figures_hc.json`, not typed.

## 2. Agent topology for the full product, and why (1 page)

- Diagram: deterministic pipeline in the middle; three narrow assistants at the edges; a human review queue between them and the figures.
- **Intake assistant:** proposes a loader layout for a new ERP export and a mapping for unmapped or suspicious accounts (today: `IN-GST-ITC`, UK `2310`). Output is a proposed override, never a posting.
- **Journal review assistant:** reads descriptions to suggest likely duplicates and double counts the general rules miss (JE-014 / JE-019 wording, JE-012 vs JE-020), and drafts the reason a reviewer signs.
- **Explanation assistant:** answers "why is this figure what it is" by walking the source rows already in the outputs; it reads, it cannot write.
- Why this shape and not more agents: each assistant has one input, one output type, and a deterministic check after it. A larger agent graph adds failure points to a problem a few hundred lines of code solve (PDF §6, "what will hurt you").
- Why the prototype ships none of them: D1. Every figure must be reproducible; suggestions would be the first thing added, behind the same override gate.

## 3. Where code ends and LLM reasoning begins (¾ page)

- Table: each sub-problem, its reliability need, and who does it.
  - Parsing, mapping, FX, retranslation, translation, eliminations, NCI, goodwill, statements, checks: **code**. Wrong by a cent is wrong.
  - Reading free text for intent (is this a duplicate, is this an accrual): **LLM may suggest**, a human decides.
  - Anything that approves, posts, exempts or skips a check: **neither**; only a named human through an override, and never past an invariant.
- Text in the data is data: it can make an outcome more cautious, never less (JE-006).
- Where the AI earned its place in building this: speed on loaders, tests and docs; where it did not: accounting judgment (link to `AI-mistakes.md` and the decisions log).

## 4. Failure modes and what the system does (1¼ pages)

One row each: how it is detected, what the run does (blocked / assumed / flagged / halt), where it shows.

- **Layout changes** (a renamed column, a number where text belongs, broken JSON, non-UTF-8): halt with file and line. A byte-order mark is accepted.
- **Wrong mappings:** `mapping.name_matches_other_group_account` (UK 2310 → revenue), unmapped and unknown accounts blocked; correction only by override (D3).
- **Data that doesn't balance:** `tb.balances`, `journal.unbalanced`, `subledger.reconciles` (UK 45,000 on both sides), `monthly.reconciles_to_tb`, `equity.opening_ties`.
- **Journals:** outside period, duplicates and near duplicates (1%), accounts that can't be mapped, months already booked, balances pushed to the wrong side; precedence rejected > held > posted; counts 12 / 2 / 6.
- **Intercompany disagreements:** invoice in transit (recorded at closing, policy 5), payable not retranslated (policy 3), booking rate out of line (INV-US-2257), the gap split by cause and the leftover to 7300.
- **Missing or bad rates:** rate finder order (override, as given, inverse, same-type cross rate, else missing); never another rate type; GBP/SGD closing missing → `sgd_bank_gbp` null with a reason, affected figures listed.
- **Untrusted text:** every CSV cell, markdown line and journal field scanned; a hit holds a journal and flags anything else; the JE-006 memo reported, not obeyed.
- **Acquisition facts that disagree:** note vs entities, TB, monthly P&L and the parent's investment, cross-checked at 0.005; ownership from `entities.csv`.

## 5. Validation and the self-correction loop (1 page)

- Before output, in order: strict loaders → cross-checks and reconciliations (flag) → invariants (stop): group TB nets to zero, every entry nets to zero, balance sheet balances, posted journals balance, equity rolls forward.
- When an invariant fails: only `issues.json` and `run_manifest.json` are written, exit 1; tested by forcing a failure.
- Self-correction is routed, not automatic: the engine never fixes data; a reviewer writes an override bound to the content hash of what they saw; a changed target makes the override stale and ignored.
- Independent recomputation: tests that recompute figures by a different path from raw files (opening equity, India translation difference, NCI, goodwill, total equity from entity net assets).
- Repeatability: byte-identical reruns; the "change an input" test predicts the effect before running (GBP/SGD rate added → +111.39 on four figures, NCI and goodwill unchanged).
- Rounding: full precision until the writers; each figure rounded on its own; `rounding` lines where parts don't foot (policy 7).
- Pre-commit: data pack hash, ruff, mypy, tests (`e9168cc` and why).

## 6. How an auditor traces a figure (¾ page)

- Walk-through 1, `goodwill_closing` 1,375,815.07: control figure → balance sheet line 1700 → `consolidated_tb.csv` row 1700 with its sources and `E04` → `eliminations.csv` E04 → `acquisition_note.md:5,14`, `entities.csv:4`, `fx_rates.csv:6,11`.
- Walk-through 2, 7300 at 9,991.67: retranslation of `tb_uk.csv:10` at `fx_rates.csv:6` (11,957.88), then `E02: -1966.21` from the intercompany elimination; each issue in `issues.json` names the same rows.
- What every row carries: file and editor line number for each input row, mapping row, rate row and override used; `run_manifest.json` holds input hashes and the overrides hash.

## 7. Known limits (¼ page)

- Point to the reflection for scale and the 3-month version; list here only the limits that affect the figures today (JE-012 held by a general rule, D4; the SGD line at its booked amount; IC difference attributed to owners, D7).
