# Review agent plan

Agreed 2026-12-06. Working notes, not a handed-in doc. It extends `build-plan.md`, which records the earlier engine-only design.

## The line

Code detects, the agent judges, code calculates. The agent never produces a number.

- **Pure code, the agent can't clear it:** `journal.unbalanced`, `journal.outside_period`, `journal.unknown_entity`, `journal.account_unknown`, `journal.flips_balance_sign`, `text.addressed_to_automation`, missing rate = null, tolerances, all FX, translation, eliminations, goodwill, NCI, the invariant checks.
- **Detector only; the agent judges:** `journal.period_already_booked` (JE-012, JE-018, JE-020), `journal.duplicate` and `journal.possible_duplicate` (exact and 1% checks, JE-019), `mapping.name_matches_other_group_account` (UK 2310), a mapping proposal for an unmapped account (IN-GST-ITC, where "no account fits" is a valid answer), `ic.booking_rate_outlier` (reasoning only, no figure moves).
- No new candidate generator. No extra explanation work.
- No existing rule or test is removed or weakened.

## How it runs

- `pnpm review` (needs `ANTHROPIC_API_KEY`, never committed): one review agent, `claude-opus-5-5` by default, configurable. No `temperature` (the current models reject it), so reproducibility comes from replay.
- Read-only tools wrap existing code (journal, monthly P&L rows, TB rows, group accounts, issue). Every result carries `file:line`; every free-text field is wrapped in `<untrusted_data>` tags. No tool writes anything.
- Per item, a fixed JSON: target, decision (from a closed list per kind), reasoning, evidence (`file:line`), confidence. Structured outputs, `tool_choice: auto`.
- Code verifies: schema, evidence lines exist, target hash matches, no rule in the agent-cannot-clear set is overruled. Then it reruns the pipeline in memory with the decision and records which control figures move. A failure goes back to the agent, at most 2 retries; after that the item stays held.
- Saved to `review/agent_decisions.json` with model, prompt hash, raw response, tool calls, verifier result and figure diff, bound to the target hash like `review/overrides.json`.
- **Approval:** any decision that moves a control figure, and every mapping change, needs a person's approval (`pnpm approve <id> --reason`, which records name and reason). Only "confirm hold" and reasoning-only decisions apply without it.
- `pnpm consolidate` replays the file deterministically and needs no key. Same output on every run. `--no-agent`, a missing file, or no approved decisions give today's output. Precedence: human override > applied agent decision > rule default.
- Each item adds an `agent.decision` issue (`assumed` if applied, `flagged` if waiting) beside the detector's issue.
- Engine stays standard library only; the `anthropic` SDK is in a separate uv dependency group used only by `pnpm review`.

## Build order

0. The user writes `review/eval_expected.json` before the agent first runs.
1. Name the judgeable and agent-cannot-clear rule sets in code, no behaviour change; output byte-identical.
2. Decision-file loader and replay through the override path.
3. Read-only tools.
4. Agent runner with recorded-response tests.
5. Verifier, impact rerun, retry loop.
6. Approve command.
7. Injection tests: a balanced journal with an instructing memo can't get a post decision, and code refuses it anyway.
8. One live run, commit `review/agent_decisions.json`, eval agreement in `VALIDATION.md`.
9. Docs: `architecture.md`, `DECISIONS.md` decision 1, `README.md`, `VALIDATION.md`.

## Afterwards: discovery pass

Only after the judgement agent works. The agent looks for problems the code rules don't cover, with the same tools and untrusted tags. Code checks every evidence line exists and drops findings that duplicate an existing issue. New findings are `flagged` only and never change figures. Test: with the code detectors off, count how many known traps the agent rediscovers, and report it in `VALIDATION.md`.
