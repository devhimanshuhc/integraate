from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum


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
