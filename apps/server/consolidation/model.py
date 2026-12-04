from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

TOLERANCE = Decimal("0.005")


class InputFormatError(Exception):
    """An input's layout is not what the engine was written for; the run halts."""


@dataclass(frozen=True)
class SourceRef:
    file: str
    line: int | None = None

    def __str__(self) -> str:
        return self.file if self.line is None else f"{self.file}:{self.line}"


class Action(StrEnum):
    BLOCKED = "blocked"
    ASSUMED = "assumed"
    FLAGGED = "flagged"


@dataclass(frozen=True)
class Issue:
    rule: str
    action: Action
    sources: tuple[SourceRef, ...]
    detail: str
    amount: Decimal | None = None
    currency: str | None = None
    affects: tuple[str, ...] = ()

    def sort_key(self) -> tuple[tuple[tuple[str, int], ...], str, str]:
        positions = tuple((source.file, source.line or 0) for source in self.sources)
        return positions, self.rule, self.detail


@dataclass(frozen=True)
class Entry:
    """A consolidation entry in GBP: its lines net to zero; `eliminates` lists the
    source rows of the balances it removes or records."""

    kind: str
    description: str
    lines: tuple["Line", ...]
    eliminates: tuple[SourceRef, ...]


@dataclass(frozen=True)
class Line:
    entity: str
    account: str
    name: str
    amount: Decimal
    currency: str
    sources: tuple[SourceRef, ...]
    group_account: str | None = None
    foreign_amount: Decimal | None = None
    foreign_currency: str | None = None
