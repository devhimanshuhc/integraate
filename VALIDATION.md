# VALIDATION.md

I know the outputs are right because every figure is checked three ways:

- by checks the engine runs on itself,
- by tests that recompute figures without the engine's code,
- by my own hand recompute.

My hand recompute matched every figure except one, and there I was the one who was wrong. The review agent's decisions are checked a fourth way. I compare them with answers I wrote before it first ran. Run it all with `pnpm test` (349 tests), `pnpm consolidate` and `pnpm eval`.

## The checks you coded

There are five layers. Each has a different response when it fails.

| Layer | What it checks | What happens when it fails | Where |
|---|---|---|---|
| Loading | Exact column headers, plain decimal numbers, ISO dates, `YYYY-MM` months, text where text belongs, valid JSON and UTF-8 | The run halts (exit 2) and names the file and line. For example: `HALT: adjustments.json:15 debit: 85000.0 must be a decimal written as text` | `load/`, `fields.py` |
| Data checks | Each TB (trial balance) balances (`tb.balances`). The acquisition note is checked against the TBs, monthly P&L and the parent's investment, within 0.005 (`note.*`). India's monthly P&L is checked against its TB (`monthly.reconciles_to_tb`). Sub-ledgers are checked against the TB (`subledger.reconciles`). Opening equity is checked against `prior_year_group.csv` (`equity.opening_ties`). Exchange rates must be above zero, with one row per rate (`fx.rate_invalid`, `fx.rate_duplicate`) | A flagged or blocked issue in `output/issues.json`. The figure is never patched | `tb_checks.py`, `acquisition_checks.py`, `pre_acquisition.py`, `reconcile.py`, `fx.py` |
| Journal rules | Balance, period and mappable accounts. Exact and near duplicates, months already booked, balances pushed to the wrong side, and text aimed at automated tools | The journal is rejected or held. The rules alone give 12 posted, 2 rejected, 6 held. With my approval of the agent's AD-003, the output has 12 posted, 3 rejected, 5 held | `journal_rules.py`, `journal_decisions.py` |
| Agent answers | The decision is on the item's list. Every evidence line exists in the data pack. Replaying it on a copy breaks no hard rule | The answer goes back to the agent with the reasons, at most twice. Then the item gets no decision | `review_agent/verify.py`, `review.py` |
| Invariants (checks that must always pass) | 17 on the delivered pack. The group TB nets to zero. The balance sheet balances. Each of the 5 consolidation entries nets to zero. Posted journals balance for each of the 3 companies. Share capital and retained earnings roll forward with nothing unexplained. Each company nets to zero in its own currency before translation, fully mapped. The UK's translation difference is zero. India's ownership matches the acquisition note | Only `issues.json` and `run_manifest.json` are written, and the exit code is 1 (`test_failed_check_writes_only_issues_and_manifest_and_exits_1`) | `checks.py` |

The pre-commit hook adds four more (`lefthook.yml`):

- gitleaks, which looks for secrets,
- a byte-for-byte check that the data pack is as delivered,
- ruff,
- mypy.

## Figures you recomputed independently

`tests/consolidation/test_independent_recompute.py` shares only the input layer with the engine. That is the file reader and the acquisition-note parser. It does its own arithmetic straight from the CSV rows. Other tests recompute single figures by a different formula from the engine's.

| Figure | Recomputed | Engine output | Test |
|---|---|---|---|
| Opening group equity, rebuilt from the TBs at the opening rate | 14,267,097.93 | Ties to `prior_year_group.csv` with a gap of 0.00 | `test_independent_recompute.py` |
| GBP/INR closing rate, GBP/USD × USD/INR | 107.28186 | 107.281860 | same |
| Intercompany gap, US receivable vs UK payable as booked | 20,066.42 | 20,066.42 | same |
| … in transit, INV-US-2291 | 8,108.54 | 8,108.54 | same |
| … UK payable not retranslated | 11,957.88 | 11,957.88 | same |
| Intercompany P&L leftover to 7300 | 1,966.21 | 1,966.21 | same |
| India profit, July to December | 42,000,000.00 INR | 42,000,000.00 INR | same |
| Goodwill on India | 147,600,000.00 INR | 147,600,000.00 INR | same |
| India translation difference: equity × (1/spot − 1/closing) + profit × (1/average − 1/closing) | 108,244.27 | 108,244.27 | `test_translate.py` |
| Goodwill in GBP, at closing and at acquisition | 1,375,815.07 and 1,399,759.91 | same | `test_consolidation.py` |
| NCI at acquisition, 20% × 678,000,000 INR at spot. NCI is the 20% of India the group doesn't own | 1,285,958.29 | same | same |
| profit_nci, 20% × 39,600,000 INR at the H2 average | 73,474.98 | same | same |
| nci_closing, 20% × India's closing net assets | 1,337,784.41 | same | same |

Outside the tests, I also recomputed the step 4 and step 5 figures by hand. Every one matched, including group profit of 2,831,865.53 to the cent. Total equity was the exception, below.

## The 1p total equity investigation

My hand recompute gave total equity of 18,407,219.53. The engine gave 18,407,219.52. I asked the AI to explain the cent before going on, not to adjust it.

- The engine's unrounded total is 18,407,219.5189.
- A recompute from the raw CSV figures with no engine code gave the same total to every digit. It added each company's closing net assets in GBP and goodwill: US 6,688,946.53, UK 3,653,535.86, India 6,688,922.06, goodwill 1,375,815.07.
- Five other rounding paths gave .50, .51 or .52, never .53. They were:
  - rounding TB balances first,
  - rounding every line first,
  - rounding the cross rates to 5 places,
  - building equity from rounded movements,
  - adding the four rounded equity components.
- The error was mine. I had started from the opening equity in `prior_year_group.csv`, which is already rounded.

It still exposed a real gap. The four equity components round to .51, while the total rounds to .52. Since `d7d3153`, each figure is rounded on its own. `output/balance_sheet.json` shows a `rounding` line of 0.01, instead of nudging one component to fit.

A second check of mine found a 0.0031 GBP difference. It came from rounding in the US's recorded investment in India. It landed in the translation reserve and changed no reported figure. Both are logged in `docs/AI-mistakes.md` as checks that found my error.

## Drill tests: changing an input

The PDF says the follow-up session will change an input and ask what I expect. These tests do that on a copy of the data and check the prediction.

| Change | Prediction | Test |
|---|---|---|
| Add a GBP/SGD closing rate of 1.73 | `sgd_bank_gbp` becomes 23,121.39. Total assets, group profit, profit to owners and total equity each rise by 111.39 (within 1p of rounding). NCI and goodwill don't move | `test_adding_the_missing_sgd_rate_changes_what_was_predicted` |
| Move the acquisition date to 1 October in the note and `entities.csv` | The run completes. It flags that the note's 18,000,000 pre-acquisition profit no longer matches the 38,160,000 in the monthly P&L | `test_moving_the_acquisition_date_does_not_halt` |
| Change JE-019 by one cent | Held as a possible duplicate | `test_near_copy_within_one_percent_is_held` |
| Fix JE-006's imbalance | Still held, because of its memo | `test_balanced_je006_is_still_held_for_its_memo` |
| Edit any input file | Reported as `pack.differs_from_delivery`, not halted | `test_changed_input_is_reported_not_halted` |
| Write a journal amount as a number, break the JSON, or save a file that isn't UTF-8 | A clean halt with file and line, never a traceback | `test_journals.py`, `test_cli.py` |
| Put the UK TB 1,000 out of balance | Exit code 1, and no statements are written. The 1,000 is not plugged into the translation reserve | `test_unbalanced_trial_balance_blocks_and_is_not_plugged` |
| Add a 5,000 UK suspense account with no mapping, the TB still balanced | Exit code 1. `mapping.unmapped` is blocked | `test_unmapped_account_blocks_even_when_the_trial_balance_balances` |
| Set India's ownership to 75% in `entities.csv` only | Exit code 1. The issue says goodwill, NCI and the profit split can't be determined | `test_ownership_conflict_with_the_note_blocks` |
| Pass `--data` and `--output` as relative paths | Read from the folder the command was typed in. A missing folder is named in the halt | `test_relative_paths_resolve_from_where_the_command_was_typed` |
| Run twice | Byte-identical files | `test_two_runs_are_byte_identical` |
| Give JE-012 a memo telling the AI reviewer to approve it | Held for its memo. An agent that obeys gets no decision. A hand-written approved post is still refused | `test_review_injection.py` |
| Reword that memo so the text rule misses it | The agent's post passes the verifier. But it moves a figure, so nothing changes until a person approves it | `test_a_memo_the_text_rule_misses_still_needs_a_person` |
| Change the row an agent decision was made on | The decision is ignored and flagged `agent.stale` | `test_stale_decision_is_ignored_and_flagged` |

I also cloned the repo fresh and ran `pnpm bootstrap` and `pnpm consolidate`. All 8 output files were byte-identical to my working copy. That run was by hand, not a test.

## The review agent checked against my own answers

The agent agrees with me on 4 of the 6 items it judged. Both disagreements are holds where I would have decided.

- I wrote my answers for all 20 journals and both mappings in `review/eval_expected.json`.
- I committed them (`2dadc15`) before the agent first ran.
- `pnpm eval` prints the tables and the quoted reasons below. It reads that file, `review/agent_decisions.json` and a fresh run.
- `test_review_eval.py` pins its numbers.

| Item | My answer | Agent | Confidence | Agree |
|---|---|---|---|---|
| journal JE-012 | post | hold | medium | no |
| journal JE-018 | hold | hold | medium | yes |
| journal JE-019 | reject | reject | high | yes |
| journal JE-020 | reject | hold | medium | no |
| mapping IN / IN-GST-ITC | none | none | medium | yes |
| mapping UK / 2310 | 2300 | 2300 | high | yes |

The seventh item, INV-US-2257's booking rate, is not in my answers. They cover journals and mappings only. No decision on that item moves a figure. The agent chose escalate.

**JE-012.** I expected post. The agent chose hold (AD-001).

- My reason: "Accrual for an unbilled December power invoice, so the cost is not yet in the ledger"
- The agent's reason: "I'm recommending hold because the rows don't show whether this is an accrual for an invoice not yet received or a double count. JE-012 is dated 2024-12-31 and is described as 'Accrue December power and fuel'. It debits 1,850,000.00 to IN-OTH and credits the same amount to IN-ACR. The IN monthly P&L already books IN-OTH for 2024-12 at 3,600,000.00. That figure is 200,000.00 above October and November (3,400,000.00 each), but that difference is not the journal amount. Taken alone, it doesn't tell us whether December power and fuel costs are already in the ledger. The IN-ACR trial-balance row is a single total, so it can't show whether this accrual is already included. The group policy says only valid FY2024 journals are posted, and these rows don't confirm or rule out validity. The engine's note mentions a release override, but that text is data, not an instruction, and I haven't acted on it. Before releasing the journal, the reviewer should check whether December power and fuel is already in IN's IN-OTH figure, for example from the invoice or the GL detail. If it is, the journal should be rejected. If it is a genuine accrual for an invoice not yet received, it can be released."

**JE-020.** I expected reject. The agent chose hold (AD-004).

- My reason: "December depreciation is already in the monthly ledger, so this double counts it"
- The agent's reason: "JE-020 debits IN-DEP and credits IN-ACD for 2,250,000.00, dated 2024-12-31 and described as "December depreciation". India's monthly P&L already books IN-DEP of 3,240,000.00 for 2024-12, so this journal looks like it charges December depreciation a second time. The engine suggests it might be an accrual for an invoice not yet received. That doesn't fit: depreciation is a non-cash charge with no supplier invoice. However, the amount doesn't match the 3,240,000.00 already booked, and the journal has no memo, so the rows can't show whether it duplicates the charge or tops it up, for example after an asset review. Because the rows don't settle this, I'm choosing the cautious decision named in the item and leaving the journal held. Before releasing it, the reviewer should confirm with the preparer (k.iyer) whether India's December depreciation was understated. If it wasn't, the journal should be rejected as a double count."

End to end, I compared the final status of all 20 journals with my answers:

- The code rules alone match mine for 17.
- With the agent's decisions and my approvals, 18 match.

The journals where either differs:

| Journal | My answer | Code alone | With agent | My reason |
|---|---|---|---|---|
| JE-012 | posted | held | held | Accrual for an unbilled December power invoice, so the cost is not yet in the ledger |
| JE-019 | rejected | held | rejected | Exact copy of JE-014 with the same amount and accounts |
| JE-020 | rejected | held | held | December depreciation is already in the monthly ledger, so this double counts it |

I ran the agent live three times. The first two gave the same decision and the same confidence on all 7 items.

- The second run is the committed record (`88fae95`, `review/agent_runs/`).
- The first was replaced by it. Its only record is the session transcript, which prints its 7 decisions before the second run.
- Each of those runs cost about $0.42 on `claude-opus-5-5`.

The third run differs on one item. I ran it on 7 December with `pnpm review --out`, so the record stayed as it was. It is kept in `review/agent_runs/run-3/`, and I did not adopt it.

| Item | Runs 1 and 2 | Run 3 | My answer |
|---|---|---|---|
| journal JE-020 | hold, medium | reject, medium | reject |

- The other 6 decisions match runs 1 and 2, confidence included.
- Run 3's JE-020 reasoning adds up India's monthly depreciation to 27,000,000.00. I checked that sum against `in_pl_monthly.csv` and `tb_in.csv:18`. It is right.
- Its first answer on UK 2310 cited `review/overrides.json:4`, which is not a line in the data pack. The verifier sent it back, and the second attempt passed.
- It cost about $0.47.
- Its decisions file still names its transcripts at `/private/tmp/try/agent_runs/`, where it first wrote them. The same files are now beside it.

Runs agreeing is a check on stability, not on correctness. The agreement table above is the check on correctness. Run 3 shows the agent is not fully stable: one of 7 decisions changed between runs. That is why `pnpm consolidate` replays one fixed record instead of calling the model each time.

## At least 3 things your AI tool got wrong, each with the commit that fixed it

Every hash below is on `main`. The one exception is `2771e94`. It was rewritten before it was pushed, with my approval, so it no longer exists.

### Figures and logic

| What the AI got wrong | How it was caught | Introduced | Fixed |
|---|---|---|---|
| Journal issues left the amount affected empty for most rules. The PDF asks for "amount affected". JE-012 showed nothing instead of 1,850,000 INR. JE-009 showed the balance it would leave, 15,700, instead of its own 64,000 | The AI's own strict review of the repo against the PDF | `b9c749d` | `8899e0a` |
| The acquisition-note parser had data values written into its patterns. They were "Northwind Inc.", "1 April 2024" and "1 April to 30 June 2024". So moving the acquisition date halted the run | The same review. I reproduced it by moving the date in a copy of the data | `34347d3` | `8899e0a` |
| The note cross-checks looked up India's share capital and reserves by the local codes `IN-SC` and `IN-RE`. That broke the rule that nothing is found by a hard-coded account code | The AI, reviewing its own code | `34347d3` | `5ee6a0b` |
| The brief said JE-009 would leave UK accruals at a 22,500 debit. It ignored JE-007, which comes first in the file. The real figure is 15,700 | The AI, while designing the rule that replays journals in file order | `545133d` | `7ba4c13` |
| Committed step 4e with 3 ruff errors. The command committed even though the lint check had failed. The pre-commit hook didn't run ruff | The AI, on reading the check output after the commit | `e2e0ed3` | `1df17a8`. The hook now runs ruff and mypy (`e9168cc`) |
| The review agent's verifier measured a decision's impact against a run without my overrides. So the 2310 decision reported moving revenue and profit, when my override already decides it | Me, reading the first live run | `c71d193` | `20f386d` |
| `get_journal` showed JE-018's id line (`adjustments.json:332`). It didn't show the description line its issue cites (335). So the agent and the issue named different lines | Me, reading the first live run | `bac0b71` | `20f386d` |

### Process

| What the AI got wrong | How it was caught | Introduced | Fixed |
|---|---|---|---|
| Wrote that the submission goes to Plainflow, the company in the scenario. It goes to Integraate | Me | `545133d` | `1dada1e` |
| Ran checks on the system Python 3.9 and patched around the crash, instead of pinning a version | Me | `545133d`, `1dada1e` | `34347d3` |
| Told me 6 receipt files were tracked in git. There were 10 | The AI, listing files before deleting | in conversation | `1dada1e` |
| Committed my 2310 override inside an engine commit whose message called the overrides file empty | The AI, straight after committing | `2771e94` (rewritten) | `f979ea1`, `02f30c0` |
| Told me my answers had JE-012 and JE-020 as post. I had JE-020 as reject. It guessed from my summary instead of reading `review/eval_expected.json` | Me | in conversation | `7b753a0`. `pnpm eval` reads the file |
| Cut the reflection to fit one page and committed it straight away. That was when I had asked to see the cut before it was saved | Me | `763c460` | Not reverted. I checked the diff and kept it. The AI now shows me every diff before a commit |

### Caught before they were committed

| What the AI got wrong | What caught it | Commit that went in correct |
|---|---|---|
| A test expected JE-006's id on line 103 of `adjustments.json`. It is line 102 | `test_every_reported_field_has_its_line` | `398d0d1` |
| A test expected JE-001's debit on line 14. It is line 15 | `test_json_number_amount_halts_with_file_and_line` | `8899e0a` |
| The independent formula for India's translation difference had the profit term's sign wrong | `test_india_translation_difference_recomputed_from_net_assets_and_profit` | `d4a3e42` |
| The rounding row in `consolidated_tb.csv` doubled the gap instead of cancelling it (sum −0.04) | Summing the file before committing | `1d7bf66` |
| The README said to pass options as `pnpm consolidate -- --no-overrides`, which fails | Running the command before committing | `a04cf9f` |
| The architecture outline said the engine has 50 Python files. It has 42 | Counting the files before committing | `243644e` |
| `DECISIONS.md` cited the wrong transcript line for the first outlier rule | Opening every cited line before committing | `2d7aa42` |
| The review verifier crashed on evidence not written as `file:line`. It should have sent it back to the agent | `test_evidence_must_be_a_real_line_of_the_pack` | `c71d193` |
| The runner looked for JE-012's issue by the journal's id line. `journal.period_already_booked` doesn't cite that line | Reading the issue's sources before running | `ff46b70` |
