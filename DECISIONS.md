# DECISIONS.md

My six most important design decisions, then every place `group_policies.md` is silent and what I chose. "What the AI suggested" cites the session record in `transcripts/formatted/Integraate sessions.md` by line, shortened below to `T:line`.

## Your 5 to 7 most important design decisions

### 1. Code detects, the agent judges, code calculates

| | |
|---|---|
| Options | (a) An LLM on the path that produces figures. (b) No LLM at all, with the agents only described in the architecture. (c) An offline review agent that judges only what the code flags, from a closed list; code checks each answer, the engine replays the saved decisions, and anything that moves a figure needs a named person. |
| What I chose | (c), after first building (b). The engine and the replay use the Python standard library only (`apps/server/pyproject.toml` has no runtime dependencies), so `pnpm consolidate` needs no API key and two runs give byte-identical files (`test_two_runs_are_byte_identical`). The agent's 7 decisions are in `review/agent_decisions.json`; I approved one, AD-003. |
| Trade-off | Each judgement now costs a model call, about $0.42 for all 7, and a person's approval when it moves a figure. In return the questions my keyword rule can't answer get reasoning and evidence, and still no figure depends on a model output nobody signed. The output follows the decisions on file, not a fresh call, so rerunning `pnpm review` can change the record. |
| What the AI suggested | First (b), with an optional `--suggest` mode (T:1031). When I asked for the agent on 6 December, it suggested a stricter approval rule than mine: any decision that moves a control figure needs a person, where I had said only low-confidence or high-impact ones. It also pointed out that the current models refuse a temperature setting, so replay, not temperature 0, is what keeps runs repeatable. That session comes after the transcripts in `transcripts/`. |
| Did I take it | (b) at first, with `--suggest` never built (T:1149). Then I moved to (c), because the PDF asks for an agentic system and mine existed only on paper. I took the stricter approval rule, and added that every mapping change needs a person too. |

### 2. Text in the data can only make an outcome stricter

| | |
|---|---|
| Options | (a) Ignore free text. (b) Flag text aimed at automated tools, but let the journal post on its numbers. (c) Hold any journal whose text addresses automated tools; text can never approve, post or exempt anything. |
| What I chose | (c). The JE-006 memo (`adjustments.json:112`) asks to be approved and left out of the report. It is reported in `issues.json` and the journal stays rejected; with its imbalance fixed it would still be held (`test_balanced_je006_is_still_held_for_its_memo`). Every CSV cell, markdown line and journal field is scanned (`4a179fe`). |
| Trade-off | An innocent memo that trips the phrase list is held until a reviewer releases it. The list is fixed English phrases, so wording it has never seen would not be caught. |
| What the AI suggested | (b): the first plan only flagged the text (T:974). |
| Did I take it | No. I changed it to hold, because in the follow-up session someone might fix JE-006's balance and it must not then post with that memo (T:1039). The AI then wrote the rule as "text can only make an outcome more cautious" (T:1054), and I kept that wording. |

### 3. Human decisions go in an overrides file bound by a content hash

| | |
|---|---|
| Options | (a) The engine corrects obvious errors itself, such as remapping UK 2310, and logs them as assumed. (b) Flag only. (c) Flag, and a named person corrects it in `review/overrides.json` with a reason, a date and a hash of the content they saw. |
| What I chose | (c). The only override, `review/overrides.json:4`, maps UK 2310 to 2300 and moves 180,000 out of revenue. If its target changes, it is ignored and flagged as stale. An override can't post a journal that is unbalanced, can't be mapped, or falls outside the period (`journal_decisions.py:32`). |
| Trade-off | A correction needs a person, and the output depends on the overrides file, whose hash goes in `run_manifest.json`; `pnpm consolidate --no-overrides` runs on the data as given. I also applied the 2310 override (`02f30c0`) before Integraate had answered my question about it. |
| What the AI suggested | Remap 2310 automatically as assumed, and make overrides an optional late step (T:1026, T:1020). |
| Did I take it | No: I made overrides required and moved them to step 3 (T:1042). The AI then proposed the content hash (T:1106), which I took. |

### 4. General journal rules only, so JE-012 is held

| | |
|---|---|
| Options | (a) Rules that name journal ids. (b) A narrower rule that lets JE-012 through. (c) General rules only; JE-012 is held with JE-018 and JE-020, and a person can release it. |
| What I chose | (c). No engine code names a journal or an account. The rules alone give 12 posted, 2 rejected, 6 held. The review agent then rejected JE-019 as a copy of JE-014, which I approved, so `output/control_figures_hc.json` has 12 posted, 3 rejected, 5 held. |
| Trade-off | JE-012 ("Accrue December power and fuel", `adjustments.json:221`) is probably a real accrual, so this is likely a false hold. The agent held it too, because the rows don't show whether the cost is already booked (AD-001). Released, the count is 13 posted (`test_override_releases_a_held_journal`). |
| What the AI suggested | Hold it under the general rule (T:1025). |
| Did I take it | Yes (T:1150). |

### 5. Missing data is null with a reason, never a fallback rate

| | |
|---|---|
| Options | (a) Convert the SGD bank with another rate type (the 1.7120 average) or the 1.7384 its booking implies. (b) Make every figure it touches null. (c) Report the rate as missing: `sgd_bank_gbp` is null with a reason, the line stays at its booked 23,010.00, and the issue lists every figure left partly unknown. |
| What I chose | (c). The rate finder tries an override, the rate as given, its inverse and a same-type cross rate, and otherwise reports it missing (`fx.py`). The issue on `tb_uk.csv:3` lists total_assets, group_profit, profit_owners, total_equity and sgd_bank_gbp. |
| Trade-off | Four figures are numbers that include an unconverted 23,010.00, so a reader has to read the issue. Adding a closing rate of 1.73 moves each of them by the predicted 111.39 (`test_adding_the_missing_sgd_rate_changes_what_was_predicted`). |
| What the AI suggested | (c), listing only total_assets as affected (T:1027). |
| Did I take it | Yes, and I widened it: the exchange difference policy 3 would post to 7300 is unknown too, so profit and equity are partly unknown as well (T:1040). |

### 6. Changed inputs are recorded, not halted on

| | |
|---|---|
| Options | (a) Halt any run whose inputs differ from the delivered pack. (b) Never check. (c) A strict byte-for-byte check at commit time; the engine runs on changed data and records each difference. |
| What I chose | (c). The engine flags a changed file as `pack.differs_from_delivery` and writes every input's hash to `run_manifest.json` (`test_changed_input_is_reported_not_halted`). The pre-commit hook stops edited data being committed (`lefthook.yml`). The engine halts only when a file is missing or its layout changes, and then names the file and line. |
| Trade-off | In the follow-up session someone can edit an input and rerun, which a halting engine would refuse. A changed number still flows into the figures; only the flag shows it changed. |
| What the AI suggested | Nothing on this split. Halting on any change was my first instruction (T:460), and the AI built it (`1dada1e`). The AI did point out that a macOS `.DS_Store` file would trip it (T:584). |
| Did I take it | I changed it to (c) myself, once I realised the inputs would be edited in the follow-up session (T:1633), and had `.DS_Store` ignored. |

## Where `group_policies.md` is silent

| Point | Options | What I chose | Trade-off | What the AI suggested | Did I take it |
|---|---|---|---|---|---|
| Near-duplicate journals | Exact copies only; compare descriptions; same company, date and accounts with amounts close | Hold a later journal on the same company, date and accounts when every amount is within 1% of the larger (`journal_rules.py:171`, `cd5d612`) | Catches a one-cent edit to JE-019; a 2% change or a different account still posts | Warned that exact matching misses a one-cent change, with no threshold (T:2327) | The 1% was mine (T:2786) |
| Booking-rate outlier | Outside the range of published rates for the year; far from the median of the company's other bookings; no check | Flag a booking more than 2% from the median of the same company's bookings in the same currencies (`ic_transit.py:26`, `b3cb5f9`); INV-US-2257 is 1.3370 against 1.2690 | With only four bookings the median is a weak benchmark; it flags only and changes no figure | First the published-rate range 1.2530–1.2840 (T:990); when building, the AI switched to the 2% median rule without asking me (T:3270) | I kept the 2% rule after the fact |
| When sub-ledgers are checked | Against the TB before or after manual journals | Before: both come from the same year-end ERP export (`reconcile.py`, `67ab691`) | JE-011's 9,400 write-off isn't counted, so the UK receivables gap shows as 45,000 rather than 35,600 | Before journals (T:2934) | Yes |
| Which source gives ownership | `entities.csv` (80); the acquisition note (80%); halt if they differ | `entities.csv` drives NCI and goodwill; the note is only cross-checked (`note.vs_entities`) | If they ever disagree, the figures follow `entities.csv`, with a flag | Raised it as an open question, without a recommendation | The choice was mine (T:2787) |
| NCI's share of India's translation difference | All to owners; 20% to NCI | 20%: 21,648.85 of India's 108,244.27 loss moves to NCI (entry E05 in `output/eliminations.csv`) | None I can see; it is the standard treatment. I also asked Integraate (question 3) | 20% (T:1028) | Yes (T:1146) |
| Who owns the 1,966.21 IC leftover in 7300 | Split with NCI; by company; owners only | Owners: the intercompany is between the US and the UK, both wholly owned, so no NCI holds any of it | Would need changing if a partly owned company traded intercompany | Owners, but without giving a reason (T:3433) | Yes; the reason is mine (T:3441) |
| JE-017, dated 6 January 2025 | Reject under policy 6; post as an event after the year end that changes FY2024; hold for review | Reject; an override can't post it either (`journal_decisions.py:32`, `4a179fe`) | If the Fabrikam rebate belongs to 2024, revenue is 22,000 USD (17,214.40 GBP at 1.2780) too high | Reject (T:976), and listed it as a possible clarifying question (`docs/assignment/northwind-brief.md:144,241`) | Yes; I didn't spend one of my three questions on it |
| How a null control figure carries its reason | Plain null with reasons under an extra key; every figure as an object; an object only for nulls | `{"value": null, "reason": …}` for nulls only; every other figure stays a plain number (`00d90ab`) | Risk: the appendix asks for "a number, or null with a reason", so a grader that tests for a bare `null` sees an object. The file keeps exactly the 12 keys | An object only for nulls (T:1458) | Yes |
