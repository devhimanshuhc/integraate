"""Exchange rates from fx_rates.csv: which rows can be used, and why others cannot.

A rate of zero or below, or two rows for one base, quote, rate type and as-of date,
makes that rate unusable: it is reported as blocked and treated as missing. One row is
never picked over another.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from consolidation.figures import MONETARY_FIGURES
from consolidation.load.overrides import Override
from consolidation.load.reference import FxRate
from consolidation.model import Action, Issue, SourceRef
from consolidation.period import REPORTING_END, REPORTING_START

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


@dataclass(frozen=True)
class Rate:
    """Quote currency per 1 base, as fx_rates.csv writes it, or None if missing."""

    key: RateKey
    value: Decimal | None
    sources: tuple[SourceRef, ...]
    how: str

    def describe(self) -> str:
        return describe(self.key)


def closing_key(base: str, quote: str) -> RateKey:
    return base, quote, "closing", REPORTING_END.isoformat()


def opening_key(base: str, quote: str) -> RateKey:
    return base, quote, "opening", (REPORTING_START - timedelta(days=1)).isoformat()


def spot_key(base: str, quote: str, on: date) -> RateKey:
    return base, quote, "spot", on.isoformat()


def average_key(base: str, quote: str, window: tuple[date, date]) -> RateKey:
    """The full-year average, or the H2 average for an entity in the group from 1 July
    (policy 2). Any other part-year window has no average rate in the file."""
    start, end = window
    if (start, end) == (REPORTING_START, REPORTING_END):
        return base, quote, "average", f"FY{REPORTING_END.year}"
    return base, quote, "h2_average", f"{start.isoformat()} to {end.isoformat()}"


@dataclass
class RateFinder:
    """Override, then the row as given, then its inverse, then a same-type cross rate
    through one other currency (policy 2), else missing. Never another rate type."""

    rates: tuple[FxRate, ...]
    overrides: dict[RateKey, Override]
    used: set[Override] = field(default_factory=set)

    def given(self, key: RateKey) -> Rate | None:
        override = self.overrides.get(key)
        if override is not None:
            self.used.add(override)
            value = Decimal(override.decision)
            return Rate(key, value, (override.source,), "override")
        rows = [r for r in usable_rates(self.rates) if rate_key(r) == key]
        return Rate(key, rows[0].rate, (rows[0].source,), "as given") if rows else None

    def inverse(self, key: RateKey) -> Rate | None:
        base, quote, rate_type, as_of = key
        given = self.given((quote, base, rate_type, as_of))
        if given is None or given.value is None:
            return None
        how = f"inverse of {given.describe()}"
        return Rate(key, 1 / given.value, given.sources, how)

    def cross(self, key: RateKey) -> Rate | list[str]:
        base, quote, rate_type, as_of = key
        currencies = {c for r in self.rates for c in (r.base, r.quote)} - {base, quote}
        found = []
        for pivot in sorted(currencies):
            first = self.given((base, pivot, rate_type, as_of))
            second = self.given((pivot, quote, rate_type, as_of))
            if first and second and first.value and second.value:
                found.append(
                    (
                        pivot,
                        Rate(
                            key,
                            first.value * second.value,
                            (*first.sources, *second.sources),
                            f"cross rate {first.describe()} x {second.describe()}",
                        ),
                    )
                )
        if len(found) != 1:
            return [pivot for pivot, _ in found]
        return found[0][1]

    def find(self, key: RateKey) -> Rate:
        base, quote, _, _ = key
        if base == quote:
            return Rate(key, Decimal(1), (), "same currency")
        found = self.given(key) or self.inverse(key)
        if found is not None:
            return found
        crossed = self.cross(key)
        if isinstance(crossed, Rate):
            return crossed
        reason = (
            f"more than one cross rate (through {', '.join(crossed)}); none is picked"
            if crossed
            else "not given directly, inverted or as a same-type cross rate"
        )
        return Rate(key, None, (), f"{describe(key)} is missing: {reason}")


def rate_overrides(overrides: tuple[Override, ...]) -> dict[RateKey, Override]:
    return {
        (o.target.key[0], o.target.key[1], o.target.key[2], o.target.key[3]): o
        for o in overrides
        if o.target.kind == "rate"
    }


def applied_rate_overrides(finder: RateFinder) -> list[Issue]:
    return [
        Issue(
            rule="override.applied",
            action=Action.ASSUMED,
            sources=(override.source,),
            detail=f"{describe(key)} taken as {override.decision}, per "
            f'{override.reviewer} on {override.date}: "{override.reason}"',
            affects=MONETARY_FIGURES,
        )
        for key, override in finder.overrides.items()
        if override in finder.used
    ]
