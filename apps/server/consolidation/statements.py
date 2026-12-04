"""Group statements from the group TB: profit and loss, balance sheet, equity changes.

The group TB is before closing: the year's profit is still in the P&L accounts. Profit
is attributed here: NCI takes (1 - ownership) of each partly owned subsidiary's own
profit in GBP, including eliminations booked against it; group-level differences go to
owners. Amounts are signed as shown: income, liabilities and equity positive.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.consolidate import GroupTrialBalance
from consolidation.load.inputs import Inputs
from consolidation.translate import TRANSLATION_RESERVE

SHARE_CAPITAL, RETAINED_EARNINGS, NCI = "3100", "3200", "3400"


@dataclass(frozen=True)
class EquityLine:
    component: str
    opening: Decimal
    profit: Decimal
    translation: Decimal
    acquisition: Decimal
    closing: Decimal


@dataclass(frozen=True)
class Statements:
    revenue: Decimal
    profit: Decimal
    profit_owners: Decimal
    profit_nci: Decimal
    total_assets: Decimal
    total_liabilities: Decimal
    equity: tuple[EquityLine, ...]
    total_equity: Decimal
    balance_difference: Decimal


def total(amounts: list[Decimal]) -> Decimal:
    return sum(amounts, Decimal(0))


def by_type(tb: GroupTrialBalance, account_type: str) -> Decimal:
    return total(
        [b.amount for b in tb.balances if b.account.account_type == account_type]
    )


def entity_profit(tb: GroupTrialBalance, entity: str, inputs: Inputs) -> Decimal:
    return -total(
        [
            line.amount
            for line in tb.lines
            if line.entity == entity
            and inputs.group_accounts[line.group_account or ""].statement == "PL"
        ]
    )


def nci_profit(tb: GroupTrialBalance, inputs: Inputs) -> Decimal:
    return total(
        [
            (1 - e.ownership) * entity_profit(tb, e.entity_id, inputs)
            for e in inputs.entities
            if e.ownership is not None and e.ownership < 1
        ]
    )


def entry_amount(tb: GroupTrialBalance, kinds: set[str], account: str) -> Decimal:
    return -total(
        [
            line.amount
            for entry in tb.entries
            if entry.kind in kinds
            for line in entry.lines
            if line.group_account == account
        ]
    )


def equity_changes(
    tb: GroupTrialBalance, inputs: Inputs, owners: Decimal, nci: Decimal
) -> tuple[EquityLine, ...]:
    opening = {row.group_account: row.amount_gbp for row in inputs.prior_year_equity}
    nci_at_acquisition = entry_amount(tb, {"acquisition"}, NCI)
    nci_translation = entry_amount(tb, {"nci_translation"}, NCI)
    rows = []
    for code, profit in (
        (SHARE_CAPITAL, Decimal(0)),
        (RETAINED_EARNINGS, owners),
        (TRANSLATION_RESERVE, Decimal(0)),
        (NCI, nci),
    ):
        closing = -tb.amount(code) + profit
        start = opening.get(code, Decimal(0))
        acquisition = nci_at_acquisition if code == NCI else Decimal(0)
        translation = (
            nci_translation
            if code == NCI
            else closing - start
            if code == TRANSLATION_RESERVE
            else Decimal(0)
        )
        rows.append(
            EquityLine(
                inputs.group_accounts[code].name,
                start,
                profit,
                translation,
                acquisition,
                closing,
            )
        )
    return tuple(rows)


def build_statements(tb: GroupTrialBalance, inputs: Inputs) -> Statements:
    profit = -total([b.amount for b in tb.balances if b.account.statement == "PL"])
    profit_nci = nci_profit(tb, inputs)
    equity = equity_changes(tb, inputs, profit - profit_nci, profit_nci)
    assets = by_type(tb, "Asset")
    liabilities = -by_type(tb, "Liability")
    total_equity = total([row.closing for row in equity])
    return Statements(
        revenue=-by_type(tb, "Revenue"),
        profit=profit,
        profit_owners=profit - profit_nci,
        profit_nci=profit_nci,
        total_assets=assets,
        total_liabilities=liabilities,
        equity=equity,
        total_equity=total_equity,
        balance_difference=assets - liabilities - total_equity,
    )
