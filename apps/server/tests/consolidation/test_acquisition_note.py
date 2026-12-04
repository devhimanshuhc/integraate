from datetime import date
from decimal import Decimal

import pytest

from consolidation.load.acquisition_note import (
    AcquisitionNoteFormatError,
    parse_acquisition_note,
)
from consolidation.model import InputFormatError
from consolidation.pack import load_pack

NOTE_TEXT = load_pack().text("acquisition_note.md")
CONSIDERATION_LINE = (
    "- **Consideration:** INR 690,000,000, paid in cash on completion by Northwind Inc."
)


def test_parses_every_figure_with_its_line() -> None:
    note = parse_acquisition_note(NOTE_TEXT)

    assert note.completion_date == date(2024, 7, 1)
    assert (note.interest.value, note.interest.line) == (Decimal("0.8"), 4)
    assert (note.consideration_inr.value, note.consideration_inr.line) == (690000000, 5)
    assert (note.share_capital.value, note.share_capital.line) == (250000000, 11)
    assert (note.opening_reserves.value, note.opening_reserves.line) == (410000000, 12)
    assert (note.pre_acquisition_profit.value, note.pre_acquisition_profit.line) == (
        18000000,
        13,
    )
    assert (note.net_assets.value, note.net_assets.line) == (678000000, 14)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("INR 690,000,000", "INR 690000000"),
        ("| Equity share capital |", "| Share capital |"),
        ("| **Net assets", "| Goodwill | 1 |\n| **Net assets"),
        ("at the spot rate", "at the average rate"),
        ("| Item | INR |", "| Item | GBP |"),
        ("80% of the equity", "eighty percent of the equity"),
    ],
)
def test_layout_change_raises(old: str, new: str) -> None:
    assert NOTE_TEXT.count(old) == 1

    with pytest.raises(AcquisitionNoteFormatError):
        parse_acquisition_note(NOTE_TEXT.replace(old, new))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("1 July 2024", "1 October 2024"),
        ("1 April to 30 June 2024", "1 April to 30 September 2024"),
        ("surplus at 1 April 2024", "surplus at 1 April 2023"),
        ("by Northwind Inc.", "by Northwind Holdings plc"),
        (
            "  Northwind Inc. recorded the investment in USD",
            "  Acme plc recorded the investment in EUR",
        ),
    ],
    ids=["completion date", "profit period", "reserves date", "payer", "recorder"],
)
def test_value_changes_still_parse(old: str, new: str) -> None:
    assert NOTE_TEXT.count(old) == 1

    note = parse_acquisition_note(NOTE_TEXT.replace(old, new))

    assert note.net_assets.value == 678000000


def test_moved_completion_date_is_read() -> None:
    note = parse_acquisition_note(NOTE_TEXT.replace("1 July 2024", "1 October 2024"))

    assert note.completion_date == date(2024, 10, 1)


def test_duplicated_line_raises() -> None:
    with pytest.raises(AcquisitionNoteFormatError, match="found 2"):
        parse_acquisition_note(NOTE_TEXT + CONSIDERATION_LINE + "\n")


def test_format_error_is_an_input_format_error() -> None:
    assert issubclass(AcquisitionNoteFormatError, InputFormatError)
