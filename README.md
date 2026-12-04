# Northwind Group consolidation

Take-home for the **AI Agentic Engineer** role at **Integraate Innovations**, bundle **NWG-D0BC**.

A deterministic Python engine that consolidates the fictional Northwind Group (US parent in USD, UK subsidiary in GBP, 80% Indian subsidiary in INR acquired on 1 July 2024) into FY2024 group statements in GBP. One command reads the data pack as delivered, reports every problem it finds, and writes the statements, the consolidated trial balance, the eliminations and the control figures to `output/`, each figure traceable to its source rows. No LLM produces or touches a figure.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (installs Python 3.12 for you)
- Node.js 22+ and pnpm 11 (`corepack enable`), used only as the command runner and for the pre-commit hook

## Set up

```bash
pnpm bootstrap      # pnpm install + uv sync
```

## Run

```bash
pnpm consolidate
```

This runs `uv run --directory apps/server python -m consolidation` and writes to `output/`:

| File | Contents |
|---|---|
| `consolidated_tb.csv` | Group trial balance in GBP; each balance with its source rows and the elimination entries posted to it |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json` | Group statements in GBP, with non-controlling interest and the translation reserve |
| `eliminations.csv` | Every consolidation entry, with the source rows it eliminates |
| `issues.json` | Every problem found: file, line, amount, and what the engine did (blocked, assumed, flagged) |
| `control_figures_hc.json` | The 12 control figures from the PDF appendix |
| `run_manifest.json` | Input hashes, overrides used, journal decisions, check results |

Exit codes: `0` written; `1` an invariant check failed (only `issues.json` and `run_manifest.json` are written); `2` halted on a missing input or a changed file layout, with the file and line.

Options: `--data <dir>` to run on another copy of the data, `--output <dir>`, `--overrides <file>` (default `review/overrides.json`), or `--no-overrides` to run on the data exactly as given, for example `pnpm consolidate --no-overrides`.

Two runs on the same inputs give byte-identical files.

## Human decisions

The engine never corrects data. A reviewer records a decision in `review/overrides.json` with their name, a reason and a date, bound by a hash to the content they saw; if that content changes, the override is ignored and flagged. To get the target block for an override:

```bash
uv run --directory apps/server python -m consolidation.load.overrides journal JE-012
uv run --directory apps/server python -m consolidation.load.overrides mapping UK 2310
uv run --directory apps/server python -m consolidation.load.overrides rate GBP SGD closing 2024-12-31
```

## Check

```bash
pnpm test           # pytest, including independent recomputes of the key figures
pnpm lint           # ruff, check only
pnpm typecheck      # mypy
pnpm ready          # ruff fix + format, then mypy
```

The pre-commit hook (lefthook) runs gitleaks, a byte-for-byte check that the data pack is as delivered, ruff, mypy and the tests. CI runs the same and then the consolidation.

## Layout

```
apps/server/consolidation/   the engine: loaders, rules, FX, acquisition, eliminations, statements, checks, writers
apps/server/tests/           pytest suite
docs/Northwind_TakeHome_v2/  the data pack and brief as delivered (never edited)
docs/architecture.md         architecture document
docs/DECISIONS-log.md        design decisions (DECISIONS.md is drawn from it)
docs/AI-mistakes.md          what the AI got wrong and the commits that fixed it (feeds VALIDATION.md)
docs/assignment/             working notes: brief, build plan, requirements tracker
review/overrides.json        human decisions applied to the run
output/                      generated; committed at submission
```

## AI session capture

Every Claude Code session is recorded by [Entire](https://entire.com) as a checkpoint linked to the commit it produced (`Entire-Checkpoint` trailer), stored under `refs/entire/checkpoints/*`. Settings are in `.entire/settings.json` and the Claude Code hooks in `.claude/settings.json`. Agent rules are in `CLAUDE.md` and the engine rules in `.agents/skills/consolidation/SKILL.md`.

```bash
entire checkpoint list              # checkpoints on this branch
entire checkpoint explain <id>      # prompt, transcript and files behind a checkpoint
```
