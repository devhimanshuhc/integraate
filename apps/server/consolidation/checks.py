"""Invariants checked before any output is written.

A failure stops the run: only issues.json and run_manifest.json are written and the
exit code is 1. Overrides never bypass these checks.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.consolidate import GroupTrialBalance
from consolidation.journal_decisions import JournalResult
from consolidation.load.inputs import Inputs
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef
from consolidation.statements import RETAINED_EARNINGS, SHARE_CAPITAL, Statements
from consolidation.translate import PRESENTATION_CURRENCY, Translation


@dataclass(frozen=True)
class Check:
    name: str
    value: Decimal
    currency: str | None = PRESENTATION_CURRENCY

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


def entity_checks(
    lines: dict[str, list[Line]], translation: Translation, inputs: Inputs
) -> list[Check]:
    """Each entity nets to zero in its own currency before translation, so its
    translation difference is translation alone and never absorbs an unbalanced or
    partly mapped trial balance. An entity already in GBP has none."""
    currencies = {e.entity_id: e.functional_currency for e in inputs.entities}
    checks = [
        Check(
            f"entity_nets_to_zero_before_translation: {entity}",
            net(entity_lines),
            currencies.get(entity),
        )
        for entity, entity_lines in sorted(lines.items())
    ]
    checks += [
        Check(
            f"translation_difference_is_zero: {t.entity.entity_id}",
            t.difference.amount,
        )
        for t in translation.entities
        if t.entity.functional_currency == PRESENTATION_CURRENCY
    ]
    return checks


def ownership_check(gap_in_points: Decimal) -> Check:
    return Check(
        "ownership_agrees_with_acquisition_note (percentage points)",
        gap_in_points,
        None,
    )


def names(tb: GroupTrialBalance, codes: tuple[str, ...]) -> set[str]:
    return {b.account.name for b in tb.balances if b.account.code in codes}


def failed_issue(check: Check) -> Issue:
    return Issue(
        rule="check.failed",
        action=Action.BLOCKED,
        sources=(SourceRef("run_manifest.json"),),
        detail=f"{check.name}: off by {check.value}; no statements are written",
        amount=check.value,
        currency=check.currency,
    )
