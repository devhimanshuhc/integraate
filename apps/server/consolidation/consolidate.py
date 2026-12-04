"""The group trial balance in GBP, each balance with the source rows behind it.

Translated lines, each entity's translation difference and every consolidation entry,
summed by group account.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.load.inputs import Inputs
from consolidation.load.reference import GroupAccount
from consolidation.model import Entry, Line, SourceRef
from consolidation.translate import Translation


@dataclass(frozen=True)
class GroupBalance:
    account: GroupAccount
    amount: Decimal
    sources: tuple[SourceRef, ...]


@dataclass(frozen=True)
class GroupTrialBalance:
    balances: tuple[GroupBalance, ...]
    lines: tuple[Line, ...]
    entries: tuple[Entry, ...]

    def amount(self, code: str) -> Decimal:
        found = [b.amount for b in self.balances if b.account.code == code]
        return found[0] if found else Decimal(0)

    def net(self) -> Decimal:
        return sum((b.amount for b in self.balances), Decimal(0))


def unique(sources: list[SourceRef]) -> tuple[SourceRef, ...]:
    return tuple(dict.fromkeys(sources))


def build_group_tb(
    translation: Translation, entries: tuple[Entry, ...], inputs: Inputs
) -> GroupTrialBalance:
    lines = [
        *(line for t in translation.entities for line in (*t.lines, t.difference)),
        *(line for entry in entries for line in entry.lines),
    ]
    by_account: dict[str, list[Line]] = {}
    for line in lines:
        by_account.setdefault(line.group_account or "", []).append(line)
    balances = tuple(
        GroupBalance(
            inputs.group_accounts[code],
            sum((line.amount for line in group), Decimal(0)),
            unique([s for line in group for s in line.sources]),
        )
        for code, group in sorted(by_account.items())
    )
    return GroupTrialBalance(balances, tuple(lines), entries)
