"""Strict field parsers shared by every loader. Anything unexpected halts the run."""

import re
from datetime import date
from decimal import Decimal

from consolidation.model import InputFormatError

PLAIN_DECIMAL = re.compile(r"-?\d+(?:\.\d+)?")
MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


def parse_decimal(text: object, where: str) -> Decimal:
    if not isinstance(text, str):
        raise InputFormatError(
            f'{where}: {text!r} must be a decimal written as text, e.g. "85000.00"'
        )
    if not PLAIN_DECIMAL.fullmatch(text):
        raise InputFormatError(f"{where}: {text!r} is not a plain decimal number")
    return Decimal(text)


def parse_optional_decimal(text: str, where: str) -> Decimal | None:
    return None if text == "" else parse_decimal(text, where)


def parse_month(text: str, where: str) -> str:
    if not MONTH.fullmatch(text):
        raise InputFormatError(f"{where}: {text!r} is not a month written YYYY-MM")
    return text


def parse_iso_date(text: str, where: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise InputFormatError(f"{where}: {text!r} is not an ISO date") from error


def parse_choice(text: str, allowed: tuple[str, ...], where: str) -> str:
    if text not in allowed:
        raise InputFormatError(f"{where}: {text!r} is not one of {allowed}")
    return text


def signed_by_flag(amount: Decimal, flag: str, where: str) -> Decimal:
    """Debit positive, credit negative, from an unsigned amount and a Dr/Cr flag."""
    side = parse_choice(flag, ("Dr", "Cr"), where)
    return amount if side == "Dr" else -amount
