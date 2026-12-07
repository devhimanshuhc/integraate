"""Cross-checks of acquisition_note.md against the other inputs.

The acquired entity and the parent come from entities.csv, never from an entity id.
A gap above TOLERANCE is a flagged issue; nothing is corrected.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from consolidation.fx import usable_rates
from consolidation.load.acquisition_note import SOURCE, AcquisitionNote, NoteFigure
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity, FxRate, MonthlyAmount
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef

AFFECTS = ("goodwill_closing", "nci_closing")
OWNERSHIP_FIGURES = (
    "profit_owners",
    "profit_nci",
    "nci_closing",
    "goodwill_closing",
    "translation_reserve_movement",
    "total_assets",
    "total_equity",
)
GROUP_SHARE_CAPITAL = "3100"
GROUP_RETAINED_EARNINGS = "3200"
GROUP_INVESTMENT_IN_INDIA = "1610"


@dataclass(frozen=True)
class Evidence:
    value: Decimal
    sources: tuple[SourceRef, ...]


def note_issue(rule: str, line: int, detail: str) -> Issue:
    return Issue(
        rule=rule,
        action=Action.FLAGGED,
        sources=(SourceRef(SOURCE, line),),
        detail=detail,
        affects=AFFECTS,
    )


def check(
    figure: NoteFigure, evidence: Evidence, currency: str | None, rule: str, label: str
) -> list[Issue]:
    difference = figure.value - evidence.value
    if abs(difference) <= TOLERANCE:
        return []
    issue = Issue(
        rule=rule,
        action=Action.FLAGGED,
        sources=(SourceRef(SOURCE, figure.line), *evidence.sources),
        detail=f"{label}: note {figure.value} vs {evidence.value}",
        amount=difference,
        currency=currency,
        affects=AFFECTS,
    )
    return [issue]


def single(candidates: list[Entity]) -> Entity | None:
    return candidates[0] if len(candidates) == 1 else None


def acquired_entity(inputs: Inputs, note: AcquisitionNote) -> Entity | None:
    return single(
        [e for e in inputs.entities if e.acquisition_date == note.completion_date]
    )


def parent_entity(inputs: Inputs) -> Entity | None:
    return single([e for e in inputs.entities if e.ownership is None])


def lines_mapped_to(inputs: Inputs, entity_id: str, group_code: str) -> list[Line]:
    lines = inputs.trial_balances[entity_id]
    mappings = inputs.mappings.get(entity_id)
    if mappings is None:
        return [line for line in lines if line.account == group_code]
    local_codes = {m.local_code for m in mappings if m.group_code == group_code}
    return [line for line in lines if line.account in local_codes]


def evidence(
    amounts: Iterable[tuple[Decimal, tuple[SourceRef, ...]]], sign: int
) -> Evidence:
    items = list(amounts)
    total = sum((amount for amount, _ in items), Decimal(0))
    return Evidence(sign * total, tuple(s for _, sources in items for s in sources))


def balance(lines: list[Line], sign: int) -> Evidence:
    return evidence(((line.amount, line.sources) for line in lines), sign)


def profit_before(monthly: tuple[MonthlyAmount, ...], completion: date) -> Evidence:
    cutoff = completion.strftime("%Y-%m")
    rows = [m for m in monthly if m.month < cutoff]
    return evidence(((m.amount, (m.source,)) for m in rows), -1)


def spot_rate(inputs: Inputs, base: str, quote: str, on: date) -> FxRate | None:
    rates = [
        r
        for r in usable_rates(inputs.fx_rates)
        if (r.base, r.quote, r.rate_type, r.as_of)
        == (base, quote, "spot", on.isoformat())
    ]
    return rates[0] if len(rates) == 1 else None


def check_investment(
    note: AcquisitionNote, inputs: Inputs, parent: Entity, acquired: Entity
) -> list[Issue]:
    base, quote = parent.functional_currency, acquired.functional_currency
    rate = spot_rate(inputs, base, quote, note.completion_date)
    if rate is None:
        detail = (
            f"no single {base}/{quote} spot rate dated {note.completion_date} in "
            f"fx_rates.csv; investment in {parent.entity_id} trial balance not checked"
        )
        return [note_issue("fx.rate_missing", note.consideration_inr.line, detail)]
    recorded = balance(
        lines_mapped_to(inputs, parent.entity_id, GROUP_INVESTMENT_IN_INDIA), 1
    )
    recorded = Evidence(recorded.value, (*recorded.sources, rate.source))
    at_spot = NoteFigure(
        note.consideration_inr.value / rate.rate, note.consideration_inr.line
    )
    label = f"consideration at {base}/{quote} spot {rate.rate} vs recorded investment"
    return check(at_spot, recorded, base, "note.vs_parent_tb", label)


def ownership_gap_in_points(note: AcquisitionNote, inputs: Inputs) -> Decimal:
    """Note minus entities.csv, in percentage points. Zero when either is missing:
    acquisition.not_accounted already blocks that case."""
    acquired = acquired_entity(inputs, note)
    if acquired is None or acquired.ownership is None:
        return Decimal(0)
    return (note.interest.value - acquired.ownership) * 100


def check_entity_facts(
    note: AcquisitionNote, inputs: Inputs, acquired: Entity
) -> list[Issue]:
    if acquired.ownership is None:
        detail = f"{acquired.entity_id} has no ownership_pct in entities.csv"
        return [note_issue("note.vs_entities", note.interest.line, detail)]
    gap = ownership_gap_in_points(note, inputs)
    if abs(gap) <= TOLERANCE:
        return []
    detail = (
        f"interest acquired: note {note.interest.value} vs entities.csv "
        f"{acquired.ownership}. Neither source is preferred, so the group's share is "
        "unknown: goodwill, NCI and the split of profit between owners and NCI "
        "cannot be determined. No statements are written"
    )
    issue = Issue(
        rule="note.vs_entities",
        action=Action.BLOCKED,
        sources=(SourceRef(SOURCE, note.interest.line), acquired.source),
        detail=detail,
        amount=gap,
        affects=OWNERSHIP_FIGURES,
    )
    return [issue]


def cross_check(note: AcquisitionNote, inputs: Inputs) -> list[Issue]:
    acquired, parent = acquired_entity(inputs, note), parent_entity(inputs)
    if acquired is None or parent is None:
        detail = (
            f"entities.csv needs exactly one parent and one entity acquired on "
            f"{note.completion_date}; note not cross-checked"
        )
        return [note_issue("note.vs_entities", note.consideration_inr.line, detail)]
    acquired_id = acquired.entity_id
    table_rows = (
        note.share_capital,
        note.opening_reserves,
        note.pre_acquisition_profit,
    )
    table_sum = evidence(
        ((r.value, (SourceRef(SOURCE, r.line),)) for r in table_rows), 1
    )
    return [
        *check_entity_facts(note, inputs, acquired),
        *check(
            note.net_assets, table_sum, "INR", "note.total", "net assets vs its rows"
        ),
        *check(
            note.share_capital,
            balance(lines_mapped_to(inputs, acquired_id, GROUP_SHARE_CAPITAL), -1),
            acquired.functional_currency,
            "note.vs_acquiree_tb",
            f"share capital vs {acquired_id} TB (group {GROUP_SHARE_CAPITAL})",
        ),
        *check(
            note.opening_reserves,
            balance(lines_mapped_to(inputs, acquired_id, GROUP_RETAINED_EARNINGS), -1),
            acquired.functional_currency,
            "note.vs_acquiree_tb",
            f"opening reserves vs {acquired_id} TB (group {GROUP_RETAINED_EARNINGS})",
        ),
        *check(
            note.pre_acquisition_profit,
            profit_before(inputs.monthly_pl.get(acquired_id, ()), note.completion_date),
            acquired.functional_currency,
            "note.vs_monthly_pl",
            f"pre-acquisition profit vs {acquired_id} monthly P&L before "
            f"{note.completion_date:%Y-%m}",
        ),
        *check_investment(note, inputs, parent, acquired),
    ]
