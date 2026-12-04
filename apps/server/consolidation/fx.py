"""Exchange rates from fx_rates.csv: which rows can be used, and why others cannot.

A rate of zero or below, or two rows for one base, quote, rate type and as-of date,
makes that rate unusable: it is reported as blocked and treated as missing. One row is
never picked over another.
"""

from collections import Counter

from consolidation.figures import MONETARY_FIGURES
from consolidation.load.reference import FxRate
from consolidation.model import Action, Issue

RateKey = tuple[str, str, str, str]


def rate_key(rate: FxRate) -> RateKey:
    return rate.base, rate.quote, rate.rate_type, rate.as_of


def describe(key: RateKey) -> str:
    base, quote, rate_type, as_of = key
    return f"{base}/{quote} {rate_type} as of {as_of}"


def invalid_issue(rate: FxRate) -> Issue:
    return Issue(
        rule="fx.rate_invalid",
        action=Action.BLOCKED,
        sources=(rate.source,),
        detail=f"{describe(rate_key(rate))} is {rate.rate}; a rate must be above "
        "zero, so it is not used and the rate is treated as missing",
        affects=MONETARY_FIGURES,
    )


def duplicate_issue(key: RateKey, rows: list[FxRate]) -> Issue:
    rates = ", ".join(str(row.rate) for row in rows)
    return Issue(
        rule="fx.rate_duplicate",
        action=Action.BLOCKED,
        sources=tuple(row.source for row in rows),
        detail=f"{describe(key)} has {len(rows)} rows ({rates}); none is used and "
        "the rate is treated as missing",
        affects=MONETARY_FIGURES,
    )


def rate_problems(rates: tuple[FxRate, ...]) -> list[Issue]:
    by_key: dict[RateKey, list[FxRate]] = {}
    for rate in rates:
        by_key.setdefault(rate_key(rate), []).append(rate)
    duplicates = [
        duplicate_issue(key, rows) for key, rows in by_key.items() if len(rows) > 1
    ]
    return [*duplicates, *(invalid_issue(r) for r in rates if r.rate <= 0)]


def usable_rates(rates: tuple[FxRate, ...]) -> tuple[FxRate, ...]:
    counts = Counter(rate_key(rate) for rate in rates)
    return tuple(r for r in rates if r.rate > 0 and counts[rate_key(r)] == 1)
