"""Intercompany documents: invoices in transit, and booking rates out of line.

An invoice reported by one entity and not by its counterparty is in transit. Policy 5:
the receiving entity records it at the closing rate, mirroring the other side (a
receivable and income on one side become a payable and expense on the other).
"""

import statistics
from dataclasses import dataclass
from decimal import Decimal

from consolidation.fx import RateFinder, closing_key
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity, IntercompanyDocument
from consolidation.model import Action, Issue, Line

IC_RECEIVABLE, IC_PAYABLE = "1250", "2150"
IC_INCOME, IC_EXPENSE = "4200", "6300"
MIRROR = {
    IC_RECEIVABLE: (IC_PAYABLE, IC_EXPENSE),
    IC_PAYABLE: (IC_RECEIVABLE, IC_INCOME),
}
IN_TRANSIT = "In transit"
# A booking rate this far from the median of the same entity's other bookings in the
# same currencies is flagged; the documents carry no daily rates to check against.
OUTLIER_SHARE = Decimal("0.02")
IC_FIGURES = (
    "intercompany_difference",
    "group_profit",
    "profit_owners",
    "total_equity",
)


@dataclass(frozen=True)
class InTransit:
    document: IntercompanyDocument
    receiver: Entity
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Transit:
    in_transit: tuple[InTransit, ...]
    issues: tuple[Issue, ...]


def has_counterpart(
    doc: IntercompanyDocument, docs: tuple[IntercompanyDocument, ...]
) -> bool:
    return any(
        (d.reporting_entity, d.counterparty, d.doc_ref)
        == (doc.counterparty, doc.reporting_entity, doc.doc_ref)
        for d in docs
    )


def recorder_side(entity: str, lines: dict[str, tuple[Line, ...]]) -> str | None:
    accounts = {line.group_account for line in lines.get(entity, ())}
    sides = [code for code in MIRROR if code in accounts]
    return sides[0] if len(sides) == 1 else None


def local_code(inputs: Inputs, entity: str, group_code: str) -> str | None:
    if entity not in inputs.mappings:
        return group_code
    rows = inputs.mappings[entity]
    codes = [m.local_code for m in rows if m.group_code == group_code]
    return codes[0] if len(codes) == 1 else None


def blocked(doc: IntercompanyDocument, reason: str) -> Issue:
    return Issue(
        rule="ic.missing_at_counterparty",
        action=Action.BLOCKED,
        sources=(doc.source,),
        detail=f"{doc.doc_ref} reported by {doc.reporting_entity} only; {reason}; "
        "not recorded in transit",
        amount=doc.doc_amount,
        currency=doc.doc_currency,
        affects=IC_FIGURES,
    )


def mirrored_lines(
    doc: IntercompanyDocument,
    receiver: Entity,
    accounts: list[tuple[str, str]],
    amount: Decimal,
    sources: tuple,
) -> tuple[Line, ...]:
    """Balance then P&L account; a payable is a credit, its expense a debit."""
    (balance_code, balance), (profit_code, profit) = accounts
    signed = -amount if balance == IC_PAYABLE else amount
    name = f"{IN_TRANSIT} {doc.doc_ref} from {doc.reporting_entity} (policy 5)"
    entity, currency = receiver.entity_id, receiver.functional_currency
    return (
        Line(entity, balance_code, name, signed, currency, sources, balance),
        Line(entity, profit_code, name, -signed, currency, sources, profit),
    )


def record_in_transit(
    doc: IntercompanyDocument,
    inputs: Inputs,
    lines: dict[str, tuple[Line, ...]],
    finder: RateFinder,
) -> InTransit | Issue:
    receiver = next(
        (e for e in inputs.entities if e.entity_id == doc.counterparty), None
    )
    side = recorder_side(doc.reporting_entity, lines)
    if receiver is None or side is None:
        return blocked(doc, "the receiving entity or the recording side is unclear")
    groups = MIRROR[side]
    codes = [local_code(inputs, receiver.entity_id, code) for code in groups]
    rate = finder.find(closing_key(receiver.functional_currency, doc.doc_currency))
    if rate.value is None or any(code is None for code in codes):
        return blocked(doc, f"no single account or closing rate ({rate.how})")
    accounts = [(code or "", group) for code, group in zip(codes, groups, strict=True)]
    amount = doc.doc_amount / rate.value
    sources = (doc.source, *rate.sources)
    return InTransit(
        doc, receiver, mirrored_lines(doc, receiver, accounts, amount, sources)
    )


def in_transit_issue(item: InTransit) -> Issue:
    doc, balance = item.document, item.lines[0]
    return Issue(
        rule="ic.missing_at_counterparty",
        action=Action.ASSUMED,
        sources=balance.sources,
        detail=f"{doc.doc_ref} ({doc.doc_date}, {doc.doc_currency} {doc.doc_amount}) "
        f"reported by {doc.reporting_entity} only; recorded by "
        f"{item.receiver.entity_id} in transit at the closing rate as "
        f"{abs(balance.amount):.2f} {balance.currency} (policy 5)",
        amount=balance.amount,
        currency=balance.currency,
        affects=IC_FIGURES,
    )


def outlier_issue(
    doc: IntercompanyDocument, implied: Decimal, median: Decimal
) -> Issue:
    return Issue(
        rule="ic.booking_rate_outlier",
        action=Action.FLAGGED,
        sources=(doc.source,),
        detail=f"{doc.reporting_entity} booked {doc.doc_ref} at an implied "
        f"{implied:.4f} {doc.doc_currency} per {doc.booked_currency}, against a "
        f"median of {median:.4f} for its other bookings; used as booked, and its "
        "effect shows in the intercompany income and expense difference",
        amount=doc.booked_amount,
        currency=doc.booked_currency,
        affects=IC_FIGURES,
    )


def booking_rate_outliers(docs: tuple[IntercompanyDocument, ...]) -> list[Issue]:
    groups: dict[tuple[str, str, str], list[IntercompanyDocument]] = {}
    for doc in docs:
        if doc.booked_currency != doc.doc_currency and doc.booked_amount:
            key = (doc.reporting_entity, doc.doc_currency, doc.booked_currency)
            groups.setdefault(key, []).append(doc)
    issues = []
    for group in groups.values():
        median = statistics.median(d.doc_amount / d.booked_amount for d in group)
        for doc in group:
            implied = doc.doc_amount / doc.booked_amount
            if abs(implied / median - 1) > OUTLIER_SHARE:
                issues.append(outlier_issue(doc, implied, median))
    return issues


def find_in_transit(
    inputs: Inputs, lines: dict[str, tuple[Line, ...]], finder: RateFinder
) -> Transit:
    docs = inputs.intercompany
    found, issues = [], []
    for doc in docs:
        if has_counterpart(doc, docs):
            continue
        result = record_in_transit(doc, inputs, lines, finder)
        if isinstance(result, Issue):
            issues.append(result)
        else:
            found.append(result)
            issues.append(in_transit_issue(result))
    return Transit(tuple(found), (*issues, *booking_rate_outliers(docs)))
