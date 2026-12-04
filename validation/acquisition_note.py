"""Strict parser for acquisition_note.md and cross-checks of its figures against the other inputs.

Parsing raises AcquisitionNoteFormatError on any layout change. Cross-check mismatches are issues, not errors.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

SOURCE = "acquisition_note.md"
TOLERANCE = Decimal("0.005")
AMOUNT = r"(\d{1,3}(?:,\d{3})*)"

COMPLETION = re.compile(r"- \*\*Completion date:\*\* (\d{1,2} [A-Z][a-z]+ \d{4})")
INTEREST = re.compile(r"- \*\*Interest acquired:\*\* (\d{1,3})% of the equity share capital")
CONSIDERATION = re.compile(rf"- \*\*Consideration:\*\* INR {AMOUNT}, paid in cash on completion by Northwind Inc\.")
SPOT_BASIS = re.compile(r"(  Northwind Inc\. recorded the investment in USD at the spot rate on the completion date\.)")
TABLE_HEADER = ("| Item | INR |", "| --- | --- |")
TABLE_ROWS = {
    "share_capital": re.compile(rf"\| Equity share capital \| {AMOUNT} \|"),
    "opening_reserves": re.compile(rf"\| Reserves and surplus at 1 April 2024 \| {AMOUNT} \|"),
    "pre_acquisition_profit": re.compile(rf"\| Profit for 1 April to 30 June 2024 \| {AMOUNT} \|"),
    "net_assets": re.compile(rf"\| \*\*Net assets at completion\*\* \| \*\*{AMOUNT}\*\* \|"),
}


class AcquisitionNoteFormatError(Exception):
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
    hits = [(m.group(1), n) for n, line in enumerate(lines, start=1) if (m := pattern.fullmatch(line))]
    if len(hits) != 1:
        raise AcquisitionNoteFormatError(f"expected one line matching {pattern.pattern!r}, found {len(hits)}")
    return hits[0]


def table_body_start(lines: list[str]) -> int:
    starts = [n for n in range(len(lines) - 1) if tuple(lines[n : n + 2]) == TABLE_HEADER]
    if len(starts) != 1:
        raise AcquisitionNoteFormatError("expected exactly one '| Item | INR |' table")
    return starts[0] + 2


def parse_table(lines: list[str]) -> dict[str, NoteFigure]:
    start = table_body_start(lines)
    end = start + len(TABLE_ROWS)
    body = lines[start:end]
    if len(body) != len(TABLE_ROWS) or (end < len(lines) and lines[end].startswith("|")):
        raise AcquisitionNoteFormatError(f"net assets table must have exactly {len(TABLE_ROWS)} rows")
    figures = {}
    for offset, (key, pattern) in enumerate(TABLE_ROWS.items()):
        match = pattern.fullmatch(body[offset])
        if match is None:
            raise AcquisitionNoteFormatError(f"table row {offset + 1} does not match {pattern.pattern!r}")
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


def issue(line: int, amount: Decimal | None, currency: str, rule: str, detail: str) -> dict[str, Any]:
    return {
        "file": SOURCE,
        "line": line,
        "amount": None if amount is None else str(amount),
        "currency": currency,
        "action": "flagged",
        "rule": rule,
        "detail": detail,
    }


def check(figure: NoteFigure, other: Decimal, currency: str, rule: str, detail: str) -> list[dict[str, Any]]:
    difference = figure.value - other
    if abs(difference) <= TOLERANCE:
        return []
    return [issue(figure.line, difference, currency, rule, f"{detail}: note {figure.value} vs {other}")]


def signed(row: dict[str, str]) -> Decimal:
    return Decimal(row["amount"]) * (1 if row["dr_cr"] == "Cr" else -1)


def tb_in_balance(tb_in: list[dict[str, str]], code: str) -> Decimal:
    return signed(next(row for row in tb_in if row["ledger_code"] == code))


def pre_acquisition_profit(monthly: list[dict[str, str]], completion: date) -> Decimal:
    cutoff = completion.strftime("%Y-%m")
    return sum((signed(row) for row in monthly if row["month"] < cutoff), Decimal(0))


def spot_usd_inr(fx: list[dict[str, str]], completion: date) -> Decimal | None:
    wanted = ("USD", "INR", "spot", completion.isoformat())
    rates = [r["rate"] for r in fx if (r["base_currency"], r["quote_currency"], r["rate_type"], r["as_of"]) == wanted]
    return Decimal(rates[0]) if len(rates) == 1 else None


def check_investment(note: AcquisitionNote, tb_us: list[dict[str, str]], fx: list[dict[str, str]]) -> list[dict[str, Any]]:
    rate = spot_usd_inr(fx, note.completion_date)
    if rate is None:
        detail = f"no single USD/INR spot rate dated {note.completion_date} in fx_rates.csv; tb_us.csv 1610 not checked"
        return [issue(note.consideration_inr.line, None, "USD", "missing_rate", detail)]
    recorded_usd = Decimal(next(row for row in tb_us if row["account_code"] == "1610")["debit"])
    at_spot = NoteFigure(note.consideration_inr.value / rate, note.consideration_inr.line)
    return check(at_spot, recorded_usd, "USD", "note_vs_tb_us", f"consideration at USD/INR spot {rate} vs tb_us.csv 1610")


def cross_check(
    note: AcquisitionNote,
    tb_in: list[dict[str, str]],
    monthly: list[dict[str, str]],
    tb_us: list[dict[str, str]],
    fx: list[dict[str, str]],
) -> list[dict[str, Any]]:
    table_sum = note.share_capital.value + note.opening_reserves.value + note.pre_acquisition_profit.value
    pre_acquisition = pre_acquisition_profit(monthly, note.completion_date)
    return [
        *check(note.net_assets, table_sum, "INR", "note_total", "net assets vs sum of its rows"),
        *check(note.share_capital, tb_in_balance(tb_in, "IN-SC"), "INR", "note_vs_tb_in", "share capital vs tb_in.csv IN-SC"),
        *check(note.opening_reserves, tb_in_balance(tb_in, "IN-RE"), "INR", "note_vs_tb_in", "reserves vs tb_in.csv IN-RE"),
        *check(
            note.pre_acquisition_profit,
            pre_acquisition,
            "INR",
            "note_vs_in_pl_monthly",
            f"pre-acquisition profit vs in_pl_monthly.csv months before {note.completion_date:%Y-%m}",
        ),
        *check_investment(note, tb_us, fx),
    ]
