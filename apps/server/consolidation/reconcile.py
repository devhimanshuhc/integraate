"""Reconciliations between sources. They flag a gap; they never change a figure.

subledger.reconciles: each sub-ledger control total against its entity's TB control
account, in the entity's own currency, using the TB as exported, before manual
journals: both come from the same year-end ERP export.

equity.opening_ties: prior_year_group.csv against the parent's opening equity at the
opening rate, less its investments in the subsidiaries it held all year, plus those
subsidiaries' opening equity at the opening rate.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.figures import figures_touched, ordered
from consolidation.fx import RateFinder, opening_key
from consolidation.investments import held_all_year
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity, SubledgerControl
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef
from consolidation.translate import PRESENTATION_CURRENCY

CONTROL_ACCOUNTS = {
    "Accounts receivable (trade)": "1200",
    "Accounts payable (trade)": "2100",
}


@dataclass(frozen=True)
class Reconciliation:
    name: str
    control: Decimal
    tb: Decimal
    currency: str
    sources: tuple[SourceRef, ...]

    @property
    def gap(self) -> Decimal:
        return self.tb - self.control


def total(amounts: list[Decimal]) -> Decimal:
    return sum(amounts, Decimal(0))


def not_checked(row: SubledgerControl, reason: str) -> Issue:
    return Issue(
        rule="subledger.not_checked",
        action=Action.FLAGGED,
        sources=(row.source,),
        detail=f"{row.entity} {row.ledger}: {reason}; not reconciled",
        amount=row.total,
        currency=row.currency,
    )


def subledger(
    row: SubledgerControl, entity: Entity, lines: tuple[Line, ...], inputs: Inputs
) -> Reconciliation | Issue:
    code = CONTROL_ACCOUNTS.get(row.ledger)
    if code is None:
        return not_checked(row, "no known TB control account for this ledger")
    if row.currency != entity.functional_currency:
        return not_checked(row, f"control total is not in {entity.functional_currency}")
    account = inputs.group_accounts[code]
    matched = [line for line in lines if line.group_account == code]
    sign = -1 if account.normal_balance == "Credit" else 1
    return Reconciliation(
        f"{row.entity} {row.ledger}",
        row.total,
        sign * total([line.amount for line in matched]),
        row.currency,
        (row.source, *(line.sources[0] for line in matched)),
    )


def gap_issue(reconciliation: Reconciliation, rule: str, affects: set[str]) -> Issue:
    return Issue(
        rule=rule,
        action=Action.FLAGGED,
        sources=reconciliation.sources,
        detail=f"{reconciliation.name}: TB {reconciliation.tb} vs "
        f"{reconciliation.control}, a gap of {reconciliation.gap}; figures used "
        "as booked, for review",
        amount=reconciliation.gap,
        currency=reconciliation.currency,
        affects=ordered(affects),
    )


def reconcile_subledgers(
    inputs: Inputs, lines: dict[str, tuple[Line, ...]]
) -> tuple[list[Reconciliation], list[Issue]]:
    entities = {e.entity_id: e for e in inputs.entities}
    done, issues = [], []
    for row in inputs.subledger_controls:
        entity = entities.get(row.entity)
        if entity is None:
            issues.append(not_checked(row, "entity is not in entities.csv"))
            continue
        result = subledger(row, entity, lines.get(row.entity, ()), inputs)
        if isinstance(result, Issue):
            issues.append(result)
            continue
        done.append(result)
        if abs(result.gap) > TOLERANCE:
            account = inputs.group_accounts[CONTROL_ACCOUNTS[row.ledger]]
            affects = figures_touched(account, entity) | {"total_equity"}
            issues.append(gap_issue(result, "subledger.reconciles", affects))
    return done, issues


def equity_at_opening(
    entity: Entity, lines: tuple[Line, ...], inputs: Inputs, finder: RateFinder
) -> tuple[Decimal, tuple[SourceRef, ...]] | None:
    rate = finder.find(opening_key(PRESENTATION_CURRENCY, entity.functional_currency))
    if rate.value is None:
        return None
    equity = [
        line
        for line in lines
        if inputs.group_accounts[line.group_account or ""].account_type == "Equity"
    ]
    amount = -total([line.amount for line in equity]) / rate.value
    return amount, (*(line.sources[0] for line in equity), *rate.sources)


def investments_at_opening(
    parent: Entity, subs: list[Entity], lines: tuple[Line, ...], finder: RateFinder
) -> tuple[Decimal, tuple[SourceRef, ...]] | None:
    rate = finder.find(opening_key(PRESENTATION_CURRENCY, parent.functional_currency))
    found = [
        line
        for line in lines
        for sub in subs
        if sub.legal_name.lower() in line.name.lower() and line.amount > 0
    ]
    if rate.value is None:
        return None
    amount = total([line.amount for line in found]) / rate.value
    return amount, (*(line.sources[0] for line in found), *rate.sources)


def opening_equity_tie(
    inputs: Inputs, lines: dict[str, tuple[Line, ...]], finder: RateFinder
) -> tuple[Reconciliation | None, list[Issue]]:
    parents = [e for e in inputs.entities if e.ownership is None]
    if len(parents) != 1:
        return None, []
    parent = parents[0]
    subs = [e for e in inputs.entities if e is not parent and held_all_year(e)]
    parts = [
        equity_at_opening(e, lines.get(e.entity_id, ()), inputs, finder)
        for e in (parent, *subs)
    ]
    investments = investments_at_opening(
        parent, subs, lines.get(parent.entity_id, ()), finder
    )
    if investments is None or any(part is None for part in parts):
        return None, []
    computed = total([p[0] for p in parts if p]) - investments[0]
    prior = inputs.prior_year_equity
    tie = Reconciliation(
        "opening group equity vs entities at the opening rate",
        total([row.amount_gbp for row in prior]),
        computed,
        PRESENTATION_CURRENCY,
        (
            *(row.source for row in prior),
            *(s for p in parts if p for s in p[1]),
            *investments[1],
        ),
    )
    issues = []
    if abs(tie.gap) > TOLERANCE:
        issues.append(gap_issue(tie, "equity.opening_ties", {"total_equity"}))
    return tie, issues
