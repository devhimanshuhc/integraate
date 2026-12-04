from pathlib import Path

import pytest

from consolidation.acquisition_checks import cross_check
from consolidation.fx import rate_problems, usable_rates
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import load_inputs
from consolidation.model import Issue
from consolidation.pack import load_pack

DELIVERED = load_inputs(load_pack()).fx_rates
DUPLICATE_CLOSING = "GBP,USD,closing,1.2600,2024-12-31,USD per 1 GBP\r\n"


def summary(issues: list[Issue]) -> list[tuple[str, str, list[str]]]:
    return [(i.rule, i.action, [str(s) for s in i.sources]) for i in issues]


def test_delivered_rates_are_all_usable() -> None:
    assert rate_problems(DELIVERED) == []
    assert usable_rates(DELIVERED) == DELIVERED


@pytest.mark.parametrize("bad", ["0", "0.0000", "-1.2530"])
def test_rate_at_or_below_zero_is_blocked_and_not_used(
    data_copy: Path, edit_input, bad: str
) -> None:
    edit_input("fx_rates.csv", "GBP,USD,closing,1.2530", f"GBP,USD,closing,{bad}")

    rates = load_inputs(load_pack(data_copy)).fx_rates

    assert summary(rate_problems(rates)) == [
        ("fx.rate_invalid", "blocked", ["fx_rates.csv:6"])
    ]
    assert [r.source.line for r in rates if r not in usable_rates(rates)] == [6]


def test_two_rows_for_one_rate_block_both(data_copy: Path) -> None:
    path = data_copy / "fx_rates.csv"
    path.write_bytes(path.read_bytes() + DUPLICATE_CLOSING.encode())

    rates = load_inputs(load_pack(data_copy)).fx_rates

    assert summary(rate_problems(rates)) == [
        ("fx.rate_duplicate", "blocked", ["fx_rates.csv:6", "fx_rates.csv:14"])
    ]
    assert [r.source.line for r in rates if r not in usable_rates(rates)] == [6, 14]


def test_zero_spot_rate_gives_a_missing_rate_not_a_crash(
    data_copy: Path, edit_input
) -> None:
    edit_input("fx_rates.csv", "USD,INR,spot,83.39", "USD,INR,spot,0")
    pack = load_pack(data_copy)

    issues = cross_check(
        parse_acquisition_note(pack.text("acquisition_note.md")), load_inputs(pack)
    )

    assert [i.rule for i in issues] == ["fx.rate_missing"]
