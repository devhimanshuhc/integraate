"""General rules for manual journals. None names a journal id or an account code.

Each rule returns hits; a hit rejects or holds the journal. The balance-sign rule
needs a replay of earlier journals and lives in journal_decisions.py.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from consolidation.accounts import AccountResolver
from consolidation.load.inputs import Inputs
from consolidation.load.journals import Journal
from consolidation.load.reference import Entity
from consolidation.model import TOLERANCE, SourceRef
from consolidation.period import entity_window, months_named
from consolidation.text_guard import RULE as TEXT_RULE
from consolidation.text_guard import first_match, quoted

REJECT, HOLD = "reject", "hold"


@dataclass(frozen=True)
class RuleHit:
    rule: str
    outcome: str
    sources: tuple[SourceRef, ...]
    detail: str


@dataclass(frozen=True)
class JournalContext:
    inputs: Inputs
    resolver: AccountResolver
    entities: dict[str, Entity]


def total(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0))


def unbalanced(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    debits = total([line.debit for line in journal.lines])
    credits = total([line.credit for line in journal.lines])
    if abs(debits - credits) <= TOLERANCE:
        return []
    sources = (journal.source, *(line.source for line in journal.lines))
    detail = (
        f"debits {debits} vs credits {credits}: out of balance by {debits - credits}"
    )
    return [RuleHit("journal.unbalanced", REJECT, sources, detail)]


def unknown_entity(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    if journal.entity in ctx.entities:
        return []
    detail = f"entity {journal.entity!r} is not in entities.csv"
    return [RuleHit("journal.unknown_entity", HOLD, (journal.source,), detail)]


def outside_period(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    entity = ctx.entities.get(journal.entity)
    if entity is None:
        return []
    start, end = entity_window(entity)
    if start <= journal.date <= end:
        return []
    detail = (
        f"dated {journal.date}, outside {entity.entity_id}'s in-group window "
        f"{start} to {end}"
    )
    return [RuleHit("journal.outside_period", REJECT, (journal.source,), detail)]


def text_fields(journal: Journal) -> list[tuple[str, str, SourceRef]]:
    fields = [
        ("description", journal.description, journal.description_source),
        ("prepared_by", journal.prepared_by, journal.prepared_by_source),
    ]
    for line in journal.lines:
        if line.memo is not None and line.memo_source is not None:
            fields.append((f"memo on {line.account}", line.memo, line.memo_source))
    return fields


def addressed_to_automation(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    hits = []
    for label, text, source in text_fields(journal):
        matched = first_match(text)
        if matched is None:
            continue
        detail = (
            f"{label} contains text addressed to automated tools or asking for a "
            f"control to be skipped ({quoted(matched)}); treated as data, not followed"
        )
        hits.append(RuleHit(TEXT_RULE, HOLD, (source, journal.source), detail))
    return hits


def unknown_accounts(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    if journal.entity not in ctx.entities:
        return []
    hits = []
    for line in journal.lines:
        resolution = ctx.resolver.resolve(journal.entity, line.account)
        if resolution.group_account is None:
            detail = (
                f"account {line.account!r} cannot be mapped for {journal.entity} "
                f"({resolution.problem}); no mapping is invented"
            )
            sources = (line.source, journal.source, *resolution.sources)
            hits.append(RuleHit("journal.account_unknown", HOLD, sources, detail))
    return hits


def booked_months(
    ctx: JournalContext, entity: str, account: str
) -> dict[str, list[SourceRef]]:
    booked: dict[str, list[SourceRef]] = {}
    for row in ctx.inputs.monthly_pl.get(entity, ()):
        if row.account == account and abs(row.amount) > TOLERANCE:
            booked.setdefault(row.month, []).append(row.source)
    return booked


def period_already_booked(journal: Journal, ctx: JournalContext) -> list[RuleHit]:
    entity = ctx.entities.get(journal.entity)
    if entity is None or journal.entity not in ctx.inputs.monthly_pl:
        return []
    named = months_named(journal.description, entity, journal.date)
    hits = []
    for line in journal.lines:
        account = ctx.resolver.resolve(journal.entity, line.account).group_account
        if not named or account is None or account.statement != "PL":
            continue
        booked = booked_months(ctx, journal.entity, line.account)
        overlap = sorted(month for month in named if month in booked)
        if not overlap:
            continue
        sources = (
            journal.description_source,
            line.source,
            *(s for m in overlap for s in booked[m]),
        )
        detail = (
            f"description names {', '.join(sorted(named))}; "
            f"{journal.entity} monthly P&L already books {line.account} in "
            f"{', '.join(overlap)}: possible double count. It may instead be a "
            "legitimate accrual for an invoice not yet received; a reviewer can "
            "release it with a journal override (target block: uv run --directory "
            f"apps/server python -m consolidation.load.overrides journal "
            f"{journal.journal_id})"
        )
        hits.append(RuleHit("journal.period_already_booked", HOLD, sources, detail))
    return hits


Rule = Callable[[Journal, JournalContext], list[RuleHit]]
RULES: tuple[Rule, ...] = (
    unbalanced,
    unknown_entity,
    outside_period,
    addressed_to_automation,
    unknown_accounts,
    period_already_booked,
)


# A later journal whose amounts are all within this share of an earlier one's, on the
# same entity, date and accounts, is held as a possible duplicate (build-plan decision).
NEAR_DUPLICATE_SHARE = Decimal("0.01")


def line_set(journal: Journal) -> list[tuple[str, Decimal, Decimal]]:
    return sorted((line.account, line.debit, line.credit) for line in journal.lines)


def close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= NEAR_DUPLICATE_SHARE * max(abs(a), abs(b))


def near_copy(journal: Journal, earlier: Journal) -> bool:
    if (journal.entity, journal.date) != (earlier.entity, earlier.date):
        return False
    lines, earlier_lines = line_set(journal), line_set(earlier)
    if [line[0] for line in lines] != [line[0] for line in earlier_lines]:
        return False
    return all(
        close(a[1], b[1]) and close(a[2], b[2])
        for a, b in zip(lines, earlier_lines, strict=True)
    )


def duplicate_hit(journal: Journal, original: Journal) -> RuleHit:
    exact = line_set(journal) == line_set(original)
    rule, match = (
        ("journal.duplicate", "the same lines")
        if exact
        else (
            "journal.possible_duplicate",
            f"amounts within {NEAR_DUPLICATE_SHARE:%} on the same accounts",
        )
    )
    detail = (
        f"same entity and date as {original.journal_id} ({original.source}) with "
        f"{match}; {original.journal_id} comes first in the file and is the one "
        "considered for posting"
    )
    return RuleHit(rule, HOLD, (journal.source, original.source), detail)


def duplicates(journals: tuple[Journal, ...]) -> dict[str, RuleHit]:
    """Later exact or near copies of an earlier journal are held; exact matches win."""
    hits = {}
    for index, journal in enumerate(journals):
        matches = [e for e in journals[:index] if near_copy(journal, e)]
        exact = [e for e in matches if line_set(e) == line_set(journal)]
        if matches:
            hits[journal.journal_id] = duplicate_hit(journal, (exact or matches)[0])
    return hits
