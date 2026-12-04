"""Investments in subsidiaries against their equity, in GBP (policies 2 and 4).

Held all year: the parent's and those subsidiaries' equity at the opening rate, and the
parent's investment in them, are replaced by opening group equity from
prior_year_group.csv. Acquired in the year: the subsidiary's equity at completion
(translated at the spot rate) and the parent's investment are eliminated, goodwill is
recognised in the subsidiary's currency at the closing rate (policy 4) and NCI at its
share of net assets at the spot rate. What is left in each entry is translation and goes
to 3300. NCI then takes its share of the subsidiary's translation difference (3300 to
3400). A parent's investment line is found by the subsidiary's legal name in its TB.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.acquisition import Acquisition
from consolidation.figures import MONETARY_FIGURES
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity
from consolidation.model import TOLERANCE, Action, Entry, Issue, Line, SourceRef
from consolidation.period import REPORTING_START
from consolidation.translate import (
    PRESENTATION_CURRENCY,
    TRANSLATION_RESERVE,
    EntityTranslation,
    Translation,
)

GOODWILL = "1700"
NCI = "3400"
GROUP = "GROUP"


@dataclass(frozen=True)
class GoodwillInGbp:
    at_acquisition: Decimal
    closing: Decimal
    translation_difference: Decimal
    sources: tuple[SourceRef, ...]


@dataclass(frozen=True)
class Investments:
    entries: tuple[Entry, ...]
    goodwill: GoodwillInGbp | None
    nci_at_acquisition: Decimal | None
    issues: tuple[Issue, ...]


def line(account: str, name: str, amount: Decimal, sources: tuple) -> Line:
    return Line(GROUP, account, name, amount, PRESENTATION_CURRENCY, sources, account)


def reversed_line(original: Line, name: str) -> Line:
    return Line(
        original.entity,
        original.group_account or "",
        name,
        -original.amount,
        PRESENTATION_CURRENCY,
        original.sources,
        original.group_account,
    )


def balanced(kind: str, description: str, lines: list[Line]) -> Entry:
    rest = -sum((item.amount for item in lines), Decimal(0))
    plug = line(TRANSLATION_RESERVE, f"{description}: translation", rest, ())
    all_lines = [*lines, plug] if abs(rest) > TOLERANCE else lines
    eliminated = tuple(s for item in lines for s in item.sources)
    return Entry(kind, description, tuple(all_lines), eliminated)


def equity_lines(translated: EntityTranslation, inputs: Inputs) -> list[Line]:
    return [
        item
        for item in translated.lines
        if inputs.group_accounts[item.group_account or ""].account_type == "Equity"
    ]


def investment_line(parent: EntityTranslation, sub: Entity) -> Line | None:
    found = [
        item
        for item in parent.lines
        if sub.legal_name.lower() in item.name.lower() and item.amount > 0
    ]
    return found[0] if len(found) == 1 else None


def not_found(sub: Entity, parent: Entity) -> Issue:
    return Issue(
        rule="consolidation.investment_not_found",
        action=Action.BLOCKED,
        sources=(sub.source, parent.source),
        detail=f"no single {parent.entity_id} TB line names {sub.legal_name!r}; the "
        "investment in it is not eliminated",
        affects=MONETARY_FIGURES,
    )


def opening_equity_entry(
    parent: EntityTranslation, subs: list[EntityTranslation], inputs: Inputs
) -> tuple[Entry, list[Issue]]:
    name = "Replace opening equity with prior_year_group.csv"
    lines = [
        reversed_line(item, name)
        for t in (parent, *subs)
        for item in equity_lines(t, inputs)
    ]
    issues = []
    for sub in subs:
        investment = investment_line(parent, sub.entity)
        if investment is None:
            issues.append(not_found(sub.entity, parent.entity))
        else:
            lines.append(reversed_line(investment, name))
    lines += [
        line(row.group_account, name, -row.amount_gbp, (row.source,))
        for row in inputs.prior_year_equity
        if row.amount_gbp
    ]
    return balanced("opening_equity", name, lines), issues


def goodwill_in_gbp(
    acquisition: Acquisition, translated: EntityTranslation
) -> GoodwillInGbp:
    closing, spot = translated.rates["closing"], translated.rates["equity"]
    assert closing.value is not None and spot.value is not None
    value = acquisition.goodwill.value
    return GoodwillInGbp(
        value / spot.value,
        value / closing.value,
        value / closing.value - value / spot.value,
        (*acquisition.goodwill.sources, *closing.sources, *spot.sources),
    )


def acquisition_entry(
    acquisition: Acquisition,
    parent: EntityTranslation,
    sub: EntityTranslation,
    inputs: Inputs,
) -> tuple[Entry | None, GoodwillInGbp, Decimal, list[Issue]]:
    name = f"Eliminate investment in {sub.entity.entity_id} at acquisition"
    goodwill = goodwill_in_gbp(acquisition, sub)
    spot = sub.rates["equity"]
    assert spot.value is not None
    nci = acquisition.nci.value / spot.value
    investment = investment_line(parent, sub.entity)
    if investment is None:
        return None, goodwill, nci, [not_found(sub.entity, parent.entity)]
    lines = [
        *(reversed_line(item, name) for item in equity_lines(sub, inputs)),
        reversed_line(investment, name),
        line(
            GOODWILL,
            f"{name}: goodwill at closing",
            goodwill.closing,
            goodwill.sources,
        ),
        line(
            NCI,
            f"{name}: NCI at acquisition",
            -nci,
            (*acquisition.nci.sources, *spot.sources),
        ),
    ]
    return balanced("acquisition", name, lines), goodwill, nci, []


def nci_translation_entry(sub: EntityTranslation) -> Entry | None:
    ownership = sub.entity.ownership
    if ownership is None or ownership >= 1:
        return None
    share = (1 - ownership) * sub.difference.amount
    name = f"NCI share of {sub.entity.entity_id} translation difference"
    sources = (sub.entity.source, *sub.difference.sources)
    return Entry(
        "nci_translation",
        name,
        (
            line(NCI, name, share, sources),
            line(TRANSLATION_RESERVE, name, -share, sources),
        ),
        sources,
    )


def held_all_year(entity: Entity) -> bool:
    return entity.acquisition_date is None or entity.acquisition_date <= REPORTING_START


def eliminate_investments(
    translation: Translation, acquisition: Acquisition | None, inputs: Inputs
) -> Investments:
    by_id = {t.entity.entity_id: t for t in translation.entities}
    parents = [t for t in translation.entities if t.entity.ownership is None]
    if len(parents) != 1:
        return Investments((), None, None, ())
    parent = parents[0]
    held = [
        t for t in translation.entities if t is not parent and held_all_year(t.entity)
    ]
    entry, issues = opening_equity_entry(parent, held, inputs)
    entries = [entry]
    goodwill, nci = None, None
    acquired = by_id.get(acquisition.entity.entity_id) if acquisition else None
    if acquisition and acquired:
        found, goodwill, nci, more = acquisition_entry(
            acquisition, parent, acquired, inputs
        )
        entries += [found] if found else []
        issues += more
    entries += [
        e
        for t in translation.entities
        if not held_all_year(t.entity) and (e := nci_translation_entry(t))
    ]
    return Investments(tuple(entries), goodwill, nci, tuple(issues))
