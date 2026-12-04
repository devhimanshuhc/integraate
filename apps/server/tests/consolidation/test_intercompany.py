from decimal import Decimal
from pathlib import Path

from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from consolidation.pipeline import RunResult, run

CENT = Decimal("0.01")
RESULT = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES)
UK_RECORDS_2291 = (
    "UK,US,INV-US-2291,2024-12-31,USD,10160.00,GBP,8108.54,Management fee\r\n"
)


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def rules(result: RunResult) -> list[str]:
    return [issue.rule for issue in result.issues]


def test_invoice_missing_at_the_uk_is_recorded_in_transit_at_closing() -> None:
    [item] = RESULT.transit.in_transit

    assert item.document.doc_ref == "INV-US-2291"
    assert [(line.account, cents(line.amount)) for line in item.lines] == [
        ("2150", Decimal("-8108.54")),
        ("8210", Decimal("8108.54")),
    ]
    assert [str(s) for s in item.lines[0].sources] == [
        "intercompany.csv:6",
        "fx_rates.csv:6",
    ]


def test_gap_splits_into_in_transit_and_payable_not_retranslated() -> None:
    ic = RESULT.intercompany

    assert cents(ic.gap) == Decimal("20066.42")
    assert {c.name: cents(c.amount) for c in ic.causes} == {
        "in_transit": Decimal("8108.54"),
        "payable_not_retranslated": Decimal("11957.88"),
    }
    assert cents(ic.unexplained) == 0
    assert {"tb_us.csv:4", "tb_uk.csv:10", "intercompany.csv:6"} <= {
        str(s) for s in ic.gap_sources
    }
    by_invoice = ic.causes[1].by_invoice
    assert cents(sum(by_invoice.values(), Decimal(0))) == Decimal("11957.88")


def test_income_and_expense_leave_an_exchange_difference_to_7300() -> None:
    ic = RESULT.intercompany

    assert cents(ic.residual) == Decimal("-1966.21")
    assert cents(sum(ic.residual_by_invoice.values(), Decimal(0))) == Decimal("1966.21")
    assert cents(ic.residual_by_invoice["INV-US-2257"]) == Decimal("5437.01")
    leftover = [
        line for e in ic.entries for line in e.lines if line.group_account == "7300"
    ]
    assert [cents(line.amount) for line in leftover] == [Decimal("-1966.21")]


def test_every_elimination_nets_to_zero() -> None:
    for entry in RESULT.intercompany.entries:
        assert cents(sum((line.amount for line in entry.lines), Decimal(0))) == 0


def test_only_the_odd_booking_rate_is_flagged() -> None:
    flagged = [i for i in RESULT.issues if i.rule == "ic.booking_rate_outlier"]

    assert [str(i.sources[0]) for i in flagged] == ["intercompany.csv:9"]


def test_invoice_recorded_on_both_sides_but_missing_from_the_tb_is_unexplained(
    data_copy: Path,
) -> None:
    path = data_copy / "intercompany.csv"
    path.write_bytes(path.read_bytes() + UK_RECORDS_2291.encode())

    result = run(data_copy, DEFAULT_OVERRIDES)

    assert result.transit.in_transit == ()
    assert cents(result.intercompany.unexplained) == Decimal("8108.54")
    assert "ic.balance_difference" in rules(result)
