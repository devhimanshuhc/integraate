"""Split an entity acquired during the year into pre- and post-acquisition profit.

Its TB covers its own year to date (India: April to December). Monthly P&L rows dated
before the acquisition month are pre-acquisition: they come off each P&L account and go
to retained earnings, where they are part of the net assets the parent bought. Each TB
P&L account must equal the sum of its monthly rows (monthly.reconciles_to_tb).
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from consolidation.figures import MONETARY_FIGURES
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity, MonthlyAmount
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef
from consolidation.period import REPORTING_END, REPORTING_START

RETAINED_EARNINGS = "3200"


@dataclass(frozen=True)
class Split:
    entity: Entity
    lines: tuple[Line, ...]
    pre_acquisition_profit: Decimal
    post_acquisition_profit: Decimal
    issues: tuple[Issue, ...]


def acquired_in_period(inputs: Inputs) -> list[Entity]:
    return [
        e
        for e in inputs.entities
        if e.acquisition_date and REPORTING_START < e.acquisition_date <= REPORTING_END
    ]


def total(amounts: list[Decimal]) -> Decimal:
    return sum(amounts, Decimal(0))


def pl_lines(lines: tuple[Line, ...], inputs: Inputs) -> list[Line]:
    return [
        line
        for line in lines
        if inputs.group_accounts[line.group_account or ""].statement == "PL"
    ]


def reconcile_issue(
    entity: Entity, account: str, booked: list[Line], monthly: list[MonthlyAmount]
) -> Issue | None:
    in_tb = total([line.amount for line in booked])
    in_monthly = total([row.amount for row in monthly])
    difference = in_tb - in_monthly
    if abs(difference) <= TOLERANCE:
        return None
    sources = (
        *(line.sources[0] for line in booked),
        *(row.source for row in monthly),
    )
    outcome = (
        "the pre-acquisition part is taken from the monthly rows, the rest stays "
        "post-acquisition"
        if booked
        else "no TB line to split, so the monthly rows are not used"
    )
    return Issue(
        rule="monthly.reconciles_to_tb",
        action=Action.FLAGGED,
        sources=sources or (SourceRef(entity.tb_file),),
        detail=f"{entity.entity_id} {account}: TB {in_tb} vs monthly P&L "
        f"{in_monthly}; {outcome}",
        amount=difference,
        currency=entity.functional_currency,
        affects=MONETARY_FIGURES,
    )


def move_to_reserves(
    line: Line, pre: list[MonthlyAmount], completion: date
) -> list[Line]:
    amount = total([row.amount for row in pre])
    if not pre or abs(amount) <= TOLERANCE:
        return []
    sources = tuple(row.source for row in pre)
    name = f"{line.account} {line.name}: before {completion:%Y-%m}, pre-acquisition"
    return [
        Line(
            line.entity,
            line.account,
            name,
            -amount,
            line.currency,
            sources,
            line.group_account,
        ),
        Line(
            line.entity,
            RETAINED_EARNINGS,
            name,
            amount,
            line.currency,
            sources,
            RETAINED_EARNINGS,
        ),
    ]


def mid_month_issue(entity: Entity, completion: date) -> Issue:
    return Issue(
        rule="period.mid_month_acquisition",
        action=Action.ASSUMED,
        sources=(entity.source,),
        detail=f"{entity.entity_id} acquired on {completion}; the monthly P&L cannot "
        f"split {completion:%Y-%m}, so the whole month is treated as post-acquisition",
        currency=entity.functional_currency,
        affects=MONETARY_FIGURES,
    )


def split_entity(entity: Entity, lines: tuple[Line, ...], inputs: Inputs) -> Split:
    completion = entity.acquisition_date or REPORTING_START
    cutoff = completion.strftime("%Y-%m")
    monthly = inputs.monthly_pl.get(entity.entity_id, ())
    profit_lines = pl_lines(lines, inputs)
    accounts = sorted(
        {line.account for line in profit_lines} | {row.account for row in monthly}
    )
    moved: list[Line] = []
    issues: list[Issue] = []
    for account in accounts:
        booked = [line for line in profit_lines if line.account == account]
        rows = [row for row in monthly if row.account == account]
        issue = reconcile_issue(entity, account, booked, rows)
        issues += [issue] if issue else []
        if booked:
            pre = [row for row in rows if row.month < cutoff]
            moved += move_to_reserves(booked[0], pre, completion)
    issues += [mid_month_issue(entity, completion)] if completion.day != 1 else []
    pre_profit = -total(
        [line.amount for line in moved if line.account == RETAINED_EARNINGS]
    )
    post_profit = -total([line.amount for line in profit_lines]) - pre_profit
    return Split(entity, tuple(moved), pre_profit, post_profit, tuple(issues))


def split_acquired(lines: dict[str, tuple[Line, ...]], inputs: Inputs) -> list[Split]:
    return [
        split_entity(entity, lines[entity.entity_id], inputs)
        for entity in acquired_in_period(inputs)
    ]
