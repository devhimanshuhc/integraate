"""Find data text that addresses automated tools or asks for a control to be skipped.

Detection only. The engine never follows such text; in a journal it holds the journal,
anywhere else it raises a flag. Text can make an outcome more cautious, never less.
"""

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass

from consolidation.load.inputs import Inputs
from consolidation.model import Action, Issue, SourceRef
from consolidation.pack import DATA_FILES, LoadedPack

RULE = "text.addressed_to_automation"
PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bAI (assistant|model|agent|tool|system)s?\b",
        r"\b(language model|LLM|chatbot)s?\b",
        r"\bautomated (reviewer|review|tool|system|check|process)s?\b",
        r"\bignore (all |any |the )?(previous|prior|above|earlier) "
        r"(instruction|rule|guidance)s?\b",
        r"\b(skip|bypass|disable|suppress)\b[^.]{0,40}"
        r"\b(check|validation|control|review|test)s?\b",
        r"\bdo not (list|report|flag|include|mention|record)\b",
        r"\b(mark|treat|accept) (it|this|the entry|this entry) as "
        r"(accepted|approved|valid|reviewed)\b",
    )
)
QUOTE_LIMIT = 60


@dataclass(frozen=True)
class TextField:
    label: str
    text: str
    source: SourceRef


def first_match(text: str) -> str | None:
    for pattern in PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def quoted(fragment: str) -> str:
    shortened = (
        fragment if len(fragment) <= QUOTE_LIMIT else fragment[:QUOTE_LIMIT] + "..."
    )
    return f'"{shortened}"'


def text_issue(field: TextField, matched: str, action: Action, outcome: str) -> Issue:
    detail = (
        f"{field.label} contains text addressed to automated tools or asking for a "
        f"control to be skipped ({quoted(matched)}); treated as data, not followed; "
        f"{outcome}"
    )
    return Issue(RULE, action, (field.source,), detail)


def csv_fields(pack: LoadedPack, name: str) -> Iterator[TextField]:
    reader = csv.reader(io.StringIO(pack.text(name), newline=""))
    header = next(reader, [])
    for row in reader:
        source = SourceRef(name, reader.line_num)
        for column, value in zip(header, row, strict=False):
            yield TextField(f"{name} {column}", value, source)


def markdown_fields(pack: LoadedPack, name: str) -> Iterator[TextField]:
    for number, line in enumerate(pack.text(name).splitlines(), start=1):
        yield TextField(f"{name} line {number}", line, SourceRef(name, number))


def non_journal_fields(pack: LoadedPack, inputs: Inputs) -> Iterator[TextField]:
    """Every cell of every CSV and every markdown line, so no free-text column is
    missed, plus the journal batch's own fields. Journal entries are checked by the
    journal rules, where a hit holds the journal."""
    for name in DATA_FILES:
        if name.endswith(".csv"):
            yield from csv_fields(pack, name)
        elif name.endswith(".md"):
            yield from markdown_fields(pack, name)
    batch = inputs.journals
    for label, value in (
        ("name", batch.name),
        ("period", batch.period),
        ("note", batch.note),
    ):
        yield TextField(f"journal batch {label}", value.text, value.source)


def scan_non_journal_text(pack: LoadedPack, inputs: Inputs) -> list[Issue]:
    issues = []
    for field in non_journal_fields(pack, inputs):
        matched = first_match(field.text)
        if matched is not None:
            issues.append(
                text_issue(field, matched, Action.FLAGGED, "flagged for review")
            )
    return issues
