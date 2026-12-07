# Northwind Group consolidation

I built a Python engine for the Integraate Innovations AI Agentic Engineer take-home (bundle NWG-D0BC). It consolidates the fictional Northwind Group into FY2024 group accounts in GBP. The engine is deterministic. The same inputs always give the same files.

- One command reads the 15 input files as delivered.
- It finds 17 problems. `issues.json` has 26 entries: those 17, 2 human decisions being applied, and the review agent's 7 decisions.
- It writes 8 files to `output/`, and every figure is traced to its source rows.
- A review agent judges the 7 items those rules flag for judgement.
- Code checks every answer the agent gives.
- A decision that moves a figure applies only after I approve it.
- No LLM produces a figure.

Terms I use throughout:

- **Consolidation:** turning the three companies' books into one set of group accounts, as if they were one company.
- **LLM:** a large language model, the AI behind the review agent.
- **Override:** a decision a person records by hand, with a name and a reason.
- **Invariant check:** a check that must always pass, such as the balance sheet balancing.

## Setup and run instructions

I need two tools:

- [uv](https://docs.astral.sh/uv/), which installs Python 3.12.
- Node.js 22+ with pnpm 11 (`corepack enable`). I use it only to run commands and the pre-commit hook.

```bash
pnpm bootstrap      # installs everything: pnpm install, then uv sync
pnpm consolidate    # writes output/ in about a second
```

| Exit code | Meaning |
|---|---|
| `0` | All 8 files written |
| `1` | An invariant check failed. Examples: a company TB that doesn't net to zero, an unmapped account, or an ownership clash with the acquisition note. Only `issues.json` and `run_manifest.json` are written |
| `2` | A file is missing or its layout changed. The message names the file and line |

Options go straight after the command, for example `pnpm consolidate --no-overrides`. A relative path is read from the folder you run the command in:

| Option | What it does |
|---|---|
| `--data <dir>` | Runs on another copy of the data, for example one you have edited |
| `--output <dir>` | Writes somewhere other than `output/` |
| `--overrides <file>` | Reads human decisions from another file (default `review/overrides.json`) |
| `--no-overrides` | Runs without human overrides |
| `--agent-decisions <file>` | Replays review-agent decisions from another file (default `review/agent_decisions.json`, used when present) |
| `--no-agent` | Runs without the review agent's decisions. Add `--no-overrides` too to run on the data exactly as given |

Two runs on the same inputs give byte-identical files. A fresh clone reproduces my output byte for byte. `pnpm consolidate` never calls an LLM and needs no API key. It replays the agent's saved decisions.

The review agent has its own commands:

| Command | What it does |
|---|---|
| `pnpm review` | Asks the agent about each flagged item. Writes `review/agent_decisions.json` and `review/agent_runs/`. Needs `ANTHROPIC_API_KEY`, in the environment or in root `.env` (gitignored). To set it up, copy `.env.example` to `.env`. It never prints the key. It checks for the key first, and stops with a clear message if the key is missing. About $0.42 for all 7 items on `claude-opus-5-5`. It won't overwrite an existing record without `--replace` |
| `pnpm review --out <file>` | The same, but writes the decisions to `<file>` and the transcripts to `agent_runs/` beside it. Use this to try the agent. It leaves the committed record in `review/` untouched |
| `pnpm approve AD-003 --show` | Shows a decision, its reasoning, the control figures it moves and its status. Works on any decision, including one already approved. Read only, writes nothing |
| `pnpm approve AD-003 --reason "..."` | Records my name, the reason and the date on that decision |
| `pnpm eval` | Scores the agent against my own answers in `review/eval_expected.json` |

## Required outputs

| File | What it holds |
|---|---|
| `consolidated_tb.csv` | The group trial balance in GBP. A trial balance lists every account and its balance. Each balance comes with its source rows and the consolidation entries posted to it |
| `balance_sheet.json`, `profit_and_loss.json`, `changes_in_equity.json` | The group statements in GBP. They include non-controlling interest, the 20% of India the group doesn't own. They also include the translation reserve, the gains and losses from converting currencies |
| `eliminations.csv` | Every consolidation entry, E01 to E05, with the source rows it eliminates |
| `issues.json` | Every problem found: file, line, amount, and whether the engine blocked, assumed or flagged it |
| `control_figures_hc.json` | The 12 control figures from the PDF appendix |
| `run_manifest.json` | Extra: input hashes, the overrides and agent decisions used, every journal decision, the check results |

Headline figures from `output/control_figures_hc.json`:

| Figure | Value |
|---|---|
| Group revenue | 28,301,607.81 |
| Group profit | 2,831,865.53 |
| Total assets | 28,596,245.74 |
| Total equity | 18,407,219.52 |
| `sgd_bank_gbp` | null, because the data has no GBP/SGD closing rate |
| Journals | 12 posted, 3 rejected, 5 held |

JE-019 is rejected by the agent's AD-003, which I approved.

## Deliverables

| # | What the PDF asks for | Where it is |
|---|---|---|
| 1 | Architecture document | [`docs/architecture.md`](docs/architecture.md) |
| 2 | Working prototype in a Git repo | `apps/server/consolidation/` (engine), `apps/server/review_agent/` (review agent), `apps/server/tests/` (349 tests) |
| 3 | `DECISIONS.md` | [`DECISIONS.md`](DECISIONS.md) |
| 4 | `VALIDATION.md` | [`VALIDATION.md`](VALIDATION.md) |
| 5 | AI tool transcripts | [`transcripts/`](transcripts/), see "Using AI tools" below |
| 6 | One-page reflection | [`docs/reflection.md`](docs/reflection.md) |

Supporting documents:

| Document | What it is |
|---|---|
| [`docs/understanding-the-data.md`](docs/understanding-the-data.md) | The task, the 15 files and every trap, explained for someone who doesn't know accounting |
| [`docs/WRITING-RULES.md`](docs/WRITING-RULES.md) | The rules every handed-in document follows |
| [`docs/DECISIONS-log.md`](docs/DECISIONS-log.md) | My running log of decisions, including tooling ones. `DECISIONS.md` is drawn from it |
| [`docs/AI-mistakes.md`](docs/AI-mistakes.md) | My running log of AI mistakes. `VALIDATION.md` is drawn from it |
| [`docs/assignment/northwind-brief.md`](docs/assignment/northwind-brief.md) | My first reading of the PDF and the data |
| [`docs/assignment/build-plan.md`](docs/assignment/build-plan.md) | The design I agreed before building: modules, data flow, which rule catches each trap |
| [`docs/assignment/agent-plan.md`](docs/assignment/agent-plan.md) | The review agent plan: what it may judge, what it can never clear, and the build order |
| [`review/`](review/) | My overrides, the agent's decisions with a transcript per item, and my answers for the eval |
| [`docs/assignment/requirements.md`](docs/assignment/requirements.md) | Every PDF requirement, where I meet it, and its status |
| [`docs/Northwind_TakeHome_v2/`](docs/Northwind_TakeHome_v2/) | The PDF and data pack as delivered. Never edited |

## Printing the architecture doc and the reflection

The PDFs in `docs/` are the printed versions of both, on A4. The assignment sets the limits: the architecture doc at 6 pages and the reflection at 1 page.

| PDF | Pages | Made with |
|---|---|---|
| [`docs/architecture.pdf`](docs/architecture.pdf) | 5 | A Markdown-to-PDF tool that draws the Mermaid diagram |
| [`docs/reflection.pdf`](docs/reflection.pdf) | 1 | pandoc at 11pt with 1-inch margins |

To make the reflection PDF again, you need pandoc and a LaTeX install with `xelatex`. The new PDF has a new date stamp. So git shows `docs/reflection.pdf` as changed, even when the text is the same:

```bash
pandoc docs/reflection.md -o docs/reflection.pdf --pdf-engine=xelatex -V fontsize=11pt -V geometry:margin=1in -V mainfont=Helvetica -V papersize=a4
```

## Traceability, repeatable runs, and human override

The engine never corrects data. A person decides instead, and records the decision in `review/overrides.json`. An example is the UK mapping of account 2310 to revenue. Each override holds:

- the person's name,
- a reason,
- a date,
- a hash (a fingerprint) of the content they saw.

If that content later changes, the override is ignored and flagged. To get the block to paste:

```bash
uv run --directory apps/server python -m consolidation.load.overrides journal JE-012
uv run --directory apps/server python -m consolidation.load.overrides mapping UK 2310
uv run --directory apps/server python -m consolidation.load.overrides rate GBP SGD closing 2024-12-31
```

To check the work:

```bash
pnpm test           # 349 tests, including independent recomputes, input-change drills and
                    # the review agent against replayed responses (no network)
pnpm lint           # ruff, check only
pnpm typecheck      # mypy
pnpm ready          # ruff fix and format, then mypy
```

The pre-commit hook runs five checks:

- gitleaks, which looks for secrets,
- a byte-for-byte check that the data pack is as delivered,
- ruff,
- mypy,
- the tests.

CI runs the same and then the consolidation.

## Using AI tools

I built this with Claude Code. Every session is in [`transcripts/`](transcripts/):

- [`transcripts/formatted/Integraate sessions.md`](transcripts/formatted/Integraate%20sessions.md): the readable version (also as `.docx`). `DECISIONS.md` cites it by line.
- `transcripts/entire/`: the raw exports, in four parts. Part 4 covers 5 to 7 December, sessions 4 and 5, including the review agent.

I redacted only personal email addresses and one local login token. Dead ends and mistakes are left in.

- The rules I gave the AI are in `CLAUDE.md` and `.agents/skills/consolidation/SKILL.md`.
- The AI's mistakes, each with the commit that fixed it, are in `VALIDATION.md`.
- [Entire](https://entire.com) also records each session as a checkpoint linked to its commits (`entire checkpoint list`).

## What I didn't do

- **No LLM in** `pnpm consolidate`**.** The review agent runs only in `pnpm review`. Its decisions are replayed, because every figure has to be reproducible (`DECISIONS.md`, decision 1).
- **No explanation assistant and no discovery pass.** The architecture says why (`docs/architecture.md`, "What I built and what I didn't").
- **The transcripts end at 01:30 PM on 7 December.** That is just before the commit that added part 4. So that commit, and the rest of session 5, are not in them.
