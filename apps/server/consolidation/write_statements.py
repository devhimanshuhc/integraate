"""balance_sheet.json, profit_and_loss.json and changes_in_equity.json.

Shown signs: income, liabilities and equity positive, expenses negative. Each line
names its group account, so consolidated_tb.csv gives its source rows. Every figure is
rounded on its own and a `rounding` entry shows where rounded parts do not foot.
"""

from decimal import Decimal
from typing import Any

from consolidation.consolidate import GroupBalance, GroupTrialBalance
from consolidation.period import REPORTING_END, REPORTING_START
from consolidation.statements import EquityLine, Statements
from consolidation.translate import PRESENTATION_CURRENCY
from consolidation.write_format import rounded, with_rounding

EQUITY_COLUMNS = ("opening", "profit", "translation", "acquisition", "closing")


def header(**extra: str) -> dict[str, str]:
    return {"currency": PRESENTATION_CURRENCY, **extra}


def account_lines(balances: list[GroupBalance], sign: int) -> list[dict[str, Any]]:
    return [
        {"account": b.account.code, "name": b.account.name, "amount": sign * b.amount}
        for b in balances
    ]


def section(balances: list[GroupBalance], sign: int) -> dict[str, Any]:
    amounts = [sign * b.amount for b in balances]
    total = sum(amounts, Decimal(0))
    payload = {"lines": account_lines(balances, sign), "total": total}
    return with_rounding(payload, amounts, total)


def of_type(tb: GroupTrialBalance, account_type: str) -> list[GroupBalance]:
    return [b for b in tb.balances if b.account.account_type == account_type]


def equity_section(rows: tuple[EquityLine, ...], total: Decimal) -> dict[str, Any]:
    lines = [{"name": row.component, "amount": row.closing} for row in rows]
    payload = {"lines": lines, "total": total}
    return with_rounding(payload, [row.closing for row in rows], total)


def balance_sheet(tb: GroupTrialBalance, statements: Statements) -> dict[str, Any]:
    liabilities_and_equity = statements.total_liabilities + statements.total_equity
    return {
        **header(as_of=REPORTING_END.isoformat()),
        "assets": section(of_type(tb, "Asset"), 1),
        "liabilities": section(of_type(tb, "Liability"), -1),
        "equity": equity_section(statements.equity, statements.total_equity),
        "liabilities_and_equity": with_rounding(
            {"total": liabilities_and_equity},
            [statements.total_liabilities, statements.total_equity],
            liabilities_and_equity,
        ),
        "balances": rounded(statements.balance_difference) == 0,
    }


def profit_and_loss(tb: GroupTrialBalance, statements: Statements) -> dict[str, Any]:
    profit_lines = [b for b in tb.balances if b.account.statement == "PL"]
    amounts = [-b.amount for b in profit_lines]
    attribution = with_rounding(
        {
            "owners_of_the_parent": statements.profit_owners,
            "non_controlling_interest": statements.profit_nci,
        },
        [statements.profit_owners, statements.profit_nci],
        statements.profit,
    )
    return with_rounding(
        {
            **header(period=f"{REPORTING_START} to {REPORTING_END}"),
            "lines": account_lines(profit_lines, -1),
            "revenue": statements.revenue,
            "profit_for_the_year": statements.profit,
            "attributable_to": attribution,
        },
        amounts,
        statements.profit,
    )


def equity_row(row: EquityLine) -> dict[str, Any]:
    return {"component": row.component, **{c: getattr(row, c) for c in EQUITY_COLUMNS}}


def changes_in_equity(statements: Statements) -> dict[str, Any]:
    rows = statements.equity
    totals = {c: sum((getattr(r, c) for r in rows), Decimal(0)) for c in EQUITY_COLUMNS}
    gaps = {
        c: rounded(totals[c]) - sum(rounded(getattr(r, c)) for r in rows)
        for c in EQUITY_COLUMNS
    }
    payload: dict[str, Any] = {
        **header(period=f"{REPORTING_START} to {REPORTING_END}"),
        "rows": [equity_row(row) for row in rows],
        "total": {"component": "Total equity", **totals},
    }
    if any(gaps.values()):
        payload["rounding"] = {c: gap for c, gap in gaps.items() if gap}
    return payload
