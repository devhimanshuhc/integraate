---
title: Requirements tracker
description: Every requirement in the take-home PDF and bundle README, where we meet it, and its status.
order: 3
---

# Requirements tracker

Source: `docs/Northwind_TakeHome_v2/AI_Agentic_Engineer_TakeHome_v2.pdf` (§ = section) and the bundle `README.md`. Steps refer to `build-plan.md`. Update a row whenever its status changes.

Status: **Done** · **Partial** · **Planned** (step) · **Open** (needs the user).

## Before submitting

- [ ] **Un-ignore `output/`**: delete the `output/` line from `.gitignore`, run `pnpm consolidate`, commit `output/`.
- [ ] Export every Claude Code session with `/export` into `/transcripts`.
- [ ] Rerun from a fresh clone; check `output/` is byte-identical to the committed copy.
- [ ] Email Integraate with the repo link, quoting **NWG-D0BC**.

## Bundle README

| Requirement | Where we meet it | Status |
|---|---|---|
| Read the PDF first | `northwind-brief.md` | Done |
| Process `data/` as given; never clean it by hand | `data.sha256` + strict pre-commit check (`consolidation/pack.py`); engine reads only the 15 listed files and flags any change | Done |
| Quote bundle ID NWG-D0BC in the email | Submission checklist above | Planned (submission) |
| Up to 3 clarifying questions, emailed before starting | Sent 2026-12-05: SGD closing rate; fix wrong data via logged override or only flag; NCI share of India's translation difference. Working answers until a reply: see `docs/DECISIONS-log.md` | Done |

## §1–2 Context and inputs

| Requirement | Where we meet it | Status |
|---|---|---|
| Every number traces back to source data | `SourceRef` on every `Line` and `Issue` (`consolidation/model.py`); source rows in `consolidated_tb.csv`, `eliminations.csv`, `issues.json` | Partial (issues and loaded lines carry source rows; outputs from step 5) |
| Consolidate three entities, three currencies, FY2024, GBP presentation | Engine pipeline | Planned (steps 2–6) |
| Handle the mess in code, not by hand | General rules in `build-plan.md`; no trap hard-coded | Partial (pack, loaders, TB balance, acquisition note) |
| Spot the deliberate traps, including text aimed at automated tools | Trap → rule table in `build-plan.md`; `text_guard.py` holds such journals; journal and mapping traps caught by general rules | Partial (journals and mappings done; FX, IC, acquisition in steps 4–5) |

## §3 Deliverables (all six or not reviewed)

| # | Requirement | Where we meet it | Status |
|---|---|---|---|
| 1 | Architecture doc, ≤ 6 pages, PDF or Markdown | `docs/architecture.md` | Partial (outline with page budget; text to come) |
| 1a | Agent topology for the full product, and why | Architecture doc | Planned (step 7) |
| 1b | Line between deterministic code and LLM; where AI earns its place | Architecture doc; engine is LLM-free by decision | Planned (step 7) |
| 1c | Failure modes: wrong mappings, imbalances, IC disagreements, missing rates, untrusted text | Engine rules + architecture doc | Planned (steps 3–5, 7) |
| 1d | Validation and self-correction loop: what is checked before output, what happens on failure | `checks.py`; failed check writes only `issues.json` + `run_manifest.json` | Planned (step 5) |
| 1e | How an auditor traces any figure to source rows | Source rows in every output; architecture doc walk-through | Planned (steps 2–7) |
| 2 | Working prototype in Git, consolidates end to end, writes `/output` | `pnpm consolidate` → `output/` | Partial (step 1: pack + note only) |
| 2a | README with setup and run instructions | Root `README.md` (still the template's) | Planned (step 7) |
| 2b | Full commit history, no squash | Small commits on `main`, never squashed | Done (ongoing) |
| 3 | `DECISIONS.md`: 5–7 decisions; options, choice, trade-off, what the AI suggested and whether taken | Running log with options, choice, trade-off and AI suggestion: `docs/DECISIONS-log.md` (6 so far) | Partial (pick 5–7 at step 7) |
| 4 | `VALIDATION.md`: checks coded, figures recomputed independently | `tests/consolidation/test_independent_recompute.py`, engine checks | Partial |
| 4a | ≥ 3 things the AI got wrong, each with the commit that fixed it | `docs/AI-mistakes.md`: 5 so far, each with the commit that introduced and fixed it | Done (≥ 3); keep adding |
| 5 | AI transcripts, full and unedited | `/transcripts` (to create) | Planned (submission) |
| 6 | One-page reflection: 3 months vs 12 hours; breaks at scale; what they underestimate | `docs/reflection.md` (to write) | Planned (step 7) |

## §4 Required outputs

| Requirement | Where we meet it | Status |
|---|---|---|
| One command from the README writes everything to `/output` | `pnpm consolidate` | Partial (two files so far) |
| Every figure produced by code, never edited by hand | `output/` is generated only; committed copy must equal a rerun | Done (ongoing) |
| `consolidated_tb.csv`, GBP, each balance's source rows | `write.py` | Planned (step 6) |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json`, incl. NCI and translation reserve | `statements.py` | Planned (step 5) |
| `eliminations.csv`, each entry with the source rows it eliminates | `intercompany.py`, `consolidate.py` | Planned (step 5) |
| `issues.json`: file, line, amount, action (blocked / assumed / flagged) | `write.issue_to_json` | Done (format); grows with each step |
| `control_figures_<initials>.json` with the 12 appendix figures | `controls.py` (`CONTROL_FIGURE_KEYS`, exact-key guard); `test_controls.py` | Partial (keys and shapes agreed in `build-plan.md`; writer in step 6) |
| `null` with a reason when a figure cannot be determined; never estimate | `fx.rate_missing` → `sgd_bank_gbp` null | Planned (step 4; null shape agreed) |

## §5 AI tools

| Requirement | Where we meet it | Status |
|---|---|---|
| Include every session that contributed | `/transcripts` | Planned (submission) |
| Redact secrets and personal data only; keep dead ends | Export unedited, redact keys only | Planned (submission) |
| Responsible for every line and number; explain and change own code | Small modules, tests per rule, plan doc | Ongoing |

## §6 Evaluation signals → evidence

| Signal | Evidence |
|---|---|
| Problem decomposition | Module list and pipeline in `build-plan.md` |
| Agentic judgment; text as data | LLM-free engine; `text_guard` holds journals; injection reported |
| Validation | Independent recompute test; invariant checks; cross-checks at 0.005 |
| Production thinking | Source rows everywhere; byte-identical reruns; overrides with reviewer, reason, date |
| AI tool fluency | Transcripts; AI-mistake list in `VALIDATION.md` |
| Domain humility | Clarifying questions; decisions recorded; nulls instead of guesses |

## §7 Submission and follow-up

| Requirement | Where we meet it | Status |
|---|---|---|
| One email: repo link, architecture doc and reflection attached or committed | Submission checklist | Planned (submission) |
| 45-min session: clone fresh, run, walk through figures | Setup in README; determinism test | Planned (steps 6–7) |
| Predict the effect of a changed input before running | "Change an input" test; source rows per figure | Planned (step 6) |

## Appendix conventions

| Requirement | Where we meet it | Status |
|---|---|---|
| GBP, 2 dp, round only final figures | `Decimal` throughout; rounding only in `write.py` | Partial (rule in skill; enforced as figures arrive) |
| Follow `group_policies.md`; where silent, choose, record in `DECISIONS.md`, apply consistently | Decisions table in `build-plan.md` | Partial |
| If part of a figure depends on a missing input, say in `issues.json` how that part was treated | `Issue.affects` + detail (SGD rate case) | Planned (step 4) |
| File named `control_figures_<initials>.json` | `control_figures_hc.json` in `write.OUTPUT_FILES`; tested | Done |
| Use the keys exactly | `CONTROL_FIGURE_KEYS` checked against the appendix in `test_controls.py`; `require_exact_keys` guard ready for the writer | Partial (writer calls it in step 6) |
| Each value is a number, or null with a reason | Numbers as 2-dp JSON numbers; a null is `{"value": null, "reason": ...}` (`build-plan.md`, Control figure shapes) | Planned (step 6) |
