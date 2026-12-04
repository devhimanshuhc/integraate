"""Policy 2: each entity's lines into GBP, with its translation difference to 3300.

Assets and liabilities at the closing rate. Income and expenses at the average for the
period the entity is in the group. Equity at the rate it joined group equity: the
opening rate for an entity held all year (opening group equity itself comes from
prior_year_group.csv), the spot rate on completion for one acquired in the year. What
keeps an entity's translated lines at zero is its translation difference for the year.
A missing rate leaves the entity untranslated, with an issue, never a substitute rate.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

from consolidation.figures import MONETARY_FIGURES
from consolidation.fx import (
    Rate,
    RateFinder,
    RateKey,
    average_key,
    closing_key,
    opening_key,
    spot_key,
)
from consolidation.load.inputs import Inputs
from consolidation.load.reference import Entity
from consolidation.model import Action, Issue, Line
from consolidation.period import REPORTING_START, entity_window

PRESENTATION_CURRENCY = "GBP"
TRANSLATION_RESERVE = "3300"


@dataclass(frozen=True)
class EntityTranslation:
    entity: Entity
    rates: dict[str, Rate]
    lines: tuple[Line, ...]
    difference: Line


@dataclass(frozen=True)
class Translation:
    entities: tuple[EntityTranslation, ...]
    issues: tuple[Issue, ...]


def rate_keys(entity: Entity) -> dict[str, RateKey]:
    currency = entity.functional_currency
    acquired = entity.acquisition_date
    joined_in_year = acquired is not None and acquired > REPORTING_START
    equity = (
        spot_key(PRESENTATION_CURRENCY, currency, acquired)
        if joined_in_year and acquired
        else opening_key(PRESENTATION_CURRENCY, currency)
    )
    return {
        "closing": closing_key(PRESENTATION_CURRENCY, currency),
        "average": average_key(PRESENTATION_CURRENCY, currency, entity_window(entity)),
        "equity": equity,
    }


def rate_for(line: Line, rates: dict[str, Rate], inputs: Inputs) -> Rate:
    account = inputs.group_accounts[line.group_account or ""]
    if account.statement == "PL":
        return rates["average"]
    return rates["equity"] if account.account_type == "Equity" else rates["closing"]


def translated(line: Line, rate: Rate) -> Line:
    assert rate.value is not None
    return replace(
        line,
        amount=line.amount / rate.value,
        currency=PRESENTATION_CURRENCY,
        sources=(*line.sources, *rate.sources),
        foreign_amount=line.amount,
        foreign_currency=line.currency,
    )


def difference_line(entity: Entity, lines: list[Line], rates: dict[str, Rate]) -> Line:
    return Line(
        entity=entity.entity_id,
        account=TRANSLATION_RESERVE,
        name=f"{entity.entity_id} translation difference for the year (policy 2)",
        amount=-sum((line.amount for line in lines), Decimal(0)),
        currency=PRESENTATION_CURRENCY,
        sources=tuple(s for rate in rates.values() for s in rate.sources),
        group_account=TRANSLATION_RESERVE,
    )


def missing_rates_issue(entity: Entity, missing: list[Rate]) -> Issue:
    reasons = "; ".join(rate.how for rate in missing)
    return Issue(
        rule="fx.rate_missing",
        action=Action.BLOCKED,
        sources=(entity.source,),
        detail=f"{entity.entity_id} cannot be translated into "
        f"{PRESENTATION_CURRENCY}: {reasons}. Its lines are left out of the group "
        "figures; no other rate is used",
        currency=entity.functional_currency,
        affects=MONETARY_FIGURES,
    )


def translate_entity(
    entity: Entity, lines: list[Line], inputs: Inputs, finder: RateFinder
) -> EntityTranslation | Issue:
    rates = {name: finder.find(key) for name, key in rate_keys(entity).items()}
    missing = [rate for rate in rates.values() if rate.value is None]
    if missing:
        return missing_rates_issue(entity, missing)
    gbp = [translated(line, rate_for(line, rates, inputs)) for line in lines]
    difference = difference_line(entity, gbp, rates)
    return EntityTranslation(entity, rates, tuple(gbp), difference)


def translate(
    lines: dict[str, list[Line]], inputs: Inputs, finder: RateFinder
) -> Translation:
    done, issues = [], []
    for entity in inputs.entities:
        result = translate_entity(
            entity, lines.get(entity.entity_id, []), inputs, finder
        )
        if isinstance(result, Issue):
            issues.append(result)
        else:
            done.append(result)
    return Translation(tuple(done), tuple(issues))
