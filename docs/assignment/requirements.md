---
title: Requirements tracker
description: Every requirement in the take-home PDF and bundle README, where it is met, and its status.
order: 3
---

# Requirements tracker

Source: `docs/Northwind_TakeHome_v2/AI_Agentic_Engineer_TakeHome_v2.pdf` (§ = section) and the bundle `README.md`. Update a row whenever its status changes.

Status: **Done** · **Partial** · **Open** (not started, or needs the user).

## Before submitting

- [x] **Un-ignore `output/`**: done in `801cabd`; two runs were byte-identical before it was committed.
- [ ] Re-export the sessions into `transcripts/`: the current export stops at 04:47 on 5 Dec, so later sessions are missing. Redact personal email addresses again before committing.
- [ ] Rerun from a fresh clone and check `output/` is byte-identical to the committed copy. Done at `801cabd` (all 8 files identical); repeat after the last change.
- [ ] Email Integraate with the repo link, quoting **NWG-D0BC**.

## Bundle README

| Requirement | Where it is met | Status |
|---|---|---|
| Read the PDF first | `northwind-brief.md`, `docs/understanding-the-data.md` | Done |
| Process `data/` as given; never clean it by hand | `data.sha256` and the pre-commit data guard (`consolidation/pack.py`); the engine reads only the 15 listed files and flags any change | Done |
| Quote bundle ID NWG-D0BC in the email | Submission checklist above | Open |
| Up to 3 clarifying questions, emailed before starting | Sent 2026-12-05: SGD closing rate; fix wrong data by override or only flag; NCI's share of India's translation difference. Engine commits started on 2026-12-04, so be ready to explain the timing | Done |

## §1–2 Context and inputs

| Requirement | Where it is met | Status |
|---|---|---|
| Every number traces back to source data | Source rows on every line and issue; `consolidated_tb.csv` lists each balance's rows and the entries posted to it; `eliminations.csv` lists what each entry eliminates | Done |
| Consolidate three entities, three currencies, FY2024, GBP presentation | `pnpm consolidate`; the balance sheet balances and all 12 invariants pass | Done |
| Handle the mess in code, not by hand | General rules only; no journal id or account hard-coded in engine code | Done |
| Spot the deliberate traps, including text aimed at automated tools | 18 issues in `output/issues.json`; the JE-006 memo is reported, not obeyed; every free-text field is scanned | Done |

## §3 Deliverables (all six or not reviewed)

| # | Requirement | Where it is met | Status |
|---|---|---|---|
| 1 | Architecture doc, ≤ 6 pages, PDF or Markdown | `docs/architecture.md`, about 1,900 words (under 4 pages) | Done |
| 1a | Agent topology for the full product, and why | `docs/architecture.md`, first section, with the pipeline diagram | Done |
| 1b | Line between deterministic code and LLM; where the AI earns its place | `docs/architecture.md`, second section: who does what, and why | Done |
| 1c | Failure modes: wrong mappings, imbalances, IC disagreements, missing rates, untrusted text | `docs/architecture.md`, third section: one real example per mode | Done |
| 1d | Validation and self-correction loop | `docs/architecture.md`, fourth section: four layers, exit codes, overrides and rerun | Done |
| 1e | How an auditor traces any figure to source rows | `docs/architecture.md`, fifth section: 7300 9,991.67 traced to `tb_uk.csv:10` and E02 | Done |
| 2 | Working prototype in Git, consolidates end to end, writes `/output` | `pnpm consolidate` writes 8 files; a fresh clone reproduces them byte for byte | Done |
| 2a | README with setup and run instructions | `README.md`, written to `docs/WRITING-RULES.md` | Done |
| 2b | Full commit history, no squash | Small commits on `main`, never squashed | Done |
| 3 | `DECISIONS.md`: 5–7 decisions with options, choice, trade-off, what the AI suggested and whether taken | `DECISIONS.md`: 6 decisions plus 8 points where the policies are silent, each cited from the transcripts | Done |
| 4 | `VALIDATION.md`: checks coded, figures recomputed independently | `VALIDATION.md`: 4 layers of checks, 13 independently recomputed figures, the 1p investigation, 7 drill tests | Done |
| 4a | ≥ 3 things the AI got wrong, each with the commit that fixed it | `VALIDATION.md`: 5 on figures and logic, 4 on process, 7 caught before commit; every hash checked against `git log` | Done |
| 5 | AI transcripts, full and unedited | `transcripts/`: three raw exports and a formatted copy; email addresses redacted | Partial: re-export at submission |
| 6 | One-page reflection | `docs/reflection.md`, 445 words | Done |

## §4 Required outputs

| Requirement | Where it is met | Status |
|---|---|---|
| One command from the README writes everything to `/output` | `pnpm consolidate` | Done |
| Every figure produced by code, never edited by hand | `output/` is generated only; two runs are byte-identical (`test_two_runs_are_byte_identical`) | Done |
| `consolidated_tb.csv`, GBP, each balance's source rows | `write_tables.py`; a rounding row makes it foot to zero | Done |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json`, including NCI and the translation reserve | `write_statements.py`; rounding lines where parts don't foot | Done |
| `eliminations.csv`, each entry with the source rows it eliminates | `write_tables.py`: 5 entries, 30 rows | Done |
| `issues.json`: file, line, amount, action (blocked / assumed / flagged) | `write.issue_to_json`: 18 issues, every one with a file, line and amount | Done |
| `control_figures_<initials>.json` with the 12 appendix figures | `control_figures_hc.json` (`write_controls.py`, exact-key guard) | Done |
| `null` with a reason when a figure cannot be determined; never estimate | `sgd_bank_gbp` is null with its reason | Done |

## §5 AI tools

| Requirement | Where it is met | Status |
|---|---|---|
| Include every session that contributed | `transcripts/` | Partial: re-export at submission |
| Redact secrets and personal data only; keep dead ends | gitleaks scan clean; only email addresses redacted | Done |
| Responsible for every line and number; explain and change own code | Small modules, a test per rule, `VALIDATION.md` | Ongoing |

## §6 Evaluation signals → evidence

| Signal | Evidence |
|---|---|
| Problem decomposition | `docs/understanding-the-data.md`; the pipeline diagram in `docs/architecture.md` |
| Agentic judgment; text as data | LLM-free engine; text can only make an outcome stricter (`DECISIONS.md`, decision 2) |
| Validation | `VALIDATION.md`: invariants, independent recomputes, drill tests |
| Production thinking | Source rows everywhere; byte-identical reruns; overrides with reviewer, reason, date and a content hash |
| AI tool fluency | `transcripts/`; AI mistakes with commits in `VALIDATION.md` |
| Domain humility | Clarifying questions; 8 silent-policy choices recorded in `DECISIONS.md`; nulls instead of guesses |

## §7 Submission and follow-up

| Requirement | Where it is met | Status |
|---|---|---|
| One email: repo link, architecture doc and reflection attached or committed | Submission checklist | Open |
| 45-min session: clone fresh, run, walk through figures | Fresh clone checked by hand; `README.md` setup | Done |
| Predict the effect of a changed input before running | Drill tests in `VALIDATION.md` | Done |

## Appendix conventions

| Requirement | Where it is met | Status |
|---|---|---|
| GBP, 2 dp, round only final figures | `Decimal` throughout; rounding only in the writer modules (`write_format.rounded`) | Done |
| Follow `group_policies.md`; where silent, choose, record in `DECISIONS.md`, apply consistently | `DECISIONS.md`, "Where `group_policies.md` is silent" | Done |
| If part of a figure depends on a missing input, say in `issues.json` how that part was treated | `fx.rate_missing` on `tb_uk.csv:3` lists the 5 affected figures | Done |
| File named `control_figures_<initials>.json` | `control_figures_hc.json` | Done |
| Use the keys exactly | Exact-key guard in `write_controls.py`; `test_control_figures_have_exactly_the_appendix_keys` | Done |
| Each value is a number, or null with a reason | Numbers with 2 dp; a null is `{"value": null, "reason": ...}`, a risk recorded in `DECISIONS.md` | Done |
