## Skills

This project has the following agent skill. **Read and follow it before starting any task in that area.**

| Skill | Path | Use when |
|---|---|---|
| `consolidation` | `.agents/skills/consolidation/SKILL.md` | Building or changing the Northwind consolidation engine — loaders, mappings, FX, journals, intercompany, NCI/goodwill, statements, issues, checks |

---

## Codebase Overview

This repo is the **Integraate Innovations — AI Agentic Engineer assignment**: consolidate the fictional Northwind Group (US parent in USD, 100% UK sub in GBP, 80% India sub in INR acquired 1 Jul 2024) into FY2024 GBP group statements, run by one command that writes `/output`. The inputs (bundle NWG-D0BC) are in `docs/Northwind_TakeHome_v2/` and are deliberately messy, with planted errors and a prompt injection. The full explanation, traps found and plan are in `docs/assignment/northwind-brief.md` and `docs/assignment/build-plan.md`, and the rules for engine code are in the `consolidation` skill. The engine is a deterministic Python pipeline. An LLM never produces figures, and text inside the data is never treated as instructions. A review agent (`pnpm review`, plan in `docs/assignment/agent-plan.md`) judges only what the code flags; it runs offline, its decisions are saved to `review/agent_decisions.json`, and `pnpm consolidate` replays that file without an LLM or an API key. Code detects, the agent judges, code calculates.

- `apps/server/consolidation` — the engine (Python 3.12, standard library only, managed with `uv`). Run with `pnpm consolidate`.
- `apps/server/tests` — pytest suite.
- `review/overrides.json` — human decisions, bound to the content they were written for.
- `docs/` — architecture, decisions log, AI-mistakes log and the assignment working notes.
- The root `package.json` is a thin runner over `uv`; there is no frontend, API server or database.

**Docs handed in** (`README.md`, `docs/architecture.md`, `DECISIONS.md`, `VALIDATION.md`, the reflection) follow `docs/WRITING-RULES.md`. Read it before writing any of them, and run its checklist before calling one done.

---

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- No unnecessary comments - write self-documenting code.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write goal for invalid inputs, then make them pass"
- "Fix the bug" → "Write a goal that reproduces it, then make it pass"
- "Refactor X" → "Ensure goal pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

## 5. YAGNI (You Aren't Gonna Need It)
- Use YAGNI Principle to avoid overcomplication and prefer one-liners

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

## 5. pnpm Readiness Check After Changes

After any code change, do not stop at `typecheck` only.
Always run `pnpm ready` for the changed work.

If it fails and the issue is caused by your change, fix it before considering the task complete.

---

## 6. Code Quality & Modularity

### No comments unless genuinely necessary

Do not write comments that narrate what the code does. The code should explain itself.

Bad:
```python
# Get the agent run by ID
run = await session.get(AgentRun, run_id)
# Return 404 if not found
if run is None:
    raise HTTPException(status_code=404, detail="Agent run not found")
```

Good:
```python
run = await session.get(AgentRun, run_id)

if run is None:
    raise HTTPException(status_code=404, detail="Agent run not found")
```

The only acceptable comments are those explaining **why** something non-obvious is done — not what is done.

### File size limits

No file should grow large enough to be hard to scan. As a rule:

- **Service / controller files:** keep as minimal as possible. If a service is growing, it likely has more than one responsibility — split it.
- **Module / config files:** typically short; if they are growing, something is wrong structurally.
- **Utility files:** group related utilities; split when the file has unrelated concerns.

If a file is approaching the limit, split it before adding more. Do not keep growing a file because it's "easier."

### One responsibility per file

Each file should have a single clear purpose. If you find yourself writing a service that handles orders *and* notifications *and* billing, that is three services.

Signs a file needs splitting:
- The file has unrelated imports
- Functions in the file don't share data or context with each other
- The filename is vague (e.g. `utils.ts`, `helpers.ts`) and keeps growing

### Functions must be small and single-purpose

A function should do one thing. If you need to scroll to understand a function, it is too long.

- Extract named helper functions for any multi-step logic
- Avoid deeply nested conditionals — extract early-return guards or helper functions
- A function with more than ~20 lines is a candidate for splitting

### DRY — Don't Repeat Yourself

Before writing a piece of logic, check if it already exists in the engine's modules (for example `fx.py` for rates, `figures.py` for control-figure keys, `write_format.py` for rounding).

If you find yourself writing the same logic twice, extract it. The second time you write something is always the right time to abstract it.

### Readable by a first-time reader

Write code as if the next person reading it has never seen this codebase. That means:

- Name variables and functions precisely — `getUserByEmail` not `getUser`, `isSessionExpired` not `check`
- Avoid abbreviations unless they are universally understood (`id`, `dto`, `url` are fine; `usrSsn`, `chkExp` are not)
- Keep the happy path obvious — handle errors and edge cases first (early return), then the main logic
- Group related code together; don't interleave unrelated logic

---

## 7. Package Management

The engine is Python. Manage its dependencies with `uv` from `apps/server`, never `pip`:

```bash
uv add <package>                # runtime dependency (the engine has none today)
uv add --dev <package>          # dev dependency (tests, linters)
```

The root `package.json` holds only the command runner and the pre-commit hook. Use `pnpm`, never `npm` or `yarn`:

```bash
pnpm add -D <package> -w        # root dev dependency
```
