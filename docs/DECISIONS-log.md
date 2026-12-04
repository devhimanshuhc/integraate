---
title: Decisions log
description: Running log of design decisions with options, choice, trade-off and what the AI suggested; source material for DECISIONS.md.
order: 2
---

# Decisions log

Running log, newest last. At submission the 5–7 most important become `DECISIONS.md`, which the PDF asks for: options considered, what we chose, the trade-off, and what the AI suggested and whether we took it.

## Working answers to the clarifying questions

Emailed to Integraate on 2026-12-05. Until they reply, the engine runs on these answers; a reply that differs becomes a new decision below.

| # | Question | Working answer |
|---|---|---|
| 1 | `fx_rates.csv` has no GBP/SGD closing rate for the UK's SGD bank account | Treat as missing: `sgd_bank_gbp` is null with a reason; the line stays at its booked 23,010 GBP; affected figures are listed in the issue |
| 2 | Should wrong data be corrected through a logged override, or only flagged? | Both: the engine flags; a human may correct through `review/overrides.json`, logged as `assumed` |
| 3 | Does NCI take its share of India's translation difference? | Yes, 20% |

## D1. The engine is LLM-free

- **Date / commit:** 2026-12-04, `7ba4c13`
- **Options:** (a) an LLM on the path that produces figures; (b) LLM suggestions inside the engine, behind deterministic checks; (c) no LLM in the engine, with the architecture doc describing where one would sit in the full product.
- **Chosen:** (c). An optional `--suggest` mode, which writes `suggestions.json` and never touches figures, is built only if time is left at the very end.
- **Trade-off:** the prototype shows no AI-assisted mapping or duplicate detection, but every figure is deterministic and reproducible, and nothing in the data can steer it. The PDF penalises "send the trial balance to a frontier model".
- **AI suggestion:** the AI recommended (c) with an optional `--suggest` mode. Taken, with `--suggest` moved to the very end.

## D2. The strict data check runs only in pre-commit

- **Date / commit:** 2026-12-04, `1dada1e`
- **Options:** (a) halt every run when any input differs from the delivered pack; (b) never check; (c) strict check in pre-commit, lenient engine.
- **History:** the user first asked for (a): a sha256 manifest, halting on any changed or added file. The AI built that. Before committing, the user changed it to (c), on realising the interviewer will edit inputs and rerun, which a halt-on-change engine would refuse to do.
- **Chosen:** (c). Pre-commit halts unless the 15 files match `data.sha256` byte for byte. The engine halts only when a listed file is missing; a changed or unlisted file becomes a flagged issue, input hashes go to `run_manifest.json`, and `.DS_Store` is ignored.
- **Trade-off:** the engine runs on edited data, which the interview's "change an input" drill needs, while every change stays visible in `issues.json` and the run manifest. Edited data can never be committed by accident.
- **AI suggestion:** none on the split; the change to (c) was the user's. The AI built (a) as asked, and pointed out that a macOS `.DS_Store` in `data/` would trip it; the user then had `.DS_Store` ignored.

## D3. Human decisions go in an overrides file bound by a content hash

- **Date / commit:** 2026-12-04, `7ba4c13` (design; built in step 3)
- **Options:** (a) the engine auto-corrects obvious errors (for example remapping UK 2310 to 2300) and logs them as `assumed`; (b) flag only; (c) flag, and let a named human correct through `review/overrides.json`.
- **Chosen:** (c). Each override has a reviewer, a reason, an ISO date and a `target_sha256` of the content it was written for. Applied overrides are logged as `assumed`; an override whose target has changed is ignored and flagged as stale. Overrides cannot bypass a check or a format error.
- **Trade-off:** a correction needs a human step, and the output depends on the overrides file (hashed into the run manifest). In return the engine never guesses, and an old override cannot silently apply to edited data.
- **AI suggestion:** the AI first made overrides an optional late step and proposed auto-remapping 2310 as `assumed`. Not taken: the user made overrides mandatory in step 3. The AI then proposed the content hash, which was taken, and dropped the auto-remap.

## D4. JE-012 is held under the general rule

- **Date / commit:** 2026-12-04, `7ba4c13`
- **Options:** (a) a narrower rule that lets JE-012 post; (b) ask an LLM to judge; (c) keep the general rule `journal.period_already_booked` and hold JE-012 with JE-018 and JE-020.
- **Chosen:** (c). A human can release it with an override.
- **Trade-off:** JE-012 ("Accrue December power and fuel") is probably a legitimate accrual, so this is likely a false positive. Counts become 12 posted / 2 rejected / 6 held instead of the brief's first-read 13 / 2 / 5. No general rule in the data separates it from JE-020 without accounting judgment, and a rule written to let one journal through would be hard-coding by another name.
- **AI suggestion:** the AI recommended (c). Taken.

## D5. A null control figure is an object carrying its reason

- **Date / commit:** 2026-12-05, `00d90ab`
- **Options:** (a) plain `null` with reasons under an extra top-level key; (b) every figure as `{"value", "reason"}`; (c) plain numbers, and only a null becomes `{"value": null, "reason": "..."}`.
- **Chosen:** (c). Numbers are JSON numbers with exactly 2 decimals, written from `Decimal`.
- **Trade-off:** a reader sees two types under the same kind of key, but the file keeps exactly the 12 appendix keys and every number stays a number, as the appendix asks.
- **AI suggestion:** the AI recommended (c). Taken.

## D6. Python 3.12 pinned; everything runs through uv

- **Date / commit:** 2026-12-05, `34347d3`
- **Options:** (a) run scripts on whatever `python3` the machine has (3.9 on this Mac) and keep the code compatible; (b) pin 3.12 in `pyproject.toml` and `.python-version`, and run everything through `uv run`.
- **Chosen:** (b). `pnpm consolidate`, the tests and the pre-commit data check all run on 3.12 through uv.
- **Trade-off:** a reviewer needs uv, which the server already requires. In return the run no longer depends on the machine's Python.
- **AI suggestion:** the AI kept (a) alive with a `from __future__ import annotations` workaround. Not taken: the user had it pin 3.12.

## D7. The intercompany exchange difference in 7300 goes to owners of the parent

- **Date / commit:** 2026-12-05, `b3cb5f9` (difference posted) and `a8e8139` (profit attributed)
- **Options:** (a) split the 1,966.21 difference between owners and NCI by some group-wide share; (b) attribute it to the entities whose intercompany items produced it; (c) attribute it to owners of the parent.
- **Chosen:** (c). The intercompany items are between the US and the UK. The US is the parent and the UK is 100% owned, so no non-controlling interest holds any part of them, and none of the difference can belong to NCI. NCI's share of profit is computed from India's own lines only. Policy 5 says where the difference goes (7300), not who it belongs to.
- **Trade-off:** simple and correct for this group. If intercompany trading with a partly owned subsidiary appears, the part of the difference that arises on its side would belong partly to NCI, and this rule would need to change. The engine would not notice that on its own.
- **AI suggestion:** the AI attributed group-level differences to owners in step 5 and listed it as a choice to record, without giving the accounting reason. The reason here, that both parties are wholly owned, is the user's.
