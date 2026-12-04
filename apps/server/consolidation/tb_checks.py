"""Checks on each trial balance as loaded, before anything is mapped or translated."""

from decimal import Decimal

from consolidation.controls import CONTROL_FIGURE_KEYS
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef

MONETARY_FIGURES = tuple(key for key in CONTROL_FIGURE_KEYS if key != "journals")


def check_tb_balances(trial_balances: dict[str, tuple[Line, ...]]) -> list[Issue]:
    issues = []
    for entity, lines in sorted(trial_balances.items()):
        net = sum((line.amount for line in lines), Decimal(0))
        if abs(net) <= TOLERANCE or not lines:
            continue
        side = "debits exceed credits" if net > 0 else "credits exceed debits"
        issues.append(
            Issue(
                rule="tb.balances",
                action=Action.FLAGGED,
                sources=(SourceRef(lines[0].sources[0].file),),
                detail=f"{entity} trial balance does not net to zero: "
                f"{side} by {abs(net)}",
                amount=net,
                currency=lines[0].currency,
                affects=MONETARY_FIGURES,
            )
        )
    return issues
