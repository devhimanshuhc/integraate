from decimal import Decimal
from pathlib import Path

import pytest

from consolidation.accounts import AccountResolver
from consolidation.fx import RateFinder
from consolidation.load.inputs import Inputs, load_inputs
from consolidation.mapping import map_trial_balances
from consolidation.model import InputFormatError
from consolidation.pack import load_pack
from consolidation.retranslate import Retranslation, retranslate

CENT = Decimal("0.01")
SGD_CLOSING = "GBP,SGD,closing,1.7000,2024-12-31,SGD per 1 GBP\r\n"


def run(inputs: Inputs) -> Retranslation:
    mapped = map_trial_balances(inputs, AccountResolver(inputs, {}))
    return retranslate(mapped.lines, inputs, RateFinder(inputs.fx_rates, {}))


def by_account(result: Retranslation) -> dict[str, Decimal]:
    return {line.account: line.amount.quantize(CENT) for line in result.lines}


def test_usd_payable_is_restated_at_closing_with_the_loss_in_7300() -> None:
    result = run(load_inputs(load_pack()))

    assert by_account(result) == {
        "2150": Decimal("-11957.88"),
        "7300": Decimal("11957.88"),
    }
    payable = next(r for r in result.restatements if r.line.account == "2150")
    assert payable.restated is not None
    assert payable.restated.quantize(CENT) == Decimal("-502665.60")
    assert [str(s) for s in result.lines[0].sources] == [
        "tb_uk.csv:10",
        "map_uk.csv:10",
        "group_coa.csv:13",
        "fx_rates.csv:6",
    ]


def test_missing_sgd_closing_keeps_the_booked_amount_and_says_what_it_touches() -> None:
    result = run(load_inputs(load_pack()))
    issue = next(i for i in result.issues if i.rule == "fx.rate_missing")

    assert "1210" not in by_account(result)
    assert (issue.action, issue.amount, str(issue.sources[0])) == (
        "assumed",
        Decimal("23010.00"),
        "tb_uk.csv:3",
    )
    assert issue.affects == (
        "group_profit",
        "profit_owners",
        "total_assets",
        "total_equity",
        "sgd_bank_gbp",
    )


def test_an_added_sgd_closing_rate_is_used(data_copy: Path) -> None:
    path = data_copy / "fx_rates.csv"
    path.write_bytes(path.read_bytes() + SGD_CLOSING.encode())

    result = run(load_inputs(load_pack(data_copy)))

    assert by_account(result)["1210"] == Decimal("519.41")
    assert "fx.rate_missing" not in [i.rule for i in result.issues]


def test_foreign_line_without_a_transaction_amount_is_flagged(
    data_copy: Path, edit_input
) -> None:
    edit_input("tb_uk.csv", "USD,-629840.00,", "USD,,")

    result = run(load_inputs(load_pack(data_copy)))

    assert "2150" not in by_account(result)
    assert ("fx.foreign_amount_missing", "flagged") in [
        (i.rule, i.action) for i in result.issues
    ]


def test_policy_3_needs_group_account_7300(data_copy: Path, edit_input) -> None:
    edit_input(
        "group_coa.csv",
        "7300,Foreign exchange gains and losses,Expense,PL,NonCash,Debit\r\n",
        "",
    )

    with pytest.raises(InputFormatError, match="7300"):
        run(load_inputs(load_pack(data_copy)))
