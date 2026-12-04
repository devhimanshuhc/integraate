"""Strict parser for acquisition_note.md. Any layout change raises; nothing is guessed.

The cross-checks against other inputs live in consolidation/acquisition_checks.py.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from consolidation.model import InputFormatError

SOURCE = "acquisition_note.md"
AMOUNT = r"(\d{1,3}(?:,\d{3})*)"

COMPLETION = re.compile(r"- \*\*Completion date:\*\* (\d{1,2} [A-Z][a-z]+ \d{4})")
INTEREST = re.compile(
    r"- \*\*Interest acquired:\*\* (\d{1,3})% of the equity share capital"
)
CONSIDERATION = re.compile(
    rf"- \*\*Consideration:\*\* INR {AMOUNT}, "
    r"paid in cash on completion by Northwind Inc\."
)
SPOT_BASIS = re.compile(
    r"(  Northwind Inc\. recorded the investment in USD "
    r"at the spot rate on the completion date\.)"
)
TABLE_HEADER = ("| Item | INR |", "| --- | --- |")
TABLE_ROWS = {
    "share_capital": re.compile(rf"\| Equity share capital \| {AMOUNT} \|"),
    "opening_reserves": re.compile(
        rf"\| Reserves and surplus at 1 April 2024 \| {AMOUNT} \|"
    ),
    "pre_acquisition_profit": re.compile(
        rf"\| Profit for 1 April to 30 June 2024 \| {AMOUNT} \|"
    ),
    "net_assets": re.compile(
        rf"\| \*\*Net assets at completion\*\* \| \*\*{AMOUNT}\*\* \|"
    ),
}


class AcquisitionNoteFormatError(InputFormatError):
    pass


@dataclass(frozen=True)
class NoteFigure:
    value: Decimal
    line: int


@dataclass(frozen=True)
class AcquisitionNote:
    completion_date: date
    interest: NoteFigure
    consideration_inr: NoteFigure
    share_capital: NoteFigure
    opening_reserves: NoteFigure
    pre_acquisition_profit: NoteFigure
    net_assets: NoteFigure


def to_decimal(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def match_once(lines: list[str], pattern: re.Pattern[str]) -> tuple[str, int]:
    hits = [
        (match.group(1), number)
        for number, line in enumerate(lines, start=1)
        if (match := pattern.fullmatch(line))
    ]
    if len(hits) != 1:
        raise AcquisitionNoteFormatError(
            f"expected one line matching {pattern.pattern!r}, found {len(hits)}"
        )
    return hits[0]


def table_body_start(lines: list[str]) -> int:
    starts = [
        n for n in range(len(lines) - 1) if tuple(lines[n : n + 2]) == TABLE_HEADER
    ]
    if len(starts) != 1:
        raise AcquisitionNoteFormatError("expected exactly one '| Item | INR |' table")
    return starts[0] + 2


def parse_table(lines: list[str]) -> dict[str, NoteFigure]:
    start = table_body_start(lines)
    end = start + len(TABLE_ROWS)
    body = lines[start:end]
    if len(body) != len(TABLE_ROWS) or (
        end < len(lines) and lines[end].startswith("|")
    ):
        raise AcquisitionNoteFormatError(
            f"net assets table must have exactly {len(TABLE_ROWS)} rows"
        )
    figures = {}
    for offset, (key, pattern) in enumerate(TABLE_ROWS.items()):
        match = pattern.fullmatch(body[offset])
        if match is None:
            raise AcquisitionNoteFormatError(
                f"table row {offset + 1} does not match {pattern.pattern!r}"
            )
        figures[key] = NoteFigure(to_decimal(match.group(1)), start + offset + 1)
    return figures


def parse_acquisition_note(text: str) -> AcquisitionNote:
    lines = text.splitlines()
    completion, _ = match_once(lines, COMPLETION)
    interest, interest_line = match_once(lines, INTEREST)
    consideration, consideration_line = match_once(lines, CONSIDERATION)
    match_once(lines, SPOT_BASIS)
    return AcquisitionNote(
        completion_date=datetime.strptime(completion, "%d %B %Y").date(),
        interest=NoteFigure(Decimal(interest) / 100, interest_line),
        consideration_inr=NoteFigure(to_decimal(consideration), consideration_line),
        **parse_table(lines),
    )
