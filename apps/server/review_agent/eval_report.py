"""`pnpm eval`: how often the review agent agrees with review/eval_expected.json.

Two scores, printed as Markdown: the agent's decision on each item it judged that the
eval covers, and every journal's final status end to end, by the code rules alone and
with the agent's decisions and their approvals. Each disagreement quotes the person's
reason next to the agent's. It reads files and writes nothing.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.load.agent_decisions import (
    DEFAULT_AGENT_DECISIONS,
    AgentDecision,
    load_agent_decisions,
)
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR, REPO_ROOT
from consolidation.pipeline import RunResult, run

DEFAULT_EVAL = REPO_ROOT / "review" / "eval_expected.json"
STATUS_OF = {"post": "posted", "hold": "held", "reject": "rejected"}


@dataclass(frozen=True)
class Judged:
    item: str
    expected: str
    reason: str
    decision: AgentDecision

    @property
    def agrees(self) -> bool:
        return self.decision.decision == self.expected


def judged_items(
    expected: dict[str, Any], decisions: tuple[AgentDecision, ...]
) -> list[Judged]:
    answers: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {
        ("journal", (j["id"],)): j for j in expected["journals"]
    }
    answers |= {
        ("mapping", (m["entity"], m["local_code"])): m for m in expected["mappings"]
    }
    found = []
    for decision in decisions:
        answer = answers.get((decision.target.kind, decision.target.key))
        if answer is not None:
            found.append(
                Judged(
                    decision.target.describe(),
                    answer["expected"],
                    answer["reason"],
                    decision,
                )
            )
    return found


def statuses(result: RunResult) -> dict[str, str]:
    return {d.journal_id: d.status for d in result.journals.decisions}


def judged_section(judged: list[Judged]) -> list[str]:
    agree = sum(j.agrees for j in judged)
    lines = [
        f"The agent agrees with me on {agree} of the {len(judged)} items it judged.",
        "",
        "| Item | My answer | Agent | Confidence | Agree |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {j.item} | {j.expected} | {j.decision.decision} | "
        f"{j.decision.confidence} | {'yes' if j.agrees else 'no'} |"
        for j in judged
    ]
    for j in judged:
        if j.agrees:
            continue
        lines += [
            "",
            f"**{j.item}**: I expected {j.expected}; the agent chose "
            f"{j.decision.decision} ({j.decision.decision_id}).",
            "",
            f'- My reason: "{j.reason}"',
            f'- The agent\'s reason: "{j.decision.reasoning}"',
        ]
    return lines


def end_to_end_section(
    expected: dict[str, Any], code_only: RunResult, with_agent: RunResult
) -> list[str]:
    reasons = {j["id"]: j["reason"] for j in expected["journals"]}
    want = {j["id"]: STATUS_OF[j["expected"]] for j in expected["journals"]}
    before, after = statuses(code_only), statuses(with_agent)
    differs = [i for i in want if before[i] != want[i] or after[i] != want[i]]
    lines = [
        f"End to end on all {len(want)} journals, the final status matches mine "
        f"for {sum(before[i] == want[i] for i in want)} with the code rules alone, "
        f"and {sum(after[i] == want[i] for i in want)} with the agent's decisions "
        "and my approvals. The journals where either differs:",
        "",
        "| Journal | My answer | Code alone | With agent | My reason |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {i} | {want[i]} | {before[i]} | {after[i]} | {reasons[i]} |"
        for i in differs
    ]
    return lines


def report(data: Path, overrides: Path, decisions_path: Path, eval_path: Path) -> str:
    expected = json.loads(eval_path.read_text(encoding="utf-8"))
    decisions = load_agent_decisions(decisions_path).decisions
    code_only = run(data, overrides, None)
    with_agent = run(data, overrides, decisions_path)
    lines = [
        *judged_section(judged_items(expected, decisions)),
        "",
        *end_to_end_section(expected, code_only, with_agent),
    ]
    return "\n".join(lines)


def main() -> int:
    print(
        report(
            DEFAULT_DATA_DIR, DEFAULT_OVERRIDES, DEFAULT_AGENT_DECISIONS, DEFAULT_EVAL
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
