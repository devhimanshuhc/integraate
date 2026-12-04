from decimal import Decimal
from pathlib import Path

from consolidation.accounts import AccountResolver
from consolidation.load.inputs import load_inputs
from consolidation.mapping import map_trial_balances
from consolidation.pack import load_pack
from consolidation.pre_acquisition import RETAINED_EARNINGS, Split, split_acquired


def split(data_dir: Path | None = None) -> Split:
    inputs = load_inputs(load_pack(data_dir) if data_dir else load_pack())
    mapped = map_trial_balances(inputs, AccountResolver(inputs, {}))
    [result] = split_acquired(mapped.lines, inputs)
    return result


def test_india_profit_splits_at_the_acquisition_month() -> None:
    result = split()

    assert result.entity.entity_id == "IN"
    assert result.pre_acquisition_profit == Decimal("18000000.00")
    assert result.post_acquisition_profit == Decimal("42000000.00")
    assert result.issues == ()
    assert sum(line.amount for line in result.lines) == 0


def test_pre_acquisition_profit_moves_to_retained_earnings_with_month_rows() -> None:
    reserves = [
        line for line in split().lines if line.group_account == RETAINED_EARNINGS
    ]

    assert sum(line.amount for line in reserves) == Decimal("-18000000.00")
    revenue = next(line for line in reserves if line.name.startswith("IN-REV"))
    assert [str(s) for s in revenue.sources] == [
        "in_pl_monthly.csv:2",
        "in_pl_monthly.csv:3",
        "in_pl_monthly.csv:4",
    ]


def test_a_later_acquisition_date_moves_more_profit_before_it(
    data_copy: Path, edit_input
) -> None:
    edit_input("entities.csv", "2024-07-01", "2024-10-01")

    result = split(data_copy)

    assert result.pre_acquisition_profit == Decimal("38160000.00")
    assert result.post_acquisition_profit == Decimal("21840000.00")


def test_mid_month_acquisition_says_how_the_month_was_treated(
    data_copy: Path, edit_input
) -> None:
    edit_input("entities.csv", "2024-07-01", "2024-07-15")

    result = split(data_copy)

    assert result.pre_acquisition_profit == Decimal("18000000.00")
    assert [i.rule for i in result.issues] == ["period.mid_month_acquisition"]


def test_tb_line_not_matching_its_months_is_flagged(
    data_copy: Path, edit_input
) -> None:
    edit_input("tb_in.csv", "Rent,FY25 YTD,21000000.00", "Rent,FY25 YTD,21000001.00")

    [issue] = split(data_copy).issues

    assert (issue.rule, issue.action, issue.amount) == (
        "monthly.reconciles_to_tb",
        "flagged",
        Decimal("1.00"),
    )


def test_monthly_rows_for_an_account_not_in_the_tb_are_flagged(
    data_copy: Path, edit_input
) -> None:
    edit_input("in_pl_monthly.csv", "IN-TXE,Tax expense,2024-12", "IN-XXX,Tax,2024-12")

    issues = split(data_copy).issues

    assert sorted(i.detail.split(":")[0] for i in issues) == ["IN IN-TXE", "IN IN-XXX"]
