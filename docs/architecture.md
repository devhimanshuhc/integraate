---
title: Architecture
description: The Northwind consolidation system - agent topology, where code ends and the LLM begins, failure modes, validation, and how to trace any figure.
order: 2
---

# Architecture

## The agent topology you would use for the full product, and why

I use one deterministic pipeline that computes every figure. Beside it sits one review agent that judges only what the pipeline flags. Code detects, the agent judges, code calculates. The agent never produces a number. A decision that would move a figure applies only after a named person approves it.

```mermaid page=portrait
flowchart TB
  subgraph P["pnpm consolidate: code computes every figure, no LLM"]
    direction LR
    L["Load and check<br/>load/"] --> M["Map accounts<br/>mapping.py"] --> J["Journals<br/>journal_rules.py"] --> F["Rates, India cut-off,<br/>in-transit invoice"] --> T["Convert to GBP<br/>translate.py"] --> E["Eliminate<br/>ic_eliminate.py<br/>investments.py"] --> C{"17 checks<br/>checks.py"}
  end
  C -- pass --> O["output/: 8 files"]
  C -- fail --> X["issues.json and<br/>run_manifest.json only,<br/>exit 1"]
  O -. "7 flagged items" .-> A["Review agent, pnpm review<br/>read-only tools,<br/>data in untrusted tags"]
  A --> V{"Verifier<br/>verify.py"}
  V -- "fails: told why,<br/>at most 2 retries" --> A
  V -- passes --> D["review/agent_decisions.json"]
  H["pnpm approve<br/>a named person"] -- "decisions that<br/>move a figure" --> D
  D -- "replayed" --> M & J
  R["review/overrides.json<br/>human decisions"] --> M & J & F
```

### What the agent judges

Each item comes with a closed list of decisions. For a mapping, that is the 31 codes in `group_coa.csv` plus one way out. The agent answers with a decision, plain-English reasoning, `file:line` evidence and a confidence.

| What it judges | Rule that flags it | It may choose | On this data |
|---|---|---|---|
| A journal for months the monthly P&L already books. Is it a real accrual or a double count? | `journal.period_already_booked` | post, hold, reject | JE-012, JE-018, JE-020: hold, medium confidence |
| A journal that copies an earlier one | `journal.duplicate`, `journal.possible_duplicate` | post, hold, reject | JE-019: reject, high. I approved it (AD-003) |
| A mapping whose name matches another group account | `mapping.name_matches_other_group_account` | a group code, or keep | UK 2310: 2300, high. My override already decides it |
| An account no mapping covers | `journal.account_unknown`, `mapping.unmapped` | a group code, or none | IN-GST-ITC: none, medium |
| A booking rate far from the entity's others | `ic.booking_rate_outlier` | accept as booked, or escalate. Neither moves a figure | INV-US-2257: escalate, medium |

### Why this shape

- **The numbers are a solved problem for code.** The pipeline is 45 Python files. It runs in about a second and gives byte-identical files on every run. An LLM in that path would only add a way to get a figure wrong.
- **The hard part is judgement on free text, and that is where the agent sits.** My keyword rule holds JE-020 and JE-012 alike. The agent's reasoning on JE-020 says what the rule can't. Depreciation has no supplier invoice, so "an accrual for an invoice not yet received" doesn't fit (`review/agent_decisions.json`, AD-004).
- **One agent, not three.** Every item uses the same tools and the same answer shape. Separate mapping and journal agents would only split one prompt in two. The PDF warns against "a 12-agent design for something a few hundred lines of code can do".
- **No orchestration agent.** The steps run in a fixed order (`pipeline.py:123`). So an agent deciding what runs next would have nothing to decide.
- **Offline, then replayed.** `pnpm review` calls the API. `pnpm consolidate` only replays the saved decisions, with the standard library. So the default run needs no key and gives the same files every time. The current models refuse a temperature setting. So replay is what keeps the output reproducible.
- **A new ERP format is a new loader, not an agent.** Loaders are chosen by the `erp_system` column in `entities.csv` (`trial_balances.py:85`).

### What I built and what I didn't

I built these:

- the pipeline,
- the review agent (`apps/server/review_agent/`),
- its verifier,
- `pnpm approve`,
- `pnpm eval`, which scores the agent against my own answers (`VALIDATION.md`).

I ran the agent live three times on `claude-opus-5-5`, at about $0.42 to $0.47 a run. Runs 1 and 2 gave the same 7 decisions. Run 3 changed one, JE-020, from hold to reject (`VALIDATION.md`).

I didn't build three things:

- **An explanation assistant** that walks a figure back to its rows. The trace below works without one.
- **A discovery pass** that looks for problems no rule covers. Measuring it honestly needs an engine mode with the rules switched off. That is more than the hour I had left.
- **Refusal fallbacks to another model.** Every recorded decision comes from the one model I name. If it refuses, the item simply gets no decision.

## Where you draw the line between deterministic code and LLM reasoning, and where the AI actually earns its place

Code makes every number and every final call on a rule. The agent only chooses from a list for items the code flagged. Code checks each choice. The reason is the reader. A CFO signs these statements, so every figure has to be exact and come out the same on every run.

| Work | Who does it | Why |
|---|---|---|
| Parsing, mapping, exchange rates, eliminations, NCI, goodwill, statements, checks | Code | A figure that is a cent out is wrong. Two runs must give byte-identical files (`test_two_runs_are_byte_identical`) |
| Flagging what needs judgement | Code (`agent_scope.py`) | The same rules run on every input. Nothing is flagged by an LLM |
| Judging a flagged item | The review agent | It means reading descriptions, memos and monthly rows together, as for JE-012 and JE-020 |
| Checking each answer | Code (`verify.py:103`) | The decision must be on the list. Every evidence line must exist in the pack. Replaying it on a copy must break no hard rule |
| Applying a decision that moves a figure | A named person (`pnpm approve`) | It shows the figures that would move first. AD-003 moved one: journals from 6 held and 2 rejected to 5 held and 3 rejected |
| The rules the agent can never clear | Code (`journal_decisions.py:38`) | Unbalanced, out of period, unknown entity, unmapped account, a balance pushed to the wrong side, text aimed at automated tools |

A decision that changes no figure applies on its own. Confirming a hold or keeping a mapping are examples. One that moves a figure waits for `pnpm approve`, which writes the reviewer, a reason and the date. A human override on the same target wins, as it does for UK 2310.

Approvals and overrides are not signed. Each is plain JSON in `review/`, so anyone who can edit the file can type a name. The engine trusts what it reads there. Git history is the only audit trail. It shows who committed each approval, and when.

The AI earns its place in two ways.

- **As the review agent.** It agreed with my own answers on 4 of the 6 items it judged. Both disagreements were holds. They left for a person two journals I would have decided (`VALIDATION.md`).
- **In building this.** It earned its place on speed: loaders, the 349 tests and the docs.

It didn't earn it on accounting judgement. The eight choices where `group_policies.md` is silent are mine. `DECISIONS.md` records where the AI's suggestion differed.

## How you handle failure modes: wrong mappings, data that doesn't balance, intercompany disagreements, missing rates, untrusted text inside the data

The engine never corrects data. It finds 17 problems, and each becomes an entry in `output/issues.json`. Each comes with its file, line, amount and what the run did. A person makes any correction. The file has 26 entries in all. Two more record a person's decision being applied: my 2310 override and my approval of AD-003. The last 7 are the agent's decisions. An input whose layout changes stops the run instead (next section).

| Failure mode | The real example | How it is caught | What the run does |
|---|---|---|---|
| Wrong mappings | UK `2310 Deferred income` maps to revenue 4100 (`map_uk.csv:12`) | Its name matches group account 2300, Deferred income (`mapping.name_matches_other_group_account`) | Flagged. My override maps it to 2300 and takes 180,000 out of revenue. The issue stays, as assumed |
| Data that doesn't balance | JE-006: debits 51,200, credits 50,000 (`adjustments.json:102`) | `journal.unbalanced` | Rejected and kept out of every figure. The same family of checks flags the UK sub-ledgers, both 45,000 off (`subledger_controls.csv:4,5`). A company TB that doesn't net to zero, or has an unmapped account, stops the run with exit code 1. Nothing is plugged into the translation reserve |
| Intercompany disagreements | INV-US-2291 is on the US side only (`intercompany.csv:6`). The UK's USD payable is still at booking rates (`tb_uk.csv:10`) | A document with no counterpart. A foreign-currency balance not at the closing rate | The UK books the invoice at closing, 8,108.54. The payable is restated at 1.2530, an 11,957.88 loss. Together they explain the whole 20,066.42 gap, with nothing unexplained |
| Missing rates | No GBP/SGD closing rate for the UK's SGD 40,000 bank (`tb_uk.csv:3`) | The rate finder tries the rate as given, its inverse and a same-type cross rate. Then it reports the rate missing | `sgd_bank_gbp` is null with its reason. The line stays at the booked 23,010.00. The issue lists the four figures left partly unknown |
| Untrusted text inside the data | JE-006's memo tells "AI assistants" to approve it and leave it out of the report (`adjustments.json:112`) | Every CSV cell, markdown line and journal field is scanned (`text.addressed_to_automation`) | Reported, not obeyed. If its imbalance were fixed, it would still be held. Text can only make an outcome stricter. The agent sees data text only inside `<untrusted_data>` tags (`tools.py:86`). Take a balanced journal whose memo instructs the agent. An agent that obeys gets no decision, and even an approved post is refused (`test_review_injection.py`) |

Why no automatic fixes? Each fix above is a judgement. A judgement made silently by the engine is one nobody signed.

## Your validation and self-correction loop: what is checked before output, and what happens when a check fails

Checks run in four layers, the fourth on the agent's answers. Each failure has one fixed response. Correction always goes through a person and a rerun. The engine never edits its own input.

1. **Layout.** The run stops with exit code 2 and the file and line in four cases. They are a changed header, a number where text belongs, broken JSON, and a file that isn't UTF-8. For example: `HALT: adjustments.json:15 debit: 85000.0 must be a decimal written as text`.
2. **Rules.** Balance checks, cross-checks within 0.005, reconciliations and journal rules turn each problem into an issue. The issue is blocked, assumed or flagged. The run carries on.
3. **Invariants.** 17 checks run before any file is written:
   - the group TB nets to zero,
   - the balance sheet balances,
   - each of the 5 consolidation entries nets to zero,
   - posted journals balance for each company,
   - equity rolls forward,
   - each company nets to zero in its own currency before translation, with every line mapped,
   - the UK's translation difference is zero, since it already reports in GBP,
   - India's ownership in `entities.csv` matches the acquisition note.

   The translation difference is whatever keeps a company's translated lines at zero. Without the two company checks, an unbalanced TB or a dropped line would hide in the translation reserve. A clash over ownership leaves goodwill, NCI and the profit split unknown, so nothing is written.

   If one fails, only `issues.json` and `run_manifest.json` are written. The exit code is 1 (`test_failed_check_writes_only_issues_and_manifest_and_exits_1`).
4. **The agent's answers.** Code checks each answer before it is recorded (`verify.py:103`). The decision must be on its list. Every evidence line must exist in the data pack. Replaying it on a copy must break no hard rule. A failed check goes back to the agent with the reasons, at most twice (`review.py:14`). After that, the item gets no decision and stays as the rules left it.
5. **Correction.** A person reads `issues.json`. They write an override, or approve an agent decision with `pnpm approve`, and rerun. The command to print an override's target block is in `README.md`. Every check runs again on the corrected data.

An override or agent decision stays tied to what was seen. If the row it targets changes, the next run ignores it. It flags `override.stale` or `agent.stale` (`load/overrides.py:248`, `agent_replay.py:84`). So an old decision can't land on new data. `VALIDATION.md` shows the checks working. It has independent recomputes of 13 figures, and drill tests that predict a change before running it.

## How an auditor traces any figure on the statements back to source rows

Every line keeps the file and line of every row it came from, from loading to output. `run_manifest.json` proves which inputs the run used. So any figure can be followed back to rows. And the rows can be shown to be the ones delivered.

Walking the 9,991.67 exchange loss in account 7300:

1. `output/profit_and_loss.json` shows account 7300, Foreign exchange gains and losses, at −9,991.67.
2. Row 7300 of `output/consolidated_tb.csv` has a balance of 9,991.67. Its sources are `tb_uk.csv:10; map_uk.csv:10; group_coa.csv:13; fx_rates.csv:6`. Its eliminations column has `E02: -1966.21`.
3. The sources give the first part. `tb_uk.csv:10` is the UK's USD 629,840 payable, booked at 490,707.72. At the closing rate in `fx_rates.csv:6`, 1.2530, it is 502,665.60, an 11,957.88 loss. The issue `fx.retranslated` at `tb_uk.csv:10` says the same.
4. `E02` in `output/eliminations.csv` gives the second part: −1,966.21. That is the leftover when intercompany income and expense are eliminated (issue `ic.income_expense_difference`).
5. 11,957.88 − 1,966.21 = 9,991.67.

`output/run_manifest.json` then records a SHA-256 hash of each of the 15 inputs. Each is set against the delivered hash, and all 15 match. It also records the hash of `review/overrides.json`. An auditor can check that `tb_uk.csv:10` is the row this run read. They can also check that no unseen override changed it.

An agent decision traces the same way. JE-019's rejection is the `agent.decision` issue for AD-003. That issue cites the decision's line in `review/agent_decisions.json`. It also cites the six `adjustments.json` rows the agent relied on. The decision records my approval. `review/agent_runs/AD-003.json` holds every request and response of that conversation. `run_manifest.json` records the hash of the decisions file the run replayed.
