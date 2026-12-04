"""Strict parser for acquisition_note.md and cross-checks of its figures.

Parsing raises AcquisitionNoteFormatError on any layout change. Cross-check
mismatches become issues, never errors.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from consolidation.load.csv_rows import row_source
from consolidation.model import Action, Issue, SourceRef

SOURCE = "acquisition_note.md"
TOLERANCE = Decimal("0.005")
AFFECTS = ("goodwill_closing", "nci_closing")
GROUP_SHARE_CAPITAL = "3100"
GROUP_RETAINED_EARNINGS = "3200"
GROUP_INVESTMENT_IN_INDIA = "1610"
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


class AcquisitionNoteFormatError(Exception):
    pass


@dataclass(frozen=True)
class NoteFigure:
    value: Decimal
    line: int


@dataclass(frozen=True)
class Evidence:
    value: Decimal
    sources: tuple[SourceRef, ...]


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


def check(
    figure: NoteFigure, evidence: Evidence, currency: str, rule: str, label: str
) -> list[Issue]:
    difference = figure.value - evidence.value
    if abs(difference) <= TOLERANCE:
        return []
    issue = Issue(
        rule=rule,
        action=Action.FLAGGED,
        sources=(SourceRef(SOURCE, figure.line), *evidence.sources),
        detail=f"{label}: note {figure.value} vs {evidence.value}",
        amount=difference,
        currency=currency,
        affects=AFFECTS,
    )
    return [issue]


def signed(row: dict[str, str]) -> Decimal:
    return Decimal(row["amount"]) * (1 if row["dr_cr"] == "Cr" else -1)


def table_sum(note: AcquisitionNote) -> Evidence:
    parts = (note.share_capital, note.opening_reserves, note.pre_acquisition_profit)
    total = sum((part.value for part in parts), Decimal(0))
    return Evidence(total, tuple(SourceRef(SOURCE, part.line) for part in parts))


def tb_in_balance(
    tb_in: list[dict[str, str]], map_in: list[dict[str, str]], group_code: str
) -> Evidence:
    local_codes = {
        row["local_code"] for row in map_in if row["group_code"] == group_code
    }
    rows = [row for row in tb_in if row["ledger_code"] in local_codes]
    total = sum((signed(row) for row in rows), Decimal(0))
    return Evidence(total, tuple(row_source("tb_in.csv", row) for row in rows))


def pre_acquisition_profit(monthly: list[dict[str, str]], completion: date) -> Evidence:
    cutoff = completion.strftime("%Y-%m")
    rows = [row for row in monthly if row["month"] < cutoff]
    total = sum((signed(row) for row in rows), Decimal(0))
    return Evidence(total, tuple(row_source("in_pl_monthly.csv", row) for row in rows))


def spot_usd_inr(fx: list[dict[str, str]], completion: date) -> dict[str, str] | None:
    wanted = ("USD", "INR", "spot", completion.isoformat())
    rows = [
        row
        for row in fx
        if (row["base_currency"], row["quote_currency"], row["rate_type"], row["as_of"])
        == wanted
    ]
    return rows[0] if len(rows) == 1 else None


def check_investment(
    note: AcquisitionNote, tb_us: list[dict[str, str]], fx: list[dict[str, str]]
) -> list[Issue]:
    rate_row = spot_usd_inr(fx, note.completion_date)
    if rate_row is None:
        detail = (
            f"no single USD/INR spot rate dated {note.completion_date} in "
            "fx_rates.csv; tb_us.csv 1610 not checked"
        )
        missing = Issue(
            rule="fx.rate_missing",
            action=Action.FLAGGED,
            sources=(SourceRef(SOURCE, note.consideration_inr.line),),
            detail=detail,
            currency="USD",
            affects=AFFECTS,
        )
        return [missing]
    rate = Decimal(rate_row["rate"])
    investment = next(
        row for row in tb_us if row["account_code"] == GROUP_INVESTMENT_IN_INDIA
    )
    recorded = Evidence(
        Decimal(investment["debit"]),
        (row_source("tb_us.csv", investment), row_source("fx_rates.csv", rate_row)),
    )
    at_spot = NoteFigure(
        note.consideration_inr.value / rate, note.consideration_inr.line
    )
    account = investment["account_code"]
    label = f"consideration at USD/INR spot {rate} vs tb_us.csv {account}"
    return check(at_spot, recorded, "USD", "note.vs_tb_us", label)


def cross_check(
    note: AcquisitionNote,
    tb_in: list[dict[str, str]],
    map_in: list[dict[str, str]],
    monthly: list[dict[str, str]],
    tb_us: list[dict[str, str]],
    fx: list[dict[str, str]],
) -> list[Issue]:
    months_label = f"in_pl_monthly.csv months before {note.completion_date:%Y-%m}"
    return [
        *check(note.net_assets, table_sum(note), "INR", "note.total", "net assets"),
        *check(
            note.share_capital,
            tb_in_balance(tb_in, map_in, GROUP_SHARE_CAPITAL),
            "INR",
            "note.vs_tb_in",
            "share capital vs tb_in.csv rows mapped to 3100",
        ),
        *check(
            note.opening_reserves,
            tb_in_balance(tb_in, map_in, GROUP_RETAINED_EARNINGS),
            "INR",
            "note.vs_tb_in",
            "opening reserves vs tb_in.csv rows mapped to 3200",
        ),
        *check(
            note.pre_acquisition_profit,
            pre_acquisition_profit(monthly, note.completion_date),
            "INR",
            "note.vs_in_pl_monthly",
            f"pre-acquisition profit vs {months_label}",
        ),
        *check_investment(note, tb_us, fx),
    ]
