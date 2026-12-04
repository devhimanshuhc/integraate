from decimal import Decimal
from pathlib import Path

from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from consolidation.pipeline import RunResult, run
from consolidation.translate import EntityTranslation

CENT = Decimal("0.01")
RESULT = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES)
INDIA_NET_ASSETS_AT_ACQUISITION = Decimal("678000000")
INDIA_PROFIT_AFTER_JOURNALS = Decimal("39600000")


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def india(result: RunResult = RESULT) -> EntityTranslation:
    return next(t for t in result.translation.entities if t.entity.entity_id == "IN")


def rate(name: str) -> Decimal:
    value = india().rates[name].value
    assert value is not None
    return value


def test_group_tb_and_every_entry_net_to_zero() -> None:
    assert cents(RESULT.group_tb.net()) == 0
    for entry in RESULT.group_tb.entries:
        assert cents(sum((line.amount for line in entry.lines), Decimal(0))) == 0


def test_balance_sheet_balances() -> None:
    assert cents(RESULT.statements.balance_difference) == 0


def test_opening_equity_comes_from_prior_year_and_uk_investment_is_gone() -> None:
    tb = RESULT.group_tb

    assert cents(-tb.amount("3100")) == Decimal("1250000.00")
    assert cents(-tb.amount("3200")) == Decimal("12604747.93")
    assert cents(tb.amount("1600")) == 0
    assert cents(tb.amount("1610")) == 0


def test_goodwill_is_held_in_inr_and_retranslated_at_closing() -> None:
    goodwill = RESULT.investments.goodwill
    assert goodwill is not None
    inr = Decimal("147600000")

    assert cents(goodwill.closing) == cents(inr / rate("closing"))
    assert cents(goodwill.at_acquisition) == cents(inr / rate("equity"))
    assert cents(goodwill.closing) == Decimal("1375815.07")
    assert cents(RESULT.group_tb.amount("1700")) == Decimal("1375815.07")


def test_nci_recomputed_from_india_net_assets() -> None:
    statements = RESULT.statements
    nci = next(row for row in statements.equity if row.component.startswith("Non"))
    closing_net_assets = INDIA_NET_ASSETS_AT_ACQUISITION + INDIA_PROFIT_AFTER_JOURNALS
    share = Decimal("0.2")

    assert RESULT.investments.nci_at_acquisition is not None
    assert cents(RESULT.investments.nci_at_acquisition) == cents(
        share * INDIA_NET_ASSETS_AT_ACQUISITION / rate("equity")
    )
    assert cents(statements.profit_nci) == cents(
        share * INDIA_PROFIT_AFTER_JOURNALS / rate("average")
    )
    assert cents(nci.closing) == cents(share * closing_net_assets / rate("closing"))


def test_investment_not_named_in_the_parent_tb_is_blocked(
    data_copy: Path, edit_input
) -> None:
    edit_input("tb_us.csv", "Investment in Northwind UK Ltd", "Investment in UK sub")

    result = run(data_copy, DEFAULT_OVERRIDES)

    assert ("consolidation.investment_not_found", "blocked") in [
        (issue.rule, issue.action) for issue in result.issues
    ]
