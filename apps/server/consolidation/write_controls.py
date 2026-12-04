"""control_figures_hc.json: the 12 appendix figures under their exact keys.

A figure is a number, or {"value": null, "reason": ...} when it cannot be determined
(DECISIONS-log D5). A figure that is only partly unknown stays a number; the issue
that says so lists it in `affects`.
"""

from decimal import Decimal
from typing import Any

from consolidation.controls import require_exact_keys
from consolidation.journal_decisions import count_statuses
from consolidation.pipeline import RunResult
from consolidation.retranslate import FX_DIFFERENCES
from consolidation.translate import PRESENTATION_CURRENCY
from consolidation.write_format import sources_text, with_rounding

BALANCE_FIGURE = "sgd_bank_gbp"


def null(reason: str) -> dict[str, Any]:
    return {"value": None, "reason": reason}


def by_invoice(amounts: dict[str, Decimal]) -> dict[str, Decimal]:
    return dict(sorted(amounts.items()))


def intercompany_difference(result: RunResult) -> dict[str, Any]:
    ic = result.intercompany
    causes = [
        {
            "cause": cause.name,
            "amount": cause.amount,
            "sources": sources_text(cause.sources),
            "by_invoice": by_invoice(cause.by_invoice),
        }
        for cause in ic.causes
    ]
    parts = [cause.amount for cause in ic.causes] + [ic.unexplained]
    residual = with_rounding(
        {
            "total": -ic.residual,
            "posted_to": FX_DIFFERENCES,
            "by_invoice": by_invoice(ic.residual_by_invoice),
        },
        list(ic.residual_by_invoice.values()),
        -ic.residual,
    )
    return with_rounding(
        {
            "currency": PRESENTATION_CURRENCY,
            "total": ic.gap,
            "sources": sources_text(ic.gap_sources),
            "causes": causes,
            "unexplained": ic.unexplained,
            "income_expense_residual": residual,
        },
        parts,
        ic.gap,
    )


def balance_in_gbp(result: RunResult) -> Decimal | dict[str, Any]:
    currency = BALANCE_FIGURE.split("_")[0].upper()
    found = [
        r
        for r in result.retranslation.restatements
        if r.line.foreign_currency == currency
    ]
    if len(found) != 1:
        return null(f"no single {currency} balance in the trial balances")
    restatement = found[0]
    line = restatement.line
    if restatement.restated is None:
        return null(
            f"{restatement.rate.how}. The {line.entity} {line.account} {line.name} "
            f"balance ({currency} {line.foreign_amount}) cannot be translated at the "
            f"closing rate; see issues.json fx.rate_missing ({line.sources[0]})"
        )
    entity = next(
        t for t in result.translation.entities if t.entity.entity_id == line.entity
    )
    closing = entity.rates["closing"].value
    assert closing is not None
    return restatement.restated / closing


def goodwill_closing(result: RunResult) -> Decimal | dict[str, Any]:
    goodwill = result.investments.goodwill
    if goodwill is None:
        return null("goodwill could not be determined; see issues.json acquisition.*")
    return goodwill.closing


def equity_row(result: RunResult, prefix: str) -> Any:
    return next(r for r in result.statements.equity if r.component.startswith(prefix))


def control_figures(result: RunResult) -> dict[str, Any]:
    statements = result.statements
    figures = {
        "group_revenue": statements.revenue,
        "group_profit": statements.profit,
        "profit_owners": statements.profit_owners,
        "profit_nci": statements.profit_nci,
        "nci_closing": equity_row(result, "Non-controlling").closing,
        "goodwill_closing": goodwill_closing(result),
        "translation_reserve_movement": equity_row(result, "Translation").translation,
        "total_assets": statements.total_assets,
        "total_equity": statements.total_equity,
        "intercompany_difference": intercompany_difference(result),
        BALANCE_FIGURE: balance_in_gbp(result),
        "journals": count_statuses(result.journals.decisions),
    }
    require_exact_keys(figures)
    return figures
