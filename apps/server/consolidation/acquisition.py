"""Goodwill and non-controlling interest at acquisition (policy 4).

Held in the acquired entity's functional currency. Ownership comes from entities.csv;
the note's interest acquired is only cross-checked (acquisition_checks.py).
Consideration and net assets at completion come from the note, whose rows are
cross-checked against the TBs, the monthly P&L and the parent's recorded investment.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.acquisition_checks import acquired_entity
from consolidation.load.acquisition_note import SOURCE, AcquisitionNote, NoteFigure
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity
from consolidation.model import Action, Issue, SourceRef

AFFECTS = (
    "profit_nci",
    "nci_closing",
    "goodwill_closing",
    "total_assets",
    "total_equity",
)


@dataclass(frozen=True)
class Amount:
    value: Decimal
    sources: tuple[SourceRef, ...]


@dataclass(frozen=True)
class Acquisition:
    entity: Entity
    ownership: Amount
    consideration: Amount
    net_assets: Amount
    goodwill: Amount
    nci: Amount


def from_note(figure: NoteFigure) -> Amount:
    return Amount(figure.value, (SourceRef(SOURCE, figure.line),))


def not_accounted(detail: str, sources: tuple[SourceRef, ...]) -> Issue:
    return Issue(
        rule="acquisition.not_accounted",
        action=Action.BLOCKED,
        sources=sources,
        detail=f"{detail}; goodwill and NCI at acquisition cannot be determined",
        affects=AFFECTS,
    )


def account_for(
    note: AcquisitionNote, inputs: Inputs
) -> tuple[Acquisition | None, list[Issue]]:
    entity = acquired_entity(inputs, note)
    note_line = (SourceRef(SOURCE, note.consideration_inr.line),)
    if entity is None:
        detail = f"no single entity in entities.csv acquired on {note.completion_date}"
        return None, [not_accounted(detail, note_line)]
    if entity.ownership is None:
        detail = f"{entity.entity_id} has no ownership_pct in entities.csv"
        return None, [not_accounted(detail, (entity.source,))]
    ownership = Amount(entity.ownership, (entity.source,))
    consideration = from_note(note.consideration_inr)
    net_assets = from_note(note.net_assets)
    group_share = ownership.value * net_assets.value
    goodwill = Amount(
        consideration.value - group_share,
        (*consideration.sources, *ownership.sources, *net_assets.sources),
    )
    nci = Amount(
        (1 - ownership.value) * net_assets.value,
        (*ownership.sources, *net_assets.sources),
    )
    issues = [] if goodwill.value >= 0 else [bargain_purchase(entity, goodwill)]
    return (
        Acquisition(entity, ownership, consideration, net_assets, goodwill, nci),
        issues,
    )


def bargain_purchase(entity: Entity, goodwill: Amount) -> Issue:
    return Issue(
        rule="acquisition.bargain_purchase",
        action=Action.FLAGGED,
        sources=goodwill.sources,
        detail=f"{entity.entity_id}: consideration is below the group's share of net "
        "assets, so goodwill is negative; reported as computed for review",
        amount=goodwill.value,
        currency=entity.functional_currency,
        affects=AFFECTS,
    )
