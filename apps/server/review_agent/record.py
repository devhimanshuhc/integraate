"""Write review/agent_decisions.json and one transcript per item under agent_runs/.

The decisions file holds only verified answers, each with no approval: a person adds
one with the approve command. Every item gets a transcript, including the ones that
ended without a decision, so the record shows what the agent saw and said.
"""

import json
from datetime import date
from pathlib import Path
from typing import Any

from consolidation.agent_replay import choice_moves_figures
from consolidation.pack import display_path
from review_agent.prompt import prompt_sha256
from review_agent.review import Outcome

# Claude Opus 5.5 list prices in USD per million tokens, for the run summary only.
PRICE_PER_MILLION = {"input": 4.00, "output": 20.00}


def decision_id(index: int) -> str:
    return f"AD-{index:03d}"


def needs_approval(outcome: Outcome) -> bool:
    assert outcome.answer is not None
    kind = outcome.item.target.kind
    return choice_moves_figures(kind, outcome.answer.decision)


def decision_entry(
    outcome: Outcome, index: int, transcript: str, model: str, effort: str
) -> dict[str, Any]:
    answer = outcome.answer
    assert answer is not None
    return {
        "decision_id": decision_id(index),
        "target": outcome.item.target.to_json(),
        "rule": outcome.item.rule,
        "decision": answer.decision,
        "reasoning": answer.reasoning,
        "evidence": list(answer.evidence),
        "confidence": answer.confidence,
        "date": date.today().isoformat(),
        "approval": None,
        "agent": {
            "model": model,
            "effort": effort,
            "prompt_sha256": prompt_sha256(outcome.item),
            "attempts": outcome.attempts,
            "figures_moved": list(outcome.figures_moved),
            "needs_approval": needs_approval(outcome),
            "transcript": transcript,
        },
    }


def transcript(outcome: Outcome, index: int) -> dict[str, Any]:
    conversation = outcome.conversation
    return {
        "decision_id": decision_id(index),
        "target": outcome.item.target.to_json(),
        "rule": outcome.item.rule,
        "outcome": "decided" if outcome.answer else "no decision; item left as is",
        "failures": list(outcome.failures),
        "prompt_sha256": prompt_sha256(outcome.item),
        "request": {k: v for k, v in conversation.request().items() if k != "messages"},
        "messages": conversation.messages,
        "usage": [r.get("usage", {}) for r in conversation.responses],
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def write_record(
    outcomes: list[Outcome], decisions_path: Path, model: str, effort: str
) -> None:
    runs = decisions_path.parent / "agent_runs"
    entries = []
    for index, outcome in enumerate(outcomes, start=1):
        path = runs / f"{decision_id(index)}.json"
        write_json(path, transcript(outcome, index))
        if outcome.answer is not None:
            name = display_path(path)
            entries.append(decision_entry(outcome, index, name, model, effort))
    write_json(decisions_path, {"decisions": entries})


def tokens(outcomes: list[Outcome]) -> dict[str, int]:
    usage = [
        response.get("usage", {})
        for outcome in outcomes
        for response in outcome.conversation.responses
    ]
    return {
        "input": sum(u.get("input_tokens", 0) for u in usage),
        "output": sum(u.get("output_tokens", 0) for u in usage),
    }


def outcome_line(outcome: Outcome, index: int) -> str:
    head = f"{decision_id(index)} {outcome.item.target.describe()}"
    answer = outcome.answer
    if answer is None:
        return f"{head}: no decision ({outcome.failures[-1]})"
    status = "needs your approval" if needs_approval(outcome) else "applies"
    moved = ", ".join(outcome.figures_moved) or "no figure"
    return (
        f"{head}: {answer.decision} ({answer.confidence}, "
        f"{outcome.attempts} attempt(s)); {status}; moves {moved}"
    )


def summary(outcomes: list[Outcome]) -> str:
    used = tokens(outcomes)
    cost = sum(used[k] * PRICE_PER_MILLION[k] for k in used) / 1_000_000
    return "\n".join(
        [
            *(outcome_line(o, i) for i, o in enumerate(outcomes, start=1)),
            f"tokens: {used['input']} in, {used['output']} out; "
            f"about ${cost:.2f} at list price",
        ]
    )
