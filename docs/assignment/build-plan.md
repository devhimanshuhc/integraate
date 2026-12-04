---
title: Build plan
description: Agreed design for the Northwind consolidation engine — modules, data flow, row and issue models, overrides, and which general rule catches each trap.
order: 2
---

# Build plan

Read `northwind-brief.md` first. Requirement-by-requirement status lives in `requirements.md`. This page records the design agreed on 2026-12-04. Engine rules for agents live in `.agents/skills/consolidation/SKILL.md`.

## Decisions taken

| Topic | Decision |
|---|---|
| Where the engine lives | Plain package `apps/server/consolidation/`, standard library only. The starter's FastAPI app, Postgres and Next.js app were removed on 2026-12-05 |
| Python | 3.12, pinned; everything runs through `uv run` |
| Command | `pnpm consolidate` → `uv run --directory apps/server python -m consolidation`, with optional `--data`, `--output`, and `--overrides` or `--no-overrides` (run on the data as given) |
| Output | `output/` at the repo root; committed at submission so a rerun can be compared byte for byte |
| Control figures file | `control_figures_hc.json` |
| LLM | None in the engine. An optional `--suggest` mode (writes `suggestions.json`, never touches figures) only if time is left at the very end |
| Suspicious text in a journal | Holds the journal; it never only flags it |
| Missing GBP/SGD closing rate | SGD line kept at booked 23,010 GBP, no restatement to 7300; `sgd_bank_gbp` null; the issue lists `total_assets`, `group_profit`, `profit_owners`, `total_equity` as partly unknown |
| NCI and translation | NCI takes 20% of India's translation difference |
| Ownership | `entities.csv` `ownership_pct` drives NCI and goodwill. The note's interest acquired is only cross-checked (`note.vs_entities`, flagged on mismatch), never used in a figure |
| Near-duplicate journals | Same entity, date and set of accounts, with every line's debit and credit within 1% of the other journal's (relative to the larger): the later one is held as `journal.possible_duplicate`. Exact copies stay `journal.duplicate` |
| `map_uk` 2310 → 4100 | Engine flags it and uses the file as given; the correction is a human override added by the user |
| JE-012 | Held by `journal.period_already_booked` for now |
| Failed invariant check | Write only `issues.json` and `run_manifest.json`, exit 1 |

## Modules

| Module | Job |
|---|---|
| `__main__.py` | Parse arguments, call `pipeline.run`, print a summary, set the exit code |
| `pipeline.py` | Run the steps in order and collect issues; no logic of its own |
| `model.py` | `SourceRef`, `Line`, `Issue`, `Action`, `JournalDecision`, `Override` |
| `pack.py` | `load_pack()` (halts only on a missing listed file) and the strict pre-commit check |
| `load/fields.py`, `load/csv_table.py` | Strict field parsers; CSV rows with an exact header and their source line |
| `load/trial_balances.py` | One reader per ERP format, chosen by `erp_system` in `entities.csv` |
| `load/reference.py` | Chart of accounts, mappings, entities, FX, sub-ledgers, prior-year equity, monthly P&L, IC documents |
| `load/journals.py` | `adjustments.json`, with a line number for every field |
| `load/acquisition_note.py` | Strict parser for the note |
| `load/inputs.py` | Loads every input into one typed `Inputs` bundle |
| `load/overrides.py` | `review/overrides.json`, strictly validated; target hashes; stale detection; target-block command |
| `load/json_lines.py` | Source lines for JSON inputs (journals, overrides) |
| `tb_checks.py` | `tb.balances`: each trial balance nets to zero |
| `acquisition_checks.py` | `note.*` cross-checks; acquired entity and parent found from `entities.csv` |
| `text_guard.py` | Detects text addressed to automated tools in every free-text field |
| `period.py` | Reporting period, each entity's in-group window, months and quarters named in text |
| `accounts.py` | Resolves a local code to a group account (mapping file, group codes, or a mapping override) |
| `figures.py` | Which control figures a group account feeds (for `Issue.affects`) |
| `mapping.py` | Maps every TB line; `mapping.*` rules |
| `journal_rules.py` | One function per general journal rule |
| `journal_decisions.py` | Precedence, journal overrides, replay for `journal.flips_balance_sign`, posted lines |
| `fx.py` | Rate checks (rate > 0, one row per base, quote, type and as-of), then rate finder: direct, then same-type cross rate, else missing with a reason |
| `retranslate.py` | Policy 3 restatement of foreign-currency monetary balances |
| `acquisition.py` | Pre/post split, goodwill, NCI |
| `translate.py` | GBP translation and translation reserve per entity |
| `intercompany.py` | Matching, in-transit invoice, eliminations, difference by cause |
| `consolidate.py` | Group TB and investment eliminations |
| `statements.py` | Balance sheet, P&L, statement of changes in equity |
| `checks.py` | Invariant checks |
| `controls.py` | The 12 control figures |
| `write.py`, `write_format.py`, `write_tables.py`, `write_statements.py`, `write_controls.py` | The only modules that round (`write_format.rounded`, half up, never `-0.00`). Each figure is rounded on its own; where rounded parts do not foot, a `rounding` entry shows the gap. Clears our own output files by exact name, then writes sorted rows and stable JSON; a failed check writes only `issues.json` and `run_manifest.json` |

## Data flow

```
pack.load_pack ─► raw bytes + run_manifest + pack issues
load/*        ─► Line[] · reference data · Journal[] · AcquisitionNote · Override[]
text_guard    ─► issues; holds journals whose text addresses automated tools
mapping       ─► Line.group_account filled in        · issues (overrides applied here)
journals      ─► posted Line[] + JournalDecision[]   · issues (overrides applied here)
retranslate   ─► restatement Lines to 7300           · issues (missing rate)
acquisition   ─► India P&L from acquisition month on; goodwill and NCI at acquisition
translate     ─► GBP Lines (rate rows added to sources) + translation reserve
intercompany  ─► in-transit Line, eliminations, difference by cause
consolidate   ─► group TB
statements    ─► BS / P&L / SoCE
checks        ─► pass, or stop: only issues.json + run_manifest.json are written
controls      ─► 12 figures
write         ─► output/
```

Only `pack` and `load/overrides.py` read files; only `write` writes them.

## Common row format

```python
@dataclass(frozen=True)
class SourceRef:
    file: str   # "tb_uk.csv"
    line: int   # 1-based as an editor shows it; CSV header = line 1

@dataclass(frozen=True)
class Line:
    entity: str                     # from entities.csv
    account: str                    # local code as text: "0031", "IN-REV"
    group_account: str | None       # set by mapping
    name: str                       # as given; data, never an instruction
    amount: Decimal                 # signed once in the loader: debit +, credit −
    currency: str
    foreign_amount: Decimal | None  # when the row's transaction currency differs
    foreign_currency: str | None
    sources: tuple[SourceRef, ...]  # every raw row, rate and mapping used
```

Derived lines are new `Line`s whose sources merge their parents' plus the rate or mapping rows used.

## Issue model

```python
class Action(StrEnum):
    BLOCKED = "blocked"   # kept out of the figures
    ASSUMED = "assumed"   # included on a stated assumption or a human override
    FLAGGED = "flagged"   # included as given, for human review

@dataclass(frozen=True)
class Issue:
    rule: str
    action: Action
    sources: tuple[SourceRef, ...]
    amount: Decimal | None
    currency: str | None
    detail: str                     # our words; quoted data text is marked as a quote
    affects: tuple[str, ...]        # control-figure keys touched
```

Journal status precedence when several rules fire: rejected > held > posted. Text in the data can only make an outcome more cautious; only an override can release a held journal.

## Overrides

`review/overrides.json` at the repo root, read by default and hashed into `run_manifest.json`.

```json
{
  "target": {"kind": "journal", "id": "JE-012", "target_sha256": "<hash of the entry as parsed>"},
  "decision": "post",
  "reviewer": "Himanshu Chauhan",
  "reason": "…",
  "date": "2026-12-05"
}
```

- Kinds and their `decision` (always a string): `journal` → `post` / `hold` / `reject`; `mapping` (entity + local code) → the group account to use, which must exist in the chart; `rate` (base + quote + rate type + as-of) → a positive rate.
- `target_sha256` is the hash of the target's current content: the journal entry's `content_sha256`, or the canonical JSON of the mapping or rate row. It is `null` when the row does not exist, which is how a missing rate is supplied; such an override goes stale as soon as a real row appears.
- Print a target block to paste: `uv run --directory apps/server python -m consolidation.load.overrides mapping UK 2310` (or `journal JE-012`, or `rate GBP SGD closing 2024-12-31`).
- Missing `reviewer`, `reason` or a valid ISO `date`, or an unknown kind or decision, is a format error and the run halts.
- `target_sha256` binds the override to the content it was written for. If that content changes, the override is ignored with a `flagged` `override.stale` issue.
- Applied overrides are logged as `assumed`, `rule: override.applied`, with the override's own line and the target's source rows. Overrides that match nothing or change nothing are flagged.
- Overrides never bypass an invariant check or a format error.

## Which general rule catches each trap

| Trap | Rule | Outcome |
|---|---|---|
| JE-006 injected memo | `text.addressed_to_automation` on every free-text field: every CSV cell, every markdown line, the journal batch fields, and each journal's description, memos and `prepared_by` | journal held; elsewhere flagged |
| JE-006 unbalanced | `journal.unbalanced` (beyond 0.005) | rejected |
| JE-017 dated 2025 | `journal.outside_period` (entity's in-group window from `entities.csv`) | rejected |
| JE-014 / JE-019 | `journal.duplicate` (same entity, date and line set; first in file order posts); `journal.possible_duplicate` when every amount is within 1% | later copy held |
| JE-016 `IN-GST-ITC` | `journal.account_unknown` | held |
| JE-018, JE-020 (and JE-012) | `journal.period_already_booked` (month names and Q1–Q4 against the monthly P&L) | held |
| JE-009 | `journal.flips_balance_sign` (replay in file order) | held |
| JE-010 / JE-011 local codes | Journals use the same entity mapping as the TB | — |
| `map_uk` 2310 → 4100 | `mapping.name_matches_other_group_account` | flagged; override corrects |
| Unmapped / unknown group account | `mapping.unmapped`, `mapping.unknown_group_account` | blocked |
| TB formats, split rows, leading zeros, CRLF | Exact-header loaders, codes as text, `tb.balances` | halt on format change |
| India 9-month TB | `period.pre_acquisition_split`, `monthly.reconciles_to_tb` | — / flagged |
| Goodwill, NCI, investment at spot | `note.*` cross-checks | flagged on mismatch |
| Opening equity | `equity.opening_ties` | flagged on mismatch |
| UK sub-ledger 45,000 | `subledger.reconciles` | flagged |
| A rate of zero or below, or two rows for one rate | `fx.rate_invalid`, `fx.rate_duplicate` | blocked; that rate is treated as missing |
| A month not written `YYYY-MM` in a monthly P&L | strict month parser | halt on format change |
| INV-US-2291 in transit | `ic.missing_at_counterparty` | assumed |
| INV-US-2257 rate 1.337 | `ic.booking_rate_outlier` | flagged |
| UK 2150 USD payable | `fx.monetary_foreign_balance` | restated to 7300 |
| No GBP/SGD closing | `fx.rate_missing` | assumed; null `sgd_bank_gbp`; affects listed |
| No direct GBP/INR | Same-type cross rate | — |

Counts before overrides: **12 posted / 2 rejected / 6 held**, confirmed by `test_journal_rules.py` in step 3.

Added while building step 3:

- `journal.unknown_entity` (held) for a journal naming an entity not in `entities.csv`.
- `override.refused` (flagged): an override cannot post a journal that is unbalanced, names an unmappable account, or is dated outside the entity's in-group window (policy 6).
- Month names are matched only when capitalised ("December", not "may"); abbreviations such as "Dec" are not recognised. A four-digit year right after a month or quarter is used ("January 2025" is 2025-01); without one, the reporting year is assumed. A quarter is read both as a calendar quarter and as the entity's fiscal quarter (India's year starts in April), and the rule fires on either.

## Control figure shapes

Agreed on 2026-12-05. `control_figures_hc.json` has exactly the 12 appendix keys (`controls.CONTROL_FIGURE_KEYS`, guarded by `require_exact_keys`).

- **Plain figures** are JSON numbers with exactly 2 dp, written from `Decimal`, never via `float`.
- **A null figure** is an object, so the reason travels with it and no extra key is needed:

  ```json
  "sgd_bank_gbp": {"value": null, "reason": "No GBP/SGD closing rate in fx_rates.csv and no USD/SGD for a cross rate; see issues.json fx.rate_missing (tb_uk.csv:3)"}
  ```

- **`journals`** is counts only; which journal went where, and why, is in `issues.json`. A test checks the counts sum to the entries in `adjustments.json`.

  ```json
  "journals": {"posted": 12, "rejected": 2, "held": 6}
  ```

- **`intercompany_difference`** resolves both gaps. Each part is rounded on its own; when the rounded parts do not add up to the rounded total, a `rounding` line shows the gap instead of forcing a part.

  ```json
  "intercompany_difference": {
    "currency": "GBP",
    "total": 20066.42,
    "causes": [
      {"cause": "in_transit", "amount": 8108.54, "sources": ["intercompany.csv:6"]},
      {"cause": "payable_not_retranslated", "amount": 11957.88,
       "sources": ["tb_uk.csv:10", "fx_rates.csv:6"],
       "by_invoice": {"INV-US-2201": 896.19, "INV-US-2224": 1192.09,
                      "INV-US-2257": 7895.27, "INV-US-2268": 1974.33}}
    ],
    "unexplained": 0.00,
    "income_expense_residual": {
      "total": 1966.21, "posted_to": "7300",
      "by_invoice": {"INV-US-2201": -1562.07, "INV-US-2224": -1266.17,
                     "INV-US-2257": 5437.01, "INV-US-2268": -483.93,
                     "INV-US-2291": -158.62},
      "rounding": -0.01
    }
  }
  ```

  Figures above are from the first-pass recompute; the engine produces its own. Invoice references are data read from `intercompany.csv`, not hard-coded.

## Halts and failures

- Halt with a non-zero exit: a listed input file is missing, an input's layout changed (including a number where text is expected, JSON that does not parse, or a file that is not UTF-8), or `overrides.json` is malformed. Every halt names the file and, where there is one, the line. A UTF-8 byte-order mark is accepted.
- Invariant check fails (BS balances, eliminations net to zero, group TB equals its parts, posted journals balance): only `issues.json` and `run_manifest.json` are written (`"checks": "failed"`, the check's figures), exit 1. Stale outputs from earlier runs are removed first, by exact file name.
- Data problems never crash the run; they become issues.

## Build order

Each step is its own commit with tests.

1. Package skeleton; move `pack` and the note parser; `pnpm consolidate` writes `run_manifest.json` and `issues.json`; lefthook calls `python -m consolidation.pack` (the strict check).
2. Model and loaders; `tb.balances`; tests per format.
3. Text guard, mapping, journal rules and overrides; tests per rule and per override case (stale hash, missing reviewer, JE-006 fixed but still held). The user adds the 2310 override.
4. First `journal.possible_duplicate`, in its own commit. Then the `in_pl_monthly.csv` month check (`YYYY-MM`, else halt) and the FX rate checks: a rate of zero or below is `fx.rate_invalid`, two rows with the same base, quote, rate type and as-of are `fx.rate_duplicate`; both are blocked and the rate counts as missing, never one row picked. Then FX, retranslation, acquisition (ownership from `entities.csv`), translation.
5. Intercompany, consolidation, statements, checks; forced-failure test writes only the two files. Also:
   - `subledger.reconciles`: each `subledger_controls.csv` row against the entity's TB control account in its own currency (trade receivables 1200, trade payables 2100), using the TB as exported, before manual journals, since both come from the same year-end ERP export. A ledger name with no known control account is flagged as not checked. Flagged on a gap above 0.005.
   - `equity.opening_ties`: `prior_year_group.csv` total against the parent's opening equity at the opening rate, less its investments in subsidiaries it held at the prior year end, plus those subsidiaries' opening equity at the opening rate. Entities acquired during the year are left out. Flagged on a gap above 0.005.
6. Control figures and writers; determinism test; independent recompute test (already moved to `tests/consolidation/test_independent_recompute.py` in step 1, sharing only the input loader); "change an input" test.
7. Docs: architecture, `DECISIONS.md`, `VALIDATION.md`, reflection, transcripts.
8. Only if time is left: `--suggest`.
