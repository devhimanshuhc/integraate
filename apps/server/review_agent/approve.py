"""`pnpm approve AD-003 --reason "..."`: a person approves one agent decision.

It first replays the decision as approved and shows which control figures would move,
from what to what. It refuses a decision that needs no approval (it changes nothing,
or a human override already decides the target), one whose target changed, one already
approved, and one the code would refuse anyway. Only then, with a reason, it writes
the reviewer, the reason and today's date onto that decision. --show works on any
decision, read only: it prints the decision, the figures it moves and its status.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any

from consolidation.agent_replay import moves_figures
from consolidation.load.agent_decisions import (
    DEFAULT_AGENT_DECISIONS,
    AgentDecision,
    load_agent_decisions,
)
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from consolidation.pipeline import RunResult, run
from consolidation.write_controls import control_figures
from consolidation.write_format import json_text
from review_agent.record import write_json

EXIT_REFUSED = 2


class RefusedError(Exception):
    pass


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="approve")
    parser.add_argument("decision_id", help="e.g. AD-003")
    parser.add_argument("--reason", help="why you approve it; required unless --show")
    parser.add_argument("--reviewer", help="defaults to git config user.name")
    parser.add_argument("--show", action="store_true", help="preview, write nothing")
    parser.add_argument("--decisions", type=Path, default=DEFAULT_AGENT_DECISIONS)
    parser.add_argument("--overrides", type=Path, default=DEFAULT_OVERRIDES)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    return parser.parse_args(argv)


def git_user_name() -> str:
    found = subprocess.run(
        ["git", "config", "user.name"], capture_output=True, text=True, check=False
    )
    return found.stdout.strip()


def find(decisions: tuple[AgentDecision, ...], decision_id: str) -> AgentDecision:
    found = [d for d in decisions if d.decision_id == decision_id]
    if not found:
        raise RefusedError(f"no decision {decision_id} in the decisions file")
    return found[0]


def issues_for(result: RunResult, decision_id: str, rule: str) -> list[str]:
    return [
        i.detail for i in result.issues if i.rule == rule and decision_id in i.detail
    ]


def approval_blocker(decision: AgentDecision, before: RunResult) -> str | None:
    """Why this decision can't be approved now, or None if it can."""
    if decision.approval is not None:
        approval = decision.approval
        return f"already approved by {approval.reviewer} on {approval.date}"
    if issues_for(before, decision.decision_id, "agent.stale"):
        return "its target has changed since the agent decided; rerun"
    if not moves_figures(decision):
        return "it changes no figure, so it applies without approval"
    if any(
        "human override on the same target wins" in detail
        for detail in issues_for(before, decision.decision_id, "agent.decision")
    ):
        return "your override already decides this target"
    return None


def check_needs_approval(decision: AgentDecision, before: RunResult) -> None:
    blocker = approval_blocker(decision, before)
    if blocker is not None:
        raise RefusedError(blocker)


def with_approval(raw: dict[str, Any], decision_id: str, approval: Any) -> Any:
    entries = [
        {**entry, "approval": approval}
        if entry["decision_id"] == decision_id
        else entry
        for entry in raw["decisions"]
    ]
    return {**raw, "decisions": entries}


def replay_with(
    args: argparse.Namespace, raw: dict[str, Any], approval: Any
) -> RunResult:
    """The run with this decision's approval set to `approval`, on a temp copy."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "agent_decisions.json"
        write_json(path, with_approval(raw, args.decision_id, approval))
        return run(args.data, args.overrides, path)


def preview_approval() -> dict[str, str]:
    return {
        "reviewer": "preview",
        "reason": "shown before approval",
        "date": date.today().isoformat(),
    }


def code_refusal(decision_id: str, after: RunResult) -> str | None:
    refused = issues_for(after, decision_id, "agent.refused")
    if refused:
        return f"the code would refuse it anyway: {refused[0]}"
    if not after.checks_passed:
        return "with it approved the run fails its invariant checks"
    return None


def check_code_accepts(decision_id: str, after: RunResult) -> None:
    refusal = code_refusal(decision_id, after)
    if refusal is not None:
        raise RefusedError(refusal)


def one_line(value: Any) -> str:
    return " ".join(json_text(value).split())


def figure_changes(before: RunResult, after: RunResult) -> list[str]:
    old, new = control_figures(before), control_figures(after)
    return [
        f"  {key}: {one_line(old[key])} -> {one_line(new[key])}"
        for key in old
        if old[key] != new[key]
    ]


def describe(decision: AgentDecision, changes: list[str]) -> str:
    return "\n".join(
        [
            f"{decision.decision_id} {decision.target.describe()} ({decision.rule})",
            f"  agent decided: {decision.decision} "
            f"({decision.confidence} confidence, {decision.model})",
            f"  its reasoning: {decision.reasoning}",
            f"  evidence: {', '.join(str(e) for e in decision.evidence)}",
            "  control figures that would move:",
            *(changes or ["  none"]),
        ]
    )


def show(
    args: argparse.Namespace,
    raw: dict[str, Any],
    decision: AgentDecision,
    before: RunResult,
) -> str:
    """Read only, for any decision: what it moves and whether it can be approved."""
    without = replay_with(args, raw, None)
    approved = replay_with(args, raw, preview_approval())
    status = (
        approval_blocker(decision, before)
        or code_refusal(decision.decision_id, approved)
        or "waiting for approval"
    )
    shown = describe(decision, figure_changes(without, approved))
    return f"{shown}\n  status: {status}\n(read only, nothing written)"


def approve(args: argparse.Namespace) -> str:
    raw = json.loads(args.decisions.read_text(encoding="utf-8"))
    decision = find(load_agent_decisions(args.decisions).decisions, args.decision_id)
    before = run(args.data, args.overrides, args.decisions)
    if args.show:
        return show(args, raw, decision, before)
    check_needs_approval(decision, before)
    after = replay_with(args, raw, preview_approval())
    check_code_accepts(decision.decision_id, after)
    shown = describe(decision, figure_changes(before, after))
    reviewer = args.reviewer or git_user_name()
    if not reviewer or not (args.reason or "").strip():
        raise RefusedError("approving needs --reason, and a --reviewer or git user")
    approval = {
        "reviewer": reviewer,
        "reason": args.reason.strip(),
        "date": date.today().isoformat(),
    }
    write_json(args.decisions, with_approval(raw, decision.decision_id, approval))
    return shown + f"\napproved by {reviewer}; run pnpm consolidate to apply it"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        print(approve(args))
    except RefusedError as error:
        print(f"{args.decision_id} not approved: {error}", file=sys.stderr)
        return EXIT_REFUSED
    return 0


if __name__ == "__main__":
    sys.exit(main())
