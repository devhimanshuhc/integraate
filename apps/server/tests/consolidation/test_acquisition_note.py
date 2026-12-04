from datetime import date
from decimal import Decimal

import pytest

from consolidation.load.acquisition_note import (
    AcquisitionNote,
    AcquisitionNoteFormatError,
    cross_check,
    parse_acquisition_note,
)
from consolidation.load.csv_rows import csv_rows
from consolidation.model import Issue
from consolidation.pack import load_pack

PACK = load_pack()
NOTE_TEXT = PACK.text("acquisition_note.md")
CONSIDERATION_LINE = (
    "- **Consideration:** INR 690,000,000, paid in cash on completion by Northwind Inc."
)


def rows(name: str) -> list[dict[str, str]]:
    return csv_rows(PACK, name)


def check_note(
    note: AcquisitionNote,
    fx: list[dict[str, str]] | None = None,
    tb_us: list[dict[str, str]] | None = None,
) -> list[Issue]:
    return cross_check(
        note,
        rows("tb_in.csv"),
        rows("map_in.csv"),
        rows("in_pl_monthly.csv"),
        rows("tb_us.csv") if tb_us is None else tb_us,
        rows("fx_rates.csv") if fx is None else fx,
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


def test_duplicated_line_raises() -> None:
    with pytest.raises(AcquisitionNoteFormatError, match="found 2"):
        parse_acquisition_note(NOTE_TEXT + CONSIDERATION_LINE + "\n")


def test_delivered_note_agrees_with_every_other_input() -> None:
    assert check_note(parse_acquisition_note(NOTE_TEXT)) == []


def test_profit_change_flags_total_and_monthly_ledger() -> None:
    note = parse_acquisition_note(NOTE_TEXT.replace("| 18,000,000 |", "| 18,000,001 |"))

    issues = check_note(note)

    assert [(i.rule, i.sources[0].line, i.amount) for i in issues] == [
        ("note.total", 14, -1),
        ("note.vs_in_pl_monthly", 13, 1),
    ]
    monthly_lines = [s.line for s in issues[1].sources if s.file == "in_pl_monthly.csv"]
    assert len(monthly_lines) == 24


def test_missing_spot_rate_is_flagged_not_guessed() -> None:
    fx = [row for row in rows("fx_rates.csv") if row["rate_type"] != "spot"]

    issues = check_note(parse_acquisition_note(NOTE_TEXT), fx=fx)

    assert [(i.rule, i.amount) for i in issues] == [("fx.rate_missing", None)]


def test_investment_gap_beyond_tolerance_is_flagged() -> None:
    tb_us = [
        {**row, "debit": "8274373.44"} if row["account_code"] == "1610" else row
        for row in rows("tb_us.csv")
    ]

    issues = check_note(parse_acquisition_note(NOTE_TEXT), tb_us=tb_us)

    assert len(issues) == 1
    assert issues[0].rule == "note.vs_tb_us"
    assert issues[0].amount is not None and -0.014 < issues[0].amount < -0.013
    assert [str(s) for s in issues[0].sources] == [
        "acquisition_note.md:5",
        "tb_us.csv:10",
        "fx_rates.csv:10",
    ]
