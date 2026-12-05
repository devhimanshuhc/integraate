# Northwind Group consolidation

I built a deterministic Python engine that consolidates the fictional Northwind Group into FY2024 group accounts in GBP, for the Integraate Innovations AI Agentic Engineer take-home (bundle NWG-D0BC). One command reads the 15 input files as delivered, reports the 18 problems it finds, and writes 8 files to `output/`, every figure traced to its source rows. No LLM produces or touches a figure.

## Setup and run instructions

I need two tools: [uv](https://docs.astral.sh/uv/), which installs Python 3.12, and Node.js 22+ with pnpm 11 (`corepack enable`), which I use only to run commands and the pre-commit hook.

```bash
pnpm bootstrap      # installs everything: pnpm install, then uv sync
pnpm consolidate    # writes output/ in about a second
```

| Exit code | Meaning |
|---|---|
| `0` | All 8 files written |
| `1` | An invariant check failed; only `issues.json` and `run_manifest.json` are written |
| `2` | A file is missing or its layout changed; the message names the file and line |

Options go straight after the command, for example `pnpm consolidate --no-overrides`:

| Option | What it does |
|---|---|
| `--data <dir>` | Runs on another copy of the data, for example one you have edited |
| `--output <dir>` | Writes somewhere other than `output/` |
| `--overrides <file>` | Reads human decisions from another file (default `review/overrides.json`) |
| `--no-overrides` | Runs on the data exactly as given |

Two runs on the same inputs give byte-identical files, and a fresh clone reproduces my output byte for byte.

## Required outputs

| File | What it holds |
|---|---|
| `consolidated_tb.csv` | The group trial balance in GBP: each balance with its source rows and the consolidation entries posted to it |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json` | The group statements in GBP, with non-controlling interest and the translation reserve |
| `eliminations.csv` | Every consolidation entry, E01 to E05, with the source rows it eliminates |
| `issues.json` | Every problem found: file, line, amount, and whether the engine blocked, assumed or flagged it |
| `control_figures_hc.json` | The 12 control figures from the PDF appendix |
| `run_manifest.json` | Extra: input hashes, the overrides used, every journal decision, the check results |

Headline figures from `output/control_figures_hc.json`: group revenue 28,301,607.81, group profit 2,831,865.53, total assets 28,596,245.74, total equity 18,407,219.52. `sgd_bank_gbp` is null, because the data has no GBP/SGD closing rate. Journals: 12 posted, 2 rejected, 6 held.

## Deliverables

| # | What the PDF asks for | Where it is |
|---|---|---|
| 1 | Architecture document | [`docs/architecture.md`](docs/architecture.md) |
| 2 | Working prototype in a Git repo | `apps/server/consolidation/` (engine), `apps/server/tests/` (243 tests) |
| 3 | `DECISIONS.md` | [`DECISIONS.md`](DECISIONS.md) |
| 4 | `VALIDATION.md` | [`VALIDATION.md`](VALIDATION.md) |
| 5 | AI tool transcripts | [`transcripts/`](transcripts/), see "Using AI tools" below |
| 6 | One-page reflection | [`docs/reflection.md`](docs/reflection.md) |

Supporting documents:

| Document | What it is |
|---|---|
| [`docs/understanding-the-data.md`](docs/understanding-the-data.md) | The task, the 15 files and every trap, explained for someone who doesn't know accounting |
| [`docs/WRITING-RULES.md`](docs/WRITING-RULES.md) | The rules every handed-in document follows |
| [`docs/DECISIONS-log.md`](docs/DECISIONS-log.md) | My running log of decisions, including tooling ones; `DECISIONS.md` is drawn from it |
| [`docs/AI-mistakes.md`](docs/AI-mistakes.md) | My running log of AI mistakes; `VALIDATION.md` is drawn from it |
| [`docs/assignment/northwind-brief.md`](docs/assignment/northwind-brief.md) | My first reading of the PDF and the data |
| [`docs/assignment/build-plan.md`](docs/assignment/build-plan.md) | The design I agreed before building: modules, data flow, which rule catches each trap |
| [`docs/assignment/requirements.md`](docs/assignment/requirements.md) | Every PDF requirement, where I meet it, and its status |
| [`docs/Northwind_TakeHome_v2/`](docs/Northwind_TakeHome_v2/) | The PDF and data pack as delivered; never edited |

## Traceability, repeatable runs, and human override

The engine never corrects data. When a person decides something, such as the UK mapping of account 2310 to revenue, they record it in `review/overrides.json` with their name, a reason, a date and a hash of the content they saw. If that content later changes, the override is ignored and flagged. To get the block to paste:

```bash
uv run --directory apps/server python -m consolidation.load.overrides journal JE-012
uv run --directory apps/server python -m consolidation.load.overrides mapping UK 2310
uv run --directory apps/server python -m consolidation.load.overrides rate GBP SGD closing 2024-12-31
```

To check the work:

```bash
pnpm test           # 243 tests, including independent recomputes and input-change drills
pnpm lint           # ruff, check only
pnpm typecheck      # mypy
pnpm ready          # ruff fix and format, then mypy
```

The pre-commit hook runs gitleaks, a byte-for-byte check that the data pack is as delivered, ruff, mypy and the tests. CI runs the same and then the consolidation.

## Using AI tools

I built this with Claude Code. Every session is in [`transcripts/`](transcripts/):

- [`transcripts/formatted/Integraate sessions.md`](transcripts/formatted/Integraate%20sessions.md): the readable version (also as `.docx`). `DECISIONS.md` cites it by line.
- `transcripts/entire/`: the raw exports, in three parts.

I redacted only personal email addresses; dead ends and mistakes are left in. The rules I gave the AI are in `CLAUDE.md` and `.agents/skills/consolidation/SKILL.md`. The AI's mistakes, each with the commit that fixed it, are in `VALIDATION.md`. Sessions are also recorded by [Entire](https://entire.com) as checkpoints linked to their commits (`entire checkpoint list`).

## What I didn't do

- **No AI assistants in the engine.** The architecture describes three; I built none, because every figure had to be reproducible (`DECISIONS.md`, decision 1).
- **The architecture document is not finished.** Its first section is written; the other four are one-line outlines.
- **`output/` is not committed yet.** It is ignored while I build (`.gitignore:60-62`), and I will commit it at submission so a rerun can be compared byte for byte.
- **The transcripts stop at 05:10 on 5 December.** I will re-export them at submission.
