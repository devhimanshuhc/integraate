"""The reporting period, each entity's window inside it, and months named in text."""

import re
from datetime import date

from consolidation.load.reference import Entity

REPORTING_START = date(2024, 1, 1)
REPORTING_END = date(2024, 12, 31)

MONTH_NAMES = (
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
)
# Capitalised only, so the word "may" in a sentence is not read as the month May.
MONTH_WORD = re.compile(rf"\b({'|'.join(name.title() for name in MONTH_NAMES)})\b")
QUARTER_WORD = re.compile(r"\bQ([1-4])\b")


def entity_window(entity: Entity) -> tuple[date, date]:
    """The days in the reporting period on which the entity was part of the group."""
    acquired = entity.acquisition_date
    start = acquired if acquired and acquired > REPORTING_START else REPORTING_START
    return start, REPORTING_END


def month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def quarter_months(quarter: int, first_month: int, on: date) -> set[str]:
    """Months of quarter n of the year that starts in first_month and contains `on`."""
    start_year = on.year if on.month >= first_month else on.year - 1
    months = set()
    for offset in range(3 * (quarter - 1), 3 * quarter):
        month_index = first_month - 1 + offset
        months.add(month_key(start_year + month_index // 12, month_index % 12 + 1))
    return months


def months_named(text: str, entity: Entity, on: date) -> set[str]:
    """Months a description names, read in the reporting year.

    A quarter is ambiguous between the calendar year and the entity's fiscal year, so
    both readings are returned; a rule that fires on either is the cautious choice.
    """
    months = {
        month_key(REPORTING_END.year, MONTH_NAMES.index(word.lower()) + 1)
        for word in MONTH_WORD.findall(text)
    }
    for quarter in QUARTER_WORD.findall(text):
        months |= quarter_months(int(quarter), 1, on)
        months |= quarter_months(int(quarter), entity.fiscal_year_start_month, on)
    return months
