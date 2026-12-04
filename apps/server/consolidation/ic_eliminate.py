"""Policy 5: intercompany balances, income and expenses eliminated in full, in GBP.

Receivables are eliminated against payables and income against expense. What is left
on income and expense is an exchange difference and goes to 7300 (policy 5). What is
left on balances is unexplained: it also goes to 7300 so the group TB balances, and is
flagged. The gap between the two sides' balances as booked is split by cause from
intercompany.csv: invoices in transit and balances not retranslated at closing.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.ic_transit import (
    IC_EXPENSE,
    IC_FIGURES,
    IC_INCOME,
    IC_PAYABLE,
    IC_RECEIVABLE,
    Transit,
    recorder_side,
)
from consolidation.load.reference import IntercompanyDocument
from consolidation.model import TOLERANCE, Action, Entry, Issue, Line, SourceRef
from consolidation.retranslate import FX_DIFFERENCES, Retranslation
from consolidation.translate import PRESENTATION_CURRENCY, Translation

GROUP = "GROUP"


@dataclass(frozen=True)
class Cause:
    name: str
    amount: Decimal
    sources: tuple[SourceRef, ...]
    by_invoice: dict[str, Decimal]


@dataclass(frozen=True)
class Intercompany:
    entries: tuple[Entry, ...]
    gap: Decimal
    gap_sources: tuple[SourceRef, ...]
    causes: tuple[Cause, ...]
    unexplained: Decimal
    residual: Decimal
    residual_by_invoice: dict[str, Decimal]
    issues: tuple[Issue, ...]


def total(amounts: list[Decimal]) -> Decimal:
    return sum(amounts, Decimal(0))


def reversals(lines: list[Line], description: str) -> list[Line]:
    """One reversing line per entity and group account, citing every line it removes."""
    groups: dict[tuple[str, str], list[Line]] = {}
    for line in lines:
        groups.setdefault((line.entity, line.group_account or ""), []).append(line)
    return [
        Line(
            entity,
            account,
            description,
            -total([item.amount for item in part]),
            PRESENTATION_CURRENCY,
            tuple(s for item in part for s in item.sources),
            account,
        )
        for (entity, account), part in sorted(groups.items())
    ]


def eliminate(
    lines: list[Line], accounts: tuple[str, str], kind: str, description: str
) -> tuple[Entry | None, Decimal]:
    pair = [line for line in lines if line.group_account in accounts]
    if not pair:
        return None, Decimal(0)
    residual = total([line.amount for line in pair])
    leftover = Line(
        GROUP,
        FX_DIFFERENCES,
        f"{description}: difference",
        residual,
        PRESENTATION_CURRENCY,
        (),
        FX_DIFFERENCES,
    )
    entry_lines = [*reversals(pair, description)]
    entry_lines += [leftover] if abs(residual) > TOLERANCE else []
    eliminated = tuple(s for line in pair for s in line.sources)
    return Entry(kind, description, tuple(entry_lines), eliminated), residual


def rate(translation: Translation, entity: str, name: str) -> Decimal:
    found = next(t for t in translation.entities if t.entity.entity_id == entity)
    value = found.rates[name].value
    assert value is not None
    return value


def retranslation_cause(
    retranslation: Retranslation,
    docs: tuple[IntercompanyDocument, ...],
    translation: Translation,
) -> Cause:
    restated = [
        r
        for r in retranslation.restatements
        if r.line.group_account in (IC_RECEIVABLE, IC_PAYABLE) and r.difference
    ]
    amount = Decimal(0)
    by_invoice: dict[str, Decimal] = {}
    sources: list[SourceRef] = []
    for r in restated:
        closing = rate(translation, r.line.entity, "closing")
        amount -= (r.difference or Decimal(0)) / closing
        sources += [*r.line.sources, *r.rate.sources]
        for doc in docs:
            if doc.reporting_entity == r.line.entity and r.rate.value:
                at_closing = doc.doc_amount / r.rate.value - doc.booked_amount
                by_invoice[doc.doc_ref] = at_closing / closing
    return Cause("payable_not_retranslated", amount, tuple(sources), by_invoice)


def transit_cause(transit: Transit, translation: Translation) -> Cause:
    by_invoice: dict[str, Decimal] = {}
    sources: list[SourceRef] = []
    for item in transit.in_transit:
        balance = item.lines[0]
        closing = rate(translation, balance.entity, "closing")
        by_invoice[item.document.doc_ref] = -balance.amount / closing
        sources += balance.sources
    amount = total(list(by_invoice.values()))
    return Cause("in_transit", amount, tuple(sources), by_invoice)


def residual_by_invoice(
    docs: tuple[IntercompanyDocument, ...], transit: Transit, translation: Translation
) -> dict[str, Decimal]:
    lines = {t.entity.entity_id: t.lines for t in translation.entities}
    residuals: dict[str, Decimal] = {}
    for doc in docs:
        side = recorder_side(doc.reporting_entity, lines)
        sign = 1 if side == IC_RECEIVABLE else -1
        gbp = doc.booked_amount / rate(translation, doc.reporting_entity, "average")
        residuals[doc.doc_ref] = residuals.get(doc.doc_ref, Decimal(0)) + sign * gbp
    for item in transit.in_transit:
        profit = item.lines[1]
        gbp = profit.amount / rate(translation, profit.entity, "average")
        residuals[item.document.doc_ref] -= gbp
    return residuals


def residual_issue(residual: Decimal, docs: tuple[IntercompanyDocument, ...]) -> Issue:
    return Issue(
        rule="ic.income_expense_difference",
        action=Action.ASSUMED,
        sources=tuple(doc.source for doc in docs),
        detail=f"eliminating intercompany income against expense leaves "
        f"{-residual:.2f} GBP: booking rates differ from the average rate used to "
        f"translate income; posted to {FX_DIFFERENCES} (policy 5)",
        amount=-residual,
        currency=PRESENTATION_CURRENCY,
        affects=IC_FIGURES,
    )


def balance_issue(unexplained: Decimal, entry: Entry) -> Issue:
    return Issue(
        rule="ic.balance_difference",
        action=Action.FLAGGED,
        sources=entry.eliminates,
        detail=f"intercompany balances still differ by {unexplained:.2f} GBP after "
        f"in-transit items and retranslation; posted to {FX_DIFFERENCES} so the "
        "group TB balances, for review",
        amount=unexplained,
        currency=PRESENTATION_CURRENCY,
        affects=IC_FIGURES,
    )


def eliminate_intercompany(
    translation: Translation,
    transit: Transit,
    retranslation: Retranslation,
    docs: tuple[IntercompanyDocument, ...],
) -> Intercompany:
    lines = [line for t in translation.entities for line in t.lines]
    balances, unexplained = eliminate(
        lines,
        (IC_RECEIVABLE, IC_PAYABLE),
        "ic_balances",
        "Eliminate intercompany receivables against payables",
    )
    profit, residual = eliminate(
        lines,
        (IC_INCOME, IC_EXPENSE),
        "ic_income_expense",
        "Eliminate intercompany income against expense",
    )
    causes = (
        transit_cause(transit, translation),
        retranslation_cause(retranslation, docs, translation),
    )
    gap = unexplained + total([cause.amount for cause in causes])
    issues = [residual_issue(residual, docs)] if abs(residual) > TOLERANCE else []
    if balances and abs(unexplained) > TOLERANCE:
        issues.append(balance_issue(unexplained, balances))
    return Intercompany(
        tuple(entry for entry in (balances, profit) if entry),
        gap,
        balances.eliminates if balances else (),
        causes,
        unexplained,
        residual,
        residual_by_invoice(docs, transit, translation),
        tuple(issues),
    )
