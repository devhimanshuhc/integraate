import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from consolidation.acquisition_checks import cross_check
from consolidation.fx import (
    Rate,
    RateFinder,
    applied_rate_overrides,
    average_key,
    closing_key,
    opening_key,
    rate_overrides,
    rate_problems,
    spot_key,
    usable_rates,
)
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import current_target, load_overrides
from consolidation.model import Issue, SourceRef
from consolidation.pack import load_pack
from consolidation.period import REPORTING_END, REPORTING_START

DELIVERED = load_inputs(load_pack()).fx_rates
H2 = (date(2024, 7, 1), REPORTING_END)
FULL_YEAR = (REPORTING_START, REPORTING_END)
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


def find(key: tuple[str, str, str, str], rates=DELIVERED, overrides=None) -> Rate:
    return RateFinder(rates, overrides or {}).find(key)


def test_rate_as_given() -> None:
    rate = find(closing_key("GBP", "USD"))

    assert (rate.value, rate.how, rate.sources) == (
        Decimal("1.2530"),
        "as given",
        (SourceRef("fx_rates.csv", 6),),
    )


def test_inverse_of_a_given_rate() -> None:
    rate = find(closing_key("USD", "GBP"))

    assert rate.value == 1 / Decimal("1.2530")
    assert rate.sources == (SourceRef("fx_rates.csv", 6),)


@pytest.mark.parametrize(
    ("key", "value", "lines"),
    [
        (closing_key("GBP", "INR"), Decimal("107.281860"), [6, 11]),
        (opening_key("GBP", "INR"), Decimal("105.926330"), [2, 7]),
        (spot_key("GBP", "INR", date(2024, 7, 1)), Decimal("105.446655"), [5, 10]),
        (average_key("GBP", "INR", H2), Decimal("107.791800"), [4, 9]),
        (average_key("GBP", "INR", FULL_YEAR), Decimal("106.943040"), [3, 8]),
    ],
    ids=["closing", "opening", "spot", "h2 average", "average"],
)
def test_same_type_cross_rate_through_usd(
    key: tuple[str, str, str, str], value: Decimal, lines: list[int]
) -> None:
    rate = find(key)

    assert rate.value == value
    assert [s.line for s in rate.sources] == lines


def test_missing_rate_is_none_with_a_reason_never_another_type() -> None:
    rate = find(closing_key("GBP", "SGD"))

    assert rate.value is None
    assert rate.how.endswith(
        "not given directly, inverted or as a same-type cross rate"
    )


def test_part_year_window_other_than_h2_has_no_average() -> None:
    october_on = (date(2024, 10, 1), REPORTING_END)

    assert find(average_key("GBP", "INR", october_on)).value is None


def test_two_possible_cross_rates_is_missing(data_copy: Path) -> None:
    path = data_copy / "fx_rates.csv"
    extra = (
        "GBP,EUR,closing,1.2000,2024-12-31,EUR per 1 GBP\r\n"
        "EUR,INR,closing,89.00,2024-12-31,INR per 1 EUR\r\n"
    )
    path.write_bytes(path.read_bytes() + extra.encode())

    rate = find(closing_key("GBP", "INR"), load_inputs(load_pack(data_copy)).fx_rates)

    assert rate.value is None
    assert "through EUR, USD); none is picked" in rate.how


def test_zero_rate_is_not_used_in_a_cross_rate(data_copy: Path, edit_input) -> None:
    edit_input("fx_rates.csv", "USD,INR,closing,85.62", "USD,INR,closing,0")

    rates = load_inputs(load_pack(data_copy)).fx_rates

    assert find(closing_key("GBP", "INR"), rates).value is None


def test_override_supplies_a_missing_rate(tmp_path: Path) -> None:
    inputs = load_inputs(load_pack())
    target = current_target(inputs, "rate", closing_key("GBP", "SGD")).to_json()
    path = tmp_path / "overrides.json"
    entry = {
        "target": target,
        "decision": "1.7000",
        "reviewer": "Test Reviewer",
        "reason": "test reason",
        "date": "2026-12-05",
    }
    path.write_text(json.dumps({"overrides": [entry]}, indent=2))
    finder = RateFinder(DELIVERED, rate_overrides(load_overrides(path).overrides))

    rate = finder.find(closing_key("GBP", "SGD"))

    assert (rate.value, rate.how) == (Decimal("1.7000"), "override")
    assert [i.rule for i in applied_rate_overrides(finder)] == ["override.applied"]
