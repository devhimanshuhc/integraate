"""Resolve an entity's local account code to a group account.

Entities with a map_<id>.csv resolve through it; entities without one report in group
codes. A mapping override, when present, wins over the file and is recorded as used.
"""

from dataclasses import dataclass, field

from consolidation.load.inputs import Inputs
from consolidation.load.overrides import Override
from consolidation.load.reference import GroupAccount
from consolidation.model import InputFormatError, SourceRef


@dataclass(frozen=True)
class Resolution:
    group_account: GroupAccount | None
    sources: tuple[SourceRef, ...]
    problem: str | None = None
    override: Override | None = None


@dataclass
class AccountResolver:
    inputs: Inputs
    overrides: dict[tuple[str, str], Override]
    used: set[Override] = field(default_factory=set)

    def mapping_rows(self, entity: str, code: str) -> list[SourceRef]:
        rows = self.inputs.mappings.get(entity, ())
        return [m.source for m in rows if m.local_code == code]

    def by_group_code(self, code: str, sources: tuple[SourceRef, ...]) -> Resolution:
        account = self.inputs.group_accounts.get(code)
        if account is None:
            return Resolution(None, sources, "unknown_group_account")
        return Resolution(account, (*sources, account.source))

    def overridden(self, override: Override, entity: str, code: str) -> Resolution:
        account = self.inputs.group_accounts.get(override.decision)
        if account is None:
            raise InputFormatError(
                f"{override.source}: override maps {entity} {code} to "
                f"{override.decision}, which is not in group_coa.csv"
            )
        self.used.add(override)
        sources = (override.source, *self.mapping_rows(entity, code), account.source)
        return Resolution(account, sources, None, override)

    def resolve(self, entity: str, code: str) -> Resolution:
        override = self.overrides.get((entity, code))
        if override is not None:
            return self.overridden(override, entity, code)
        if entity not in self.inputs.mappings:
            return self.by_group_code(code, ())
        rows = [m for m in self.inputs.mappings[entity] if m.local_code == code]
        if not rows:
            return Resolution(None, (), "unmapped")
        if len(rows) > 1:
            return Resolution(None, tuple(m.source for m in rows), "ambiguous")
        return self.by_group_code(rows[0].group_code, (rows[0].source,))


def mapping_overrides(
    overrides: tuple[Override, ...],
) -> dict[tuple[str, str], Override]:
    return {
        (o.target.key[0], o.target.key[1]): o
        for o in overrides
        if o.target.kind == "mapping"
    }
