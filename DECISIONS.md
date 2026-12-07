# DECISIONS.md

My six most important design decisions come first. Then come the places where `group_policies.md` says nothing, and what I chose there. "What the AI suggested" cites the session record in `transcripts/formatted/Integraate sessions.md` by line. Below, that is shortened to `T:line`.

## Your 5 to 7 most important design decisions

### 1. Code detects, the agent judges, code calculates

| | |
|---|---|
| Options | (a) An LLM (the AI model) on the path that produces figures. (b) No LLM at all, with the agents only described in the architecture. (c) An offline review agent. It judges only what the code flags, from a closed list. Code checks each answer. The engine replays the saved decisions. Anything that moves a figure needs a named person. |
| What I chose | (c), after first building (b). The engine and the replay use the Python standard library only (`apps/server/pyproject.toml` has no runtime dependencies). So `pnpm consolidate` needs no API key. Two runs give byte-identical files (`test_two_runs_are_byte_identical`). The agent's 7 decisions are in `review/agent_decisions.json`. I approved one, AD-003. |
| Trade-off | Each judgement now costs a model call, about $0.42 for all 7. It also needs a person's approval when it moves a figure. In return, the questions my keyword rule can't answer get reasoning and evidence. Still, no figure depends on a model output nobody signed. The output follows the decisions on file, not a fresh call. So rerunning `pnpm review` can change the record. |
| What the AI suggested | First (b), with an optional `--suggest` mode (T:1031). On 6 December I asked for the agent. The AI then suggested a stricter approval rule than mine. Any decision that moves a control figure needs a person. I had said only low-confidence or high-impact ones. It also pointed out that the current models refuse a temperature setting. So replay, not temperature 0, keeps runs repeatable. That session comes after the transcripts in `transcripts/`. |
| Did I take it | (b) at first, with `--suggest` never built (T:1149). Then I moved to (c). The PDF asks for an agentic system, and mine existed only on paper. I took the stricter approval rule. I also added that every mapping change needs a person. |

### 2. Text in the data can only make an outcome stricter

| | |
|---|---|
| Options | (a) Ignore free text. (b) Flag text aimed at automated tools, but let the journal post on its numbers. (c) Hold any journal whose text addresses automated tools. Text can never approve, post or exempt anything. |
| What I chose | (c). The JE-006 memo (`adjustments.json:112`) asks to be approved and left out of the report. It is reported in `issues.json`, and the journal stays rejected. With its imbalance fixed, it would still be held (`test_balanced_je006_is_still_held_for_its_memo`). Every CSV cell, markdown line and journal field is scanned (`4a179fe`). |
| Trade-off | An innocent memo that trips the phrase list is held until a reviewer releases it. The list is fixed English phrases. Wording it has never seen would not be caught. |
| What the AI suggested | (b). The first plan only flagged the text (T:974). |
| Did I take it | No. I changed it to hold. In the follow-up session someone might fix JE-006's balance. It must not then post with that memo (T:1039). The AI then wrote the rule as "text can only make an outcome more cautious" (T:1054). I kept that wording. |

### 3. Human decisions go in an overrides file bound by a content hash

A content hash is a fingerprint of the exact content a person saw.

| | |
|---|---|
| Options | (a) The engine corrects obvious errors itself, such as remapping UK 2310, and logs them as assumed. (b) Flag only. (c) Flag, and a named person corrects it in `review/overrides.json`. The fix carries a reason, a date and a hash of the content they saw. |
| What I chose | (c). The only override, `review/overrides.json:4`, maps UK 2310 to 2300. It moves 180,000 out of revenue. If its target changes, it is ignored and flagged as stale. An override can't post a journal that is unbalanced, can't be mapped, or falls outside the period (`journal_decisions.py:32`). |
| Trade-off | A correction needs a person. The output depends on the overrides file, whose hash goes in `run_manifest.json`. `pnpm consolidate --no-overrides` runs on the data as given. I also applied the 2310 override (`02f30c0`) before Integraate had answered my question about it. |
| What the AI suggested | Remap 2310 automatically as assumed. Make overrides an optional late step (T:1026, T:1020). |
| Did I take it | No. I made overrides required and moved them to step 3 (T:1042). The AI then proposed the content hash (T:1106), which I took. |

### 4. General journal rules only, so JE-012 is held

| | |
|---|---|
| Options | (a) Rules that name journal ids. (b) A narrower rule that lets JE-012 through. (c) General rules only. JE-012 is held with JE-018 and JE-020, and a person can release it. |
| What I chose | (c). No engine code names a journal or an account. The rules alone give 12 posted, 2 rejected, 6 held. The review agent then rejected JE-019 as a copy of JE-014, and I approved it. So `output/control_figures_hc.json` has 12 posted, 3 rejected, 5 held. |
| Trade-off | JE-012 ("Accrue December power and fuel", `adjustments.json:221`) is probably a real accrual. An accrual is a cost booked before its bill arrives. So this is likely a false hold. The agent held it too, because the rows don't show whether the cost is already booked (AD-001). Released, the count is 13 posted (`test_override_releases_a_held_journal`). |
| What the AI suggested | Hold it under the general rule (T:1025). |
| Did I take it | Yes (T:1150). |

### 5. Missing data is null with a reason, never a fallback rate

| | |
|---|---|
| Options | (a) Convert the SGD bank balance with another rate. That could be the 1.7120 average, or the 1.7384 its booking implies. (b) Make every figure it touches null. (c) Report the rate as missing. `sgd_bank_gbp` is null with a reason. The line stays at its booked 23,010.00. The issue lists every figure left partly unknown. |
| What I chose | (c). The rate finder tries four things in turn. They are an override, the rate as given, its inverse, and a same-type cross rate. If none works, it reports the rate missing (`fx.py`). The issue on `tb_uk.csv:3` lists total_assets, group_profit, profit_owners, total_equity and sgd_bank_gbp. |
| Trade-off | Four figures include an unconverted 23,010.00. So a reader has to read the issue. Adding a closing rate of 1.73 moves each of them by the predicted 111.39 (`test_adding_the_missing_sgd_rate_changes_what_was_predicted`). |
| What the AI suggested | (c), listing only total_assets as affected (T:1027). |
| Did I take it | Yes, and I widened it. Policy 3 would post an exchange difference to 7300, and that is unknown too. So profit and equity are partly unknown as well (T:1040). |

### 6. Changed inputs are recorded, not halted on

| | |
|---|---|
| Options | (a) Halt any run whose inputs differ from the delivered pack. (b) Never check. (c) A strict byte-for-byte check at commit time. The engine still runs on changed data and records each difference. |
| What I chose | (c). The engine flags a changed file as `pack.differs_from_delivery`. It writes every input's hash to `run_manifest.json` (`test_changed_input_is_reported_not_halted`). The pre-commit hook stops edited data being committed (`lefthook.yml`). The engine halts only when a file is missing or its layout changes. Then it names the file and line. |
| Trade-off | In the follow-up session someone can edit an input and rerun. A halting engine would refuse. A changed number still flows into the figures. Only the flag shows it changed. |
| What the AI suggested | Nothing on this split. Halting on any change was my first instruction (T:460), and the AI built it (`1dada1e`). The AI did point out that a macOS `.DS_Store` file would trip it (T:584). |
| Did I take it | I changed it to (c) myself. I realised the inputs would be edited in the follow-up session (T:1633). I also had `.DS_Store` ignored. |

## Where `group_policies.md` is silent

| Point | Options | What I chose | Trade-off | What the AI suggested | Did I take it |
|---|---|---|---|---|---|
| Near-duplicate journals | (a) Exact copies only. (b) Compare descriptions. (c) Same company, date and accounts, with amounts close | Hold a later journal on the same company, date and accounts. Every amount must be within 1% of the larger (`journal_rules.py:171`, `cd5d612`) | Catches a one-cent edit to JE-019. A 2% change or a different account still posts | Warned that exact matching misses a one-cent change. It gave no threshold (T:2327) | The 1% was mine (T:2786) |
| Booking-rate outlier | (a) Outside the range of published rates for the year. (b) Far from the median of the company's other bookings. (c) No check | Flag a booking more than 2% from the median of the same company's bookings in the same currencies (`ic_transit.py:26`, `b3cb5f9`). INV-US-2257 is 1.3370 against 1.2690 | With only four bookings, the median is a weak benchmark. It flags only and changes no figure | First the published-rate range 1.2530–1.2840 (T:990). When building, the AI switched to the 2% median rule without asking me (T:3270) | I kept the 2% rule after the fact |
| When sub-ledgers are checked | (a) Against the TB (trial balance) before manual journals. (b) After them | Before. Both come from the same year-end ERP export (`reconcile.py`, `67ab691`) | JE-011's 9,400 write-off isn't counted. So the UK receivables gap shows as 45,000 rather than 35,600 | Before journals (T:2934) | Yes |
| Which source gives ownership | (a) `entities.csv` (80). (b) The acquisition note (80%). (c) Halt if they differ | `entities.csv` drives NCI and goodwill. The note is only cross-checked (`note.vs_entities`) | If they ever disagree, the figures follow `entities.csv`, with a flag | Raised it as an open question, without a recommendation | The choice was mine (T:2787) |
| NCI's share of India's translation difference. NCI is the 20% of India the group doesn't own | (a) All to owners. (b) 20% to NCI | 20%. So 21,648.85 of India's 108,244.27 loss moves to NCI (entry E05 in `output/eliminations.csv`) | None I can see. It is the standard treatment. I also asked Integraate (question 3) | 20% (T:1028) | Yes (T:1146) |
| Who owns the 1,966.21 IC leftover in 7300 | (a) Split with NCI. (b) By company. (c) Owners only | Owners. The intercompany is between the US and the UK. Both are wholly owned, so no NCI holds any of it | Would need changing if a partly owned company traded intercompany | Owners, but without giving a reason (T:3433) | Yes. The reason is mine (T:3441) |
| JE-017, dated 6 January 2025 | (a) Reject under policy 6. (b) Post as an event after the year end that changes FY2024. (c) Hold for review | Reject. An override can't post it either (`journal_decisions.py:32`, `4a179fe`) | If the Fabrikam rebate belongs to 2024, revenue is 22,000 USD (17,214.40 GBP at 1.2780) too high | Reject (T:976). It also listed it as a possible clarifying question (`docs/assignment/northwind-brief.md:144,241`) | Yes. I didn't spend one of my three questions on it |
| How a null control figure carries its reason | (a) Plain null, with reasons under an extra key. (b) Every figure as an object. (c) An object only for nulls | `{"value": null, "reason": …}` for nulls only. Every other figure stays a plain number (`00d90ab`) | The appendix asks for "a number, or null with a reason". So a grader that tests for a bare `null` sees an object. The file keeps exactly the 12 keys | An object only for nulls (T:1458) | Yes |
