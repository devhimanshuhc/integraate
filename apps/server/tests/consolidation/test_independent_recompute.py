"""Recompute the brief's key figures straight from the raw files.

Independent of the engine on purpose: it shares only the input layer (load_pack and
the acquisition-note parser) and does all arithmetic itself.
"""

import csv
import io
from decimal import Decimal

import pytest

from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.pack import load_pack

PACK = load_pack()
NOTE = parse_acquisition_note(PACK.text("acquisition_note.md"))
CENT = Decimal("0.01")


def read_rows(name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(PACK.text(name), newline="")))


def rate(base: str, quote: str, rate_type: str) -> Decimal:
    for row in read_rows("fx_rates.csv"):
        key = (row["base_currency"], row["quote_currency"], row["rate_type"])
        if key == (base, quote, rate_type):
            return Decimal(row["rate"])
    raise LookupError(f"missing rate {base}/{quote} {rate_type}")


def find(rows: list[dict[str, str]], key: str, value: str) -> dict[str, str]:
    return next(row for row in rows if row[key] == value)


def total(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0))


def opening_equity_gbp() -> Decimal:
    us, uk = read_rows("tb_us.csv"), read_rows("tb_uk.csv")
    opening = rate("GBP", "USD", "opening")
    us_equity_usd = Decimal(find(us, "account_code", "3100")["credit"]) + Decimal(
        find(us, "account_code", "3200")["credit"]
    )
    investment_in_uk_usd = Decimal(find(us, "account_code", "1600")["debit"])
    uk_equity_gbp = -Decimal(find(uk, "nominal_code", "3000")["balance"]) - Decimal(
        find(uk, "nominal_code", "3200")["balance"]
    )
    return (us_equity_usd - investment_in_uk_usd) / opening + uk_equity_gbp


def intercompany() -> dict[str, Decimal]:
    closing, average = rate("GBP", "USD", "closing"), rate("GBP", "USD", "average")
    invoices = read_rows("intercompany.csv")
    us_side = [r for r in invoices if r["reporting_entity"] == "US"]
    uk_side = [r for r in invoices if r["reporting_entity"] == "UK"]
    uk_refs = {r["doc_ref"] for r in uk_side}
    uk_booked_gbp = total([Decimal(r["booked_amount"]) for r in uk_side])
    uk_booked_usd = total([Decimal(r["doc_amount"]) for r in uk_side])
    us_billed_usd = total([Decimal(r["doc_amount"]) for r in us_side])
    in_transit_usd = total(
        [Decimal(r["doc_amount"]) for r in us_side if r["doc_ref"] not in uk_refs]
    )
    in_transit_gbp = in_transit_usd / closing
    return {
        "ic_gap_gbp": us_billed_usd / closing - uk_booked_gbp,
        "ic_in_transit_gbp": in_transit_gbp,
        "ic_retranslation_gbp": uk_booked_usd / closing - uk_booked_gbp,
        "ic_pl_leftover_gbp": us_billed_usd / average - uk_booked_gbp - in_transit_gbp,
    }


def india_h2_profit_inr() -> Decimal:
    cutoff = NOTE.completion_date.strftime("%Y-%m")
    return total(
        [
            Decimal(r["amount"]) * (1 if r["dr_cr"] == "Cr" else -1)
            for r in read_rows("in_pl_monthly.csv")
            if r["month"] >= cutoff
        ]
    )


def goodwill_inr() -> Decimal:
    return NOTE.consideration_inr.value - NOTE.interest.value * NOTE.net_assets.value


FIGURES = {
    "opening_equity_gbp": opening_equity_gbp(),
    **intercompany(),
    "india_h2_profit_inr": india_h2_profit_inr(),
    "goodwill_inr": goodwill_inr(),
    "gbp_inr_closing": rate("GBP", "USD", "closing") * rate("USD", "INR", "closing"),
}

BRIEF = {
    "opening_equity_gbp": Decimal("14267097.93"),
    "ic_gap_gbp": Decimal("20066.42"),
    "ic_in_transit_gbp": Decimal("8108.54"),
    "ic_retranslation_gbp": Decimal("11957.88"),
    "ic_pl_leftover_gbp": Decimal("1966.21"),
    "india_h2_profit_inr": Decimal("42000000.00"),
    "goodwill_inr": Decimal("147600000.00"),
    "gbp_inr_closing": Decimal("107.28186"),
}


@pytest.mark.parametrize("name", sorted(BRIEF))
def test_figure_matches_brief(name: str) -> None:
    places = Decimal("0.00001") if name == "gbp_inr_closing" else CENT
    assert FIGURES[name].quantize(places) == BRIEF[name]


def test_opening_equity_ties_to_prior_year_file() -> None:
    prior = total([Decimal(r["amount_gbp"]) for r in read_rows("prior_year_group.csv")])
    assert FIGURES["opening_equity_gbp"].quantize(CENT) == prior


def test_intercompany_gap_splits_exactly_into_its_causes() -> None:
    split = FIGURES["ic_in_transit_gbp"] + FIGURES["ic_retranslation_gbp"]
    assert (split - FIGURES["ic_gap_gbp"]).quantize(CENT) == 0
