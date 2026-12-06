"""Code checks every answer before it is recorded.

The decision must be on the item's list, every evidence line must exist in the data
pack, and replaying the decision on a copy must break no hard rule: an approval is
assumed for the replay only, so a post the code would refuse shows up here. The replay
also records which control figures the decision would move.
"""

import json
import re
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from consolidation.agent_replay import choice_moves_figures
from consolidation.model import InputFormatError
from consolidation.pack import DATA_FILES
from consolidation.pipeline import RunResult, run
from consolidation.write_controls import control_figures
from review_agent.items import ReviewItem
from review_agent.runner import Answer
from review_agent.tools import ReviewContext

EVIDENCE = re.compile(r"(?P<file>[^:\s]+):(?P<line>[1-9][0-9]*)")
REFUSALS = ("agent.refused", "agent.stale")
STATUS_AFTER = {"post": "posted", "reject": "rejected", "hold": "held"}


@dataclass(frozen=True)
class Verdict:
    problems: tuple[str, ...]
    figures_moved: tuple[str, ...]


def evidence_problems(ctx: ReviewContext, answer: Answer) -> list[str]:
    if not answer.evidence:
        return ["cite at least one source row as file:line"]
    problems = []
    for cited in answer.evidence:
        match = EVIDENCE.fullmatch(cited)
        if match is None or match["file"] not in DATA_FILES:
            problems.append(f"{cited!r} is not file:line in the data pack")
            continue
        lines = len(ctx.pack.text(match["file"]).splitlines())
        if int(match["line"]) > lines:
            problems.append(f"{cited} does not exist ({match['file']} has {lines})")
    return problems


def decision_entry(
    item: ReviewItem, answer: Answer, approval: dict[str, str] | None
) -> dict[str, Any]:
    return {
        "decision_id": "AD-CHECK",
        "target": item.target.to_json(),
        "rule": item.rule,
        "decision": answer.decision,
        "reasoning": answer.reasoning,
        "evidence": list(answer.evidence),
        "confidence": answer.confidence,
        "date": date.today().isoformat(),
        "approval": approval,
        "agent": {"model": "impact-check"},
    }


def replay_with(ctx: ReviewContext, item: ReviewItem, answer: Answer) -> RunResult:
    approval = {
        "reviewer": "impact check",
        "reason": "assumed only to see what the decision would do",
        "date": date.today().isoformat(),
    }
    entry = decision_entry(item, answer, approval)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "agent_decisions.json"
        path.write_text(json.dumps({"decisions": [entry]}, indent=2))
        return run(ctx.data_dir, ctx.overrides_path, path)


def journal_status(result: RunResult, journal_id: str) -> str:
    return next(
        d.status for d in result.journals.decisions if d.journal_id == journal_id
    )


def replay_problems(item: ReviewItem, answer: Answer, result: RunResult) -> list[str]:
    problems = [
        f"code refuses it: {issue.detail}"
        for issue in result.issues
        if issue.rule in REFUSALS
    ]
    if not result.checks_passed:
        problems.append("with this decision the run fails its invariant checks")
    if item.target.kind == "journal":
        status = journal_status(result, item.target.key[0])
        if status != STATUS_AFTER[answer.decision]:
            problems.append(f"code leaves {item.target.key[0]} {status} anyway")
    return problems


def verify(ctx: ReviewContext, item: ReviewItem, answer: Answer) -> Verdict:
    if answer.decision not in item.allowed:
        return Verdict((f"{answer.decision!r} is not an allowed decision",), ())
    problems = evidence_problems(ctx, answer)
    if problems:
        return Verdict(tuple(problems), ())
    try:
        result = replay_with(ctx, item, answer)
    except InputFormatError as error:
        return Verdict((f"the decision cannot be replayed: {error}",), ())
    problems += replay_problems(item, answer, result)
    before, after = control_figures(ctx.baseline), control_figures(result)
    moved = tuple(sorted(k for k in before if before[k] != after.get(k)))
    if moved and not choice_moves_figures(item.target.kind, answer.decision):
        problems.append(f"a decision that should change nothing moved {moved}")
    return Verdict(tuple(problems), moved)
