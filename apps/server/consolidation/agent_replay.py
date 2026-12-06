"""Replay review-agent decisions: which ones apply, and the issue each one leaves.

A decision that changes no figure (confirm a hold, keep a mapping, no group account
fits, an intercompany judgement) applies without approval. One that would move a figure
(post or reject a journal, map an account to a group code) applies only after a named
person approves it, and then runs through the override path with the agent's stricter
limits. A human override on the same target wins. The detecting rule's own issue stays.
"""

from dataclasses import dataclass

from consolidation.load.agent_decisions import (
    KEEP_MAPPING,
    NO_ACCOUNT_FITS,
    AgentDecision,
    LoadedAgentDecisions,
)
from consolidation.load.inputs import Inputs
from consolidation.load.overrides import Override, current_target
from consolidation.model import Action, Issue


@dataclass(frozen=True)
class Replay:
    overrides: tuple[Override, ...]
    issues: tuple[Issue, ...]


def choice_moves_figures(kind: str, choice: str) -> bool:
    if kind == "journal":
        return choice in ("post", "reject")
    if kind == "mapping":
        return choice not in (KEEP_MAPPING, NO_ACCOUNT_FITS)
    return False


def moves_figures(decision: AgentDecision) -> bool:
    return choice_moves_figures(decision.target.kind, decision.decision)


def as_override(decision: AgentDecision) -> Override:
    assert decision.approval is not None
    return Override(
        target=decision.target,
        decision=decision.decision,
        reviewer=decision.approval.reviewer,
        reason=decision.approval.reason,
        date=decision.approval.date,
        source=decision.source,
        agent_decision=decision.decision_id,
    )


def outcome(decision: AgentDecision, superseded: bool) -> tuple[Action, str]:
    approval = decision.approval
    if superseded:
        return Action.FLAGGED, "a human override on the same target wins; not applied"
    if not moves_figures(decision):
        return Action.ASSUMED, "applied; it changes no figure"
    if approval is None:
        return Action.FLAGGED, "it would move a figure, so it waits for approval"
    return Action.ASSUMED, (
        f'approved by {approval.reviewer} on {approval.date}: "{approval.reason}"; '
        "applied through the override path"
    )


def decision_issue(decision: AgentDecision, superseded: bool) -> Issue:
    action, result = outcome(decision, superseded)
    detail = (
        f"{decision.decision_id} {decision.target.describe()} ({decision.rule}): "
        f"the review agent ({decision.model}, {decision.confidence} confidence) "
        f"decided {decision.decision}; {result}. Its reasoning: {decision.reasoning}"
    )
    sources = (decision.source, *decision.evidence)
    return Issue("agent.decision", action, sources, detail)


def stale_issue(decision: AgentDecision) -> Issue:
    detail = (
        f"{decision.decision_id} {decision.target.describe()} has changed since the "
        f"review agent decided on {decision.date}; decision ignored"
    )
    return Issue("agent.stale", Action.FLAGGED, (decision.source,), detail)


def replay_agent_decisions(
    loaded: LoadedAgentDecisions, inputs: Inputs, human: tuple[Override, ...]
) -> Replay:
    human_targets = {(o.target.kind, o.target.key) for o in human}
    overrides, issues = [], []
    for decision in loaded.decisions:
        target = decision.target
        if current_target(inputs, target.kind, target.key) != target:
            issues.append(stale_issue(decision))
            continue
        superseded = (target.kind, target.key) in human_targets
        issues.append(decision_issue(decision, superseded))
        if not superseded and moves_figures(decision) and decision.approval:
            overrides.append(as_override(decision))
    return Replay(tuple(overrides), tuple(issues))
