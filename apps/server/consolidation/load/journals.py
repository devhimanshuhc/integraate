"""Loader for adjustments.json, with the source line of every field we report on.

json.loads keeps no line numbers, so each entry's id, description, account and memo
lines are found in the raw text. The run halts unless every parsed element is found
exactly once, so line numbers can never drift from the parsed content.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from consolidation.load.fields import parse_decimal, parse_iso_date
from consolidation.load.json_lines import key_lines, one_line, require_keys
from consolidation.model import InputFormatError, SourceRef
from consolidation.pack import LoadedPack

SOURCE = "adjustments.json"
BATCH_KEYS = {"batch", "period", "note", "entries"}
ENTRY_KEYS = {"id", "entity", "date", "description", "prepared_by", "lines"}
LINE_KEYS = {"account", "debit", "credit"}
OPTIONAL_LINE_KEYS = {"memo"}


@dataclass(frozen=True)
class JournalLine:
    account: str
    debit: Decimal
    credit: Decimal
    memo: str | None
    source: SourceRef
    memo_source: SourceRef | None


@dataclass(frozen=True)
class Journal:
    journal_id: str
    entity: str
    date: date
    description: str
    prepared_by: str
    lines: tuple[JournalLine, ...]
    source: SourceRef
    description_source: SourceRef
    content_sha256: str

    @property
    def total(self) -> Decimal:
        """The larger side, so an unbalanced journal still shows all it would move."""
        debits = sum((line.debit for line in self.lines), Decimal(0))
        credits = sum((line.credit for line in self.lines), Decimal(0))
        return max(debits, credits)


@dataclass(frozen=True)
class JournalBatch:
    period: str
    note: str
    note_source: SourceRef
    journals: tuple[Journal, ...]


def content_sha256(entry: dict[str, Any]) -> str:
    canonical = json.dumps(
        entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_amount(
    raw: dict[str, Any], key: str, lines: list[str], start: int, end: int
) -> Decimal:
    line = one_line(lines, key, start, end, SOURCE)
    return parse_decimal(raw[key], f"{SOURCE}:{line} {key}")


def parse_line(
    raw: dict[str, Any], lines: list[str], start: int, end: int
) -> JournalLine:
    account_line = one_line(lines, "account", start, end, SOURCE)
    require_keys(raw, LINE_KEYS, OPTIONAL_LINE_KEYS, f"{SOURCE}:{account_line}")
    memo = raw.get("memo")
    return JournalLine(
        account=raw["account"],
        debit=parse_amount(raw, "debit", lines, start, end),
        credit=parse_amount(raw, "credit", lines, start, end),
        memo=memo,
        source=SourceRef(SOURCE, account_line),
        memo_source=None
        if memo is None
        else SourceRef(SOURCE, one_line(lines, "memo", start, end, SOURCE)),
    )


def line_spans(
    lines: list[str], start: int, end: int, count: int
) -> list[tuple[int, int]]:
    accounts = key_lines(lines, "account", start, end)
    if len(accounts) != count:
        raise InputFormatError(
            f"{SOURCE}: {count} journal lines parsed but {len(accounts)} 'account' "
            f"lines found in lines {start}-{end - 1}"
        )
    bounds = [*accounts, end]
    return [(bounds[i], bounds[i + 1]) for i in range(count)]


def parse_entry(raw: dict[str, Any], lines: list[str], start: int, end: int) -> Journal:
    where = f"{SOURCE}:{start}"
    require_keys(raw, ENTRY_KEYS, set(), where)
    spans = line_spans(lines, start, end, len(raw["lines"]))
    return Journal(
        journal_id=raw["id"],
        entity=raw["entity"],
        date=parse_iso_date(raw["date"], f"{where} date"),
        description=raw["description"],
        prepared_by=raw["prepared_by"],
        lines=tuple(
            parse_line(line, lines, span_start, span_end)
            for line, (span_start, span_end) in zip(raw["lines"], spans, strict=True)
        ),
        source=SourceRef(SOURCE, start),
        description_source=SourceRef(
            SOURCE, one_line(lines, "description", start, end, SOURCE)
        ),
        content_sha256=content_sha256(raw),
    )


def load_journals(pack: LoadedPack) -> JournalBatch:
    text = pack.text(SOURCE)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        where = f"{SOURCE}:{error.lineno}"
        raise InputFormatError(
            f"{where}: not valid JSON ({error.msg}, column {error.colno})"
        ) from error
    require_keys(data, BATCH_KEYS, set(), SOURCE)
    lines = text.splitlines()
    entries = data["entries"]
    starts = key_lines(lines, "id", 1, len(lines) + 1)
    if len(starts) != len(entries):
        raise InputFormatError(
            f"{SOURCE}: {len(entries)} entries parsed, {len(starts)} 'id' lines found"
        )
    ends = [*starts[1:], len(lines) + 1]
    journals = tuple(
        parse_entry(entry, lines, start, end)
        for entry, start, end in zip(entries, starts, ends, strict=True)
    )
    for journal, start in zip(journals, starts, strict=True):
        if f'"{journal.journal_id}"' not in lines[start - 1]:
            raise InputFormatError(
                f"{SOURCE}:{start}: id line does not match parsed id"
            )
    return JournalBatch(
        period=data["period"],
        note=data["note"],
        note_source=SourceRef(
            SOURCE,
            one_line(lines, "note", 1, starts[0] if starts else len(lines) + 1, SOURCE),
        ),
        journals=journals,
    )
