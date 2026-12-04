"""Invariants checked before any output is written.

A failure stops the run: only issues.json and run_manifest.json are written and the
exit code is 1. Overrides never bypass these checks.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.consolidate import GroupTrialBalance
from consolidation.journal_decisions import JournalResult
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef
from consolidation.statements import RETAINED_EARNINGS, SHARE_CAPITAL, Statements


@dataclass(frozen=True)
class Check:
    name: str
    value: Decimal

    @property
    def passed(self) -> bool:
        return abs(self.value) <= TOLERANCE


def net(lines: tuple[Line, ...] | list[Line]) -> Decimal:
    return sum((line.amount for line in lines), Decimal(0))


def run_checks(
    tb: GroupTrialBalance, statements: Statements, journals: JournalResult
) -> list[Check]:
    checks = [
        Check("group_tb_nets_to_zero", tb.net()),
        Check("balance_sheet_balances", statements.balance_difference),
    ]
    checks += [
        Check(f"entry_nets_to_zero: {e.description}", net(e.lines)) for e in tb.entries
    ]
    checks += [
        Check(f"posted_journals_balance: {entity}", net(lines))
        for entity, lines in sorted(journals.posted_lines.items())
    ]
    checks += [
        Check(
            f"equity_rolls_forward: {row.component}",
            row.closing - row.opening - row.profit - row.translation - row.acquisition,
        )
        for row in statements.equity
        if row.component in names(tb, (SHARE_CAPITAL, RETAINED_EARNINGS))
    ]
    return checks


def names(tb: GroupTrialBalance, codes: tuple[str, ...]) -> set[str]:
    return {b.account.name for b in tb.balances if b.account.code in codes}


def failed_issue(check: Check) -> Issue:
    return Issue(
        rule="check.failed",
        action=Action.BLOCKED,
        sources=(SourceRef("run_manifest.json"),),
        detail=f"{check.name}: off by {check.value}; no statements are written",
        amount=check.value,
        currency="GBP",
    )
