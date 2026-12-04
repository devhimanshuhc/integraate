"""Policy 3: an entity's foreign-currency monetary balances, retranslated at closing.

A balance-sheet TB line carried in a transaction currency other than its entity's
functional currency is treated as monetary: the TBs carry only bank and intercompany
balances that way. It is restated at the closing rate and the difference goes to group
account 7300, as policy 3 says. With no closing rate the line stays at its booked
amount, nothing goes to 7300, and the issue lists every figure left partly unknown.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

from consolidation.controls import CONTROL_FIGURE_KEYS
from consolidation.figures import figures_touched, ordered
from consolidation.fx import Rate, RateFinder, closing_key
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity
from consolidation.model import TOLERANCE, Action, InputFormatError, Issue, Line

FX_DIFFERENCES = "7300"


@dataclass(frozen=True)
class Restatement:
    line: Line
    rate: Rate
    restated: Decimal | None

    @property
    def difference(self) -> Decimal | None:
        return None if self.restated is None else self.restated - self.line.amount


@dataclass(frozen=True)
class Retranslation:
    restatements: tuple[Restatement, ...]
    lines: tuple[Line, ...]
    issues: tuple[Issue, ...]


def is_foreign_monetary(line: Line, inputs: Inputs) -> bool:
    account = inputs.group_accounts.get(line.group_account or "")
    return (
        line.foreign_currency is not None
        and account is not None
        and (account.statement == "BS")
    )


def balance_figure(currency: str) -> set[str]:
    """The appendix names one figure after a currency: sgd_bank_gbp."""
    key = f"{currency.lower()}_bank_gbp"
    return {key} if key in CONTROL_FIGURE_KEYS else set()


def affected(line: Line, entity: Entity, inputs: Inputs) -> tuple[str, ...]:
    account = inputs.group_accounts[line.group_account or ""]
    fx_account = inputs.group_accounts[FX_DIFFERENCES]
    return ordered(
        figures_touched(account, entity)
        | figures_touched(fx_account, entity)
        | balance_figure(line.foreign_currency or "")
    )


def restate(line: Line, entity: Entity, finder: RateFinder) -> Restatement:
    currency = line.foreign_currency or ""
    rate = finder.find(closing_key(entity.functional_currency, currency))
    if rate.value is None or line.foreign_amount is None:
        return Restatement(line, rate, None)
    return Restatement(line, rate, line.foreign_amount / rate.value)


def adjustment_lines(restatement: Restatement) -> list[Line]:
    line, difference = restatement.line, restatement.difference
    if difference is None or abs(difference) <= TOLERANCE:
        return []
    sources = (*line.sources, *restatement.rate.sources)
    name = f"Policy 3 retranslation of {line.account} {line.name} at closing"
    return [
        replace(line, name=name, amount=difference, sources=sources),
        Line(
            entity=line.entity,
            account=FX_DIFFERENCES,
            name=name,
            amount=-difference,
            currency=line.currency,
            sources=sources,
            group_account=FX_DIFFERENCES,
        ),
    ]


def describe_line(line: Line) -> str:
    return (
        f"{line.entity} {line.account} {line.name}: {line.foreign_currency} "
        f"{line.foreign_amount} carried at {line.amount:.2f} {line.currency}"
    )


def restatement_issue(r: Restatement, entity: Entity, inputs: Inputs) -> Issue | None:
    line, difference = r.line, r.difference
    if line.foreign_amount is None:
        rule, action = "fx.foreign_amount_missing", Action.FLAGGED
        detail = (
            f"{line.entity} {line.account} {line.name}: carried in "
            f"{line.foreign_currency} with no transaction amount, so it cannot be "
            f"retranslated; kept at {line.amount:.2f} {line.currency}"
        )
    elif difference is None:
        rule, action = "fx.rate_missing", Action.ASSUMED
        detail = (
            f"{describe_line(line)}; {r.rate.how}. Kept at the booked amount with no "
            f"retranslation difference in {FX_DIFFERENCES}, whose size and sign are "
            "unknown; the figures listed are partly unknown"
        )
    elif abs(difference) > TOLERANCE:
        rule, action = "fx.retranslated", Action.ASSUMED
        detail = (
            f"{describe_line(line)}; at {r.rate.describe()} {r.rate.value} it is "
            f"{r.restated:.2f}. Difference {difference:.2f} posted to {line.account} "
            f"and {-difference:.2f} to {FX_DIFFERENCES} (policy 3)"
        )
    else:
        return None
    return Issue(
        rule=rule,
        action=action,
        sources=(*line.sources, *r.rate.sources),
        detail=detail,
        amount=difference if difference is not None else line.amount,
        currency=line.currency,
        affects=affected(line, entity, inputs),
    )


def retranslate(
    lines: dict[str, tuple[Line, ...]], inputs: Inputs, finder: RateFinder
) -> Retranslation:
    if FX_DIFFERENCES not in inputs.group_accounts:
        raise InputFormatError(
            f"group_coa.csv: policy 3 needs group account {FX_DIFFERENCES}"
        )
    entities = {e.entity_id: e for e in inputs.entities}
    restatements = [
        restate(line, entities[entity], finder)
        for entity, entity_lines in lines.items()
        for line in entity_lines
        if is_foreign_monetary(line, inputs)
    ]
    issues = [
        restatement_issue(r, entities[r.line.entity], inputs) for r in restatements
    ]
    return Retranslation(
        tuple(restatements),
        tuple(line for r in restatements for line in adjustment_lines(r)),
        tuple(issue for issue in issues if issue is not None),
    )
