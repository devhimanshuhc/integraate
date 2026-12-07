"""Map every trial-balance line to a group account, and check the mapping files.

Rules: mapping.unmapped, mapping.ambiguous, mapping.unknown_group_account (blocked:
the run stops), mapping.name_matches_other_group_account (flagged, file used as given
unless a human override corrects it).
"""

import re
from dataclasses import dataclass, replace
from decimal import Decimal

from consolidation.accounts import AccountResolver
from consolidation.figures import MONETARY_FIGURES, figures_touched, ordered
from consolidation.load.inputs import Inputs
from consolidation.load.overrides import Override
from consolidation.load.reference import Entity, GroupAccount, Mapping
from consolidation.model import Action, Issue, Line

NAME_RULE = "mapping.name_matches_other_group_account"
PROBLEMS = {
    "unmapped": "no row in the entity's mapping file",
    "ambiguous": "more than one row in the entity's mapping file",
    "unknown_group_account": "maps to a code that is not in group_coa.csv",
}


@dataclass(frozen=True)
class MappedTrialBalances:
    lines: dict[str, tuple[Line, ...]]
    issues: tuple[Issue, ...]


def normalized(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower().replace("&", " and ")).strip()


def entities_by_id(inputs: Inputs) -> dict[str, Entity]:
    return {entity.entity_id: entity for entity in inputs.entities}


def map_line(line: Line, resolver: AccountResolver) -> Line | Issue:
    resolution = resolver.resolve(line.entity, line.account)
    if resolution.group_account is None:
        problem = resolution.problem or "unmapped"
        return Issue(
            rule=f"mapping.{problem}",
            action=Action.BLOCKED,
            sources=(*line.sources, *resolution.sources),
            detail=f"{line.entity} {line.account} ({line.name}): {PROBLEMS[problem]}; "
            "the entity cannot net to zero without it, so the run stops and no "
            "statements are written",
            amount=line.amount,
            currency=line.currency,
            affects=MONETARY_FIGURES,
        )
    return replace(
        line,
        group_account=resolution.group_account.code,
        sources=(*line.sources, *resolution.sources),
    )


def map_entity(
    lines: tuple[Line, ...], resolver: AccountResolver
) -> tuple[list[Line], list[Issue]]:
    mapped, issues = [], []
    for line in lines:
        result = map_line(line, resolver)
        if isinstance(result, Issue):
            issues.append(result)
        else:
            mapped.append(result)
    return mapped, issues


def tb_lines_for(inputs: Inputs, entity: str, code: str) -> list[Line]:
    return [line for line in inputs.trial_balances[entity] if line.account == code]


def name_conflict(
    mapping: Mapping, accounts: dict[str, GroupAccount]
) -> GroupAccount | None:
    by_name = {normalized(account.name): account for account in accounts.values()}
    other = by_name.get(normalized(mapping.local_name))
    return other if other is not None and other.code != mapping.group_code else None


def conflict_outcome(override: Override | None) -> tuple[Action, str]:
    if override is None:
        return Action.FLAGGED, "used as given, a human may correct it with an override"
    return Action.ASSUMED, (
        f"corrected to {override.decision} by {override.reviewer}'s override "
        f"({override.source}), see override.applied"
    )


def conflict_issue(
    mapping: Mapping,
    other: GroupAccount,
    inputs: Inputs,
    override: Override | None,
) -> Issue:
    lines = tb_lines_for(inputs, mapping.entity, mapping.local_code)
    used = inputs.group_accounts.get(mapping.group_code)
    entity = entities_by_id(inputs)[mapping.entity]
    touched = figures_touched(other, entity) | (
        figures_touched(used, entity) if used else set()
    )
    action, outcome = conflict_outcome(override)
    return Issue(
        rule=NAME_RULE,
        action=action,
        sources=(
            mapping.source,
            *(s for line in lines for s in line.sources),
            other.source,
        ),
        detail=f'{mapping.entity} {mapping.local_code} "{mapping.local_name}" maps to '
        f"{mapping.group_code} but its name matches group {other.code} "
        f'"{other.name}"; {outcome}',
        amount=sum((line.amount for line in lines), Decimal(0)),
        currency=lines[0].currency if lines else None,
        affects=ordered(touched),
    )


def check_mapping_names(inputs: Inputs, resolver: AccountResolver) -> list[Issue]:
    issues = []
    for entity_mappings in inputs.mappings.values():
        for mapping in entity_mappings:
            other = name_conflict(mapping, inputs.group_accounts)
            override = resolver.overrides.get((mapping.entity, mapping.local_code))
            if other is not None:
                issues.append(conflict_issue(mapping, other, inputs, override))
    return issues


def file_mapping(inputs: Inputs, entity: str, code: str) -> Mapping | None:
    rows = [m for m in inputs.mappings.get(entity, ()) if m.local_code == code]
    return rows[0] if len(rows) == 1 else None


def applied_issue(override: Override, inputs: Inputs) -> Issue:
    entity_id, code = override.target.key
    entity = entities_by_id(inputs)[entity_id]
    new = inputs.group_accounts[override.decision]
    row = file_mapping(inputs, entity_id, code)
    old = inputs.group_accounts.get(row.group_code) if row else None
    lines = tb_lines_for(inputs, entity_id, code)
    was = f"{old.code} {old.name} ({row.source})" if row and old else "no usable row"
    resolves = (
        f"; resolves {NAME_RULE}"
        if row and name_conflict(row, inputs.group_accounts)
        else ""
    )
    touched = figures_touched(new, entity) | (
        figures_touched(old, entity) if old else set()
    )
    return Issue(
        rule="override.applied",
        action=Action.ASSUMED,
        sources=(
            override.source,
            *((row.source,) if row else ()),
            *(s for line in lines for s in line.sources),
        ),
        detail=f"{entity_id} {code} mapped to {new.code} {new.name} instead of {was}, "
        f'per {override.reviewer} on {override.date}: "{override.reason}"{resolves}',
        amount=sum((line.amount for line in lines), Decimal(0)),
        currency=entity.functional_currency,
        affects=ordered(touched),
    )


def map_trial_balances(
    inputs: Inputs, resolver: AccountResolver
) -> MappedTrialBalances:
    lines, issues = {}, []
    for entity, entity_lines in inputs.trial_balances.items():
        mapped, problems = map_entity(entity_lines, resolver)
        lines[entity] = tuple(mapped)
        issues += problems
    issues += check_mapping_names(inputs, resolver)
    return MappedTrialBalances(lines, tuple(issues))


def applied_mapping_overrides(inputs: Inputs, resolver: AccountResolver) -> list[Issue]:
    """Call after everything that resolves accounts has run."""
    used = sorted(resolver.used, key=lambda o: o.source.line or 0)
    return [applied_issue(override, inputs) for override in used]
