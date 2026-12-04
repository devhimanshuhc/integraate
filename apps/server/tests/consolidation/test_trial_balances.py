from decimal import Decimal
from pathlib import Path

import pytest

from consolidation.load.inputs import load_inputs
from consolidation.model import InputFormatError, Line
from consolidation.pack import load_pack
from consolidation.tb_checks import check_tb_balances

TRIAL_BALANCES = load_inputs(load_pack()).trial_balances


def lines_for(entity: str, account: str) -> list[Line]:
    return [line for line in TRIAL_BALANCES[entity] if line.account == account]


def test_every_row_loads_with_its_source_line() -> None:
    assert {e: len(lines) for e, lines in TRIAL_BALANCES.items()} == {
        "US": 25,
        "UK": 23,
        "IN": 20,
    }
    assert str(TRIAL_BALANCES["US"][0].sources[0]) == "tb_us.csv:2"
    assert str(TRIAL_BALANCES["IN"][-1].sources[0]) == "tb_in.csv:21"


@pytest.mark.parametrize(
    ("entity", "account", "amount"),
    [
        ("US", "1100", "4875000.00"),
        ("US", "3200", "-14069373.43"),
        ("UK", "2100", "-1210000.00"),
        ("UK", "0031", "-1060000.00"),
        ("IN", "IN-BNK-01", "285000000.00"),
        ("IN", "IN-REV", "-642000000.00"),
    ],
)
def test_amounts_are_signed_debit_positive(
    entity: str, account: str, amount: str
) -> None:
    assert [line.amount for line in lines_for(entity, account)] == [Decimal(amount)]


def test_codes_keep_leading_zeros() -> None:
    accounts = {line.account for line in TRIAL_BALANCES["UK"]}
    assert {"0030", "0031"} <= accounts


def test_split_rows_stay_separate_with_their_own_lines() -> None:
    wages = lines_for("UK", "7000")
    assert [(str(w.sources[0]), w.amount) for w in wages] == [
        ("tb_uk.csv:18", Decimal("812500.00")),
        ("tb_uk.csv:19", Decimal("812500.00")),
    ]


def test_foreign_currency_rows_keep_their_transaction_amount() -> None:
    sgd_bank, usd_payable = lines_for("UK", "1210")[0], lines_for("UK", "2150")[0]
    gbp_bank = lines_for("UK", "1200")[0]

    assert (sgd_bank.foreign_amount, sgd_bank.foreign_currency) == (
        Decimal(40000),
        "SGD",
    )
    assert sgd_bank.amount == Decimal("23010.00")
    assert (usd_payable.foreign_amount, usd_payable.foreign_currency) == (
        Decimal(-629840),
        "USD",
    )
    assert (gbp_bank.foreign_amount, gbp_bank.foreign_currency) == (None, None)


def test_every_delivered_trial_balance_nets_to_zero() -> None:
    assert check_tb_balances(TRIAL_BALANCES) == []


@pytest.mark.parametrize(
    ("name", "old", "new", "message"),
    [
        ("tb_uk.csv", "nominal_code,", "code,", "tb_uk.csv: expected header"),
        ("tb_in.csv", "285000000.00,Dr", "285000000.00,DR", "tb_in.csv:2 dr_cr"),
        ("tb_us.csv", "4875000.00", '"4,875,000.00"', "tb_us.csv:2 debit"),
        ("entities.csv", "NetSuite", "SAP", "no reader for ERP 'SAP'"),
    ],
    ids=["header renamed", "bad Dr/Cr flag", "thousands separator", "unknown ERP"],
)
def test_layout_changes_halt(
    data_copy: Path, edit_input, name: str, old: str, new: str, message: str
) -> None:
    edit_input(name, old, new)

    with pytest.raises(InputFormatError, match=message):
        load_inputs(load_pack(data_copy))


def test_unbalanced_trial_balance_is_flagged(data_copy: Path, edit_input) -> None:
    edit_input("tb_uk.csv", "1240000.00", "1240000.10")

    issues = check_tb_balances(load_inputs(load_pack(data_copy)).trial_balances)

    assert [(i.rule, str(i.sources[0]), i.amount, i.currency) for i in issues] == [
        ("tb.balances", "tb_uk.csv", Decimal("0.10"), "GBP")
    ]


def test_imbalance_within_tolerance_passes(data_copy: Path, edit_input) -> None:
    edit_input("tb_uk.csv", "1240000.00", "1240000.004")

    assert check_tb_balances(load_inputs(load_pack(data_copy)).trial_balances) == []
