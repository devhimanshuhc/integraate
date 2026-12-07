---
title: AI mistakes
description: Things the AI assistant got wrong while building this, how each was caught, and the commit that fixed it; source material for VALIDATION.md.
order: 3
---

# AI mistakes

Running log for `VALIDATION.md`, which must list at least three things the AI tool got wrong, each with the commit that fixed it. Newest last. Hashes are on `main`.

| # | What the AI got wrong | Caught by | Introduced | Fixed |
|---|---|---|---|---|
| 1 | Wrote that the submission is addressed to Plainflow | User | `545133d` | `1dada1e` |
| 2 | Ran checks on the system Python 3.9 instead of pinning a version | User | `545133d`, `1dada1e` | `34347d3` |
| 3 | Hard-coded India's local ledger codes in the acquisition-note cross-checks | AI, in its own review | `34347d3` | `5ee6a0b` |
| 4 | Reported 6 tracked receipt files when there were 10 | AI, before deleting | chat report | `1dada1e` |
| 5 | The brief said JE-009 leaves accruals at a 22,500 debit; it is 15,700 | AI, while designing a rule | `545133d` | `7ba4c13` |
| 6 | Committed the user's 2310 override inside an engine commit whose message called the file empty | AI, right after committing | `2771e94` (unpushed, rewritten) | `f979ea1`, `02f30c0` |
| 7 | The review agent's verifier measured a decision's impact against a run without the human overrides, so the 2310 decision reported moving revenue and profit | User, reading the first live run | `c71d193` | `20f386d` |
| 8 | `get_journal` showed JE-018's id line (`adjustments.json:332`) but not the description line its issue cites (335) | User, reading the first live run | `bac0b71` | `20f386d` |
| 9 | Told the user their eval expected JE-012 and JE-020 to post; the file says JE-020 reject. It guessed from a summary instead of reading `review/eval_expected.json` | User | chat report | `7b753a0` (`pnpm eval` reads the file) |
| 10 | Cut the reflection to fit one page and committed it straight away, when the user had asked to see the cut before it was saved | User | `763c460` | Kept after the user checked the diff; every commit now waits for the user to see its diff |

## 1. Submission addressed to Plainflow

- **What happened:** the user said "plainflow as company", meaning the company inside the scenario. The AI wrote into the brief that "the submission is addressed to Plainflow".
- **Why it matters:** the assignment came from Integraate Innovations, and the submission goes back to them. A wrong addressee in the submission email would be an avoidable error.
- **Caught by:** the user ("i didnt say that").
- **Fix:** the brief now says Plainflow is the company in the scenario and the submission goes to Integraate. `1dada1e`.

## 2. System Python 3.9 instead of a pinned version

- **What happened:** the AI ran the check scripts and the pre-commit data guard with bare `python3`, which is 3.9 on this Mac. When the code used 3.10+ type syntax and crashed, the AI patched around it with `from __future__ import annotations` (never committed) instead of pinning the interpreter.
- **Why it matters:** a run that depends on the machine's Python is not reproducible, and the interview starts from a fresh clone.
- **Caught by:** the user ("dont rely on system python 3.9").
- **Fix:** `requires-python = ">=3.12,<3.13"`, `.python-version` set to 3.12, and every script and the pre-commit check run through `uv run`. `34347d3`.

## 3. Hard-coded local ledger codes

- **What happened:** the acquisition-note cross-checks looked up India's share capital and reserves by the local codes `IN-SC` and `IN-RE`, against the project rule that nothing is caught or found by a hard-coded account number.
- **Why it matters:** a renamed or remapped ledger would make the check compare against the wrong row, or crash, instead of following the mapping file.
- **Caught by:** the AI, reviewing its own code while moving the parser into the engine package.
- **Fix:** the checks now find the rows through `map_in.csv` to group accounts 3100 and 3200. Group-chart codes are named constants. `5ee6a0b`.

## 4. Six receipt files reported instead of ten

- **What happened:** after finding a plugin hook that wrote receipt files wherever the session was working, the AI told the user that 6 receipt files were tracked in git. There were 10: it had missed the copies under `apps/web/src/` and `docs/`.
- **Why it matters:** cleaning up based on that report would have left stray tracked files behind.
- **Caught by:** the AI, when it listed tracked files with `git ls-files` before deleting anything.
- **Fix:** all 10 were untracked, the 8 stray copies deleted, and `receipts/` and `review-receipts/` gitignored. The miscount itself was told to the user. `1dada1e`.

## 5. JE-009's resulting balance

- **What happened:** the brief said posting JE-009 (reversing a 64,000 accrual) would leave UK accruals, 41,500 in the TB, at a 22,500 debit. That ignores JE-007, which credits 6,800 to the same account earlier in the file. Replayed in file order, the balance would be 41,500 + 6,800 − 64,000 = a 15,700 debit.
- **Why it matters:** the outcome is the same (JE-009 is held either way), but a figure in the brief that doesn't follow the engine's own replay order is exactly the kind of number the interview asks you to defend.
- **Caught by:** the AI, while designing the `journal.flips_balance_sign` rule, which replays journals in file order.
- **Fix:** the brief and the build plan now give 15,700 and say why. `7ba4c13`.

## 6. A human decision committed under the wrong message

- **What happened:** while the AI was preparing the overrides-loader commit, the user wrote their 2310 override into `review/overrides.json`. The AI ran `git add` on the file without looking at it, so the override went into the engine commit `2771e94`, whose message described the file as empty.
- **Why it matters:** a human decision ended up hidden inside an engine commit with a message that misdescribed it. The repo history is reviewed, and overrides are meant to show who decided what, and when.
- **Caught by:** the AI, when `git status` showed the file modified straight after the commit (the pre-commit formatter had added a trailing newline), and the committed content turned out to contain the user's entry.
- **Fix:** with the user's approval, and because nothing had been pushed, the commit was split: `f979ea1` has the loader with an empty overrides file, as its message says, and `02f30c0` has the user's override alone, byte-identical to what they wrote. Lesson applied: look at a file before staging it, especially one a human edits.

## Checks that found the user's error, not the AI's

The user recomputes every figure by hand. Twice the engine and the recompute disagreed and the engine was right; kept here because each shows a check doing its job in both directions.

| # | What disagreed | What the check showed | Engine change |
|---|---|---|---|
| U1 | Total equity: the user's recompute gave 18,407,219.53, the engine 18,407,219.52 | The engine's unrounded total is 18,407,219.5189, and a recompute from the raw CSV figures that shares no engine code (entity closing net assets in GBP plus goodwill) gave the same to the last digit. Rounding the TB first, every line first, the cross rates, or building equity from rounded movements all gave .50, .51 or .52, never .53. The user's recompute had started from the opening equity in `prior_year_group.csv`, which is already rounded, and carried that forward | None. The check did expose a real presentation gap: the four equity components round to .51 while the total rounds to .52. Since `d7d3153` each figure is rounded on its own and the balance sheet shows a `rounding` line of 0.01 instead of nudging a component |
| U2 | The user found 0.0031 GBP unaccounted for: the US records its investment in India at 8,274,373.43 USD, but 690,000,000 INR / 83.39 is 8,274,373.42607 USD | Traced in the engine: the acquisition entry eliminates the investment at its booked amount at the closing rate, against India's equity at spot, goodwill at closing and NCI at spot, and the remainder goes to 3300. The 0.00393 USD (0.0031 GBP at 1.2530) sits inside that entry's 84,001.757 translation leftover, so it reaches owners' translation reserve and total equity only in the fourth decimal. Goodwill and NCI do not move: both come from the INR figures in the note. `note.vs_parent_tb` compares in USD and stays silent, as the gap is within its 0.005 tolerance | None: the booked investment is used as given, and the rounding of a figure the parent itself recorded is not ours to correct |

## Caught by tests before commit

Errors the AI made that a test caught before anything was committed, so no commit introduced them. Kept here because they show where checking paid off.

| What the AI got wrong | Caught by | Fixed in |
|---|---|---|
| Wrote a test expecting JE-006's `"id"` on line 103 of `adjustments.json`; the file has it on line 102. The loader was right; the expectation came from misreading an earlier listing. Checked against the raw file with `grep -n` before changing anything. | `test_journals.py::test_every_reported_field_has_its_line` | `398d0d1` (test corrected before commit) |
| The review verifier crashed on evidence not written as `file:line` instead of sending it back to the agent | `test_review_verify.py::test_evidence_must_be_a_real_line_of_the_pack` | `c71d193` |
| The runner looked for JE-012's issue by the journal's id line, which `journal.period_already_booked` doesn't cite | Reading the issue's sources before running | `ff46b70` |
