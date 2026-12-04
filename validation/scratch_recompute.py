"""Throwaway check: recompute the brief's key figures straight from the raw data pack.

Not part of the engine. Run from the repo root: uv run --project apps/server python validation/scratch_recompute.py
"""

import csv
import io
from decimal import Decimal

from acquisition_note import cross_check, parse_acquisition_note
from data_guard import load_pack

PACK = load_pack()
NOTE = parse_acquisition_note(PACK.contents["acquisition_note.md"].decode("utf-8"))

CENT = Decimal("0.01")

EXPECTED = {
    "opening_equity_gbp": Decimal("14267097.93"),
    "ic_gap_gbp": Decimal("20066.42"),
    "ic_in_transit_gbp": Decimal("8108.54"),
    "ic_retranslation_gbp": Decimal("11957.88"),
    "ic_pl_leftover_gbp": Decimal("1966.21"),
    "india_h2_profit_inr": Decimal("42000000.00"),
    "goodwill_inr": Decimal("147600000.00"),
    "gbp_inr_closing": Decimal("107.28186"),
}


def read_rows(name: str) -> list[dict[str, str]]:
    text = PACK.contents[name].decode("utf-8")
    return list(csv.DictReader(io.StringIO(text, newline="")))


def rate(base: str, quote: str, rate_type: str) -> Decimal:
    for row in read_rows("fx_rates.csv"):
        if (row["base_currency"], row["quote_currency"], row["rate_type"]) == (base, quote, rate_type):
            return Decimal(row["rate"])
    raise LookupError(f"missing rate {base}/{quote} {rate_type}")


def find(rows: list[dict[str, str]], key: str, value: str) -> dict[str, str]:
    return next(row for row in rows if row[key] == value)


def opening_equity_gbp() -> Decimal:
    us = read_rows("tb_us.csv")
    uk = read_rows("tb_uk.csv")
    opening = rate("GBP", "USD", "opening")
    us_equity_usd = Decimal(find(us, "account_code", "3100")["credit"]) + Decimal(find(us, "account_code", "3200")["credit"])
    investment_in_uk_usd = Decimal(find(us, "account_code", "1600")["debit"])
    uk_equity_gbp = -Decimal(find(uk, "nominal_code", "3000")["balance"]) - Decimal(find(uk, "nominal_code", "3200")["balance"])
    return us_equity_usd / opening - investment_in_uk_usd / opening + uk_equity_gbp


def prior_year_equity_gbp() -> Decimal:
    return sum((Decimal(row["amount_gbp"]) for row in read_rows("prior_year_group.csv")), Decimal(0))


def intercompany() -> dict[str, Decimal]:
    closing = rate("GBP", "USD", "closing")
    average = rate("GBP", "USD", "average")
    invoices = read_rows("intercompany.csv")
    us_side = [row for row in invoices if row["reporting_entity"] == "US"]
    uk_refs = {row["doc_ref"] for row in invoices if row["reporting_entity"] == "UK"}
    uk_booked_gbp = sum((Decimal(r["booked_amount"]) for r in invoices if r["reporting_entity"] == "UK"), Decimal(0))
    uk_booked_usd = sum((Decimal(r["doc_amount"]) for r in invoices if r["reporting_entity"] == "UK"), Decimal(0))
    us_billed_usd = sum((Decimal(r["doc_amount"]) for r in us_side), Decimal(0))
    in_transit_usd = sum((Decimal(r["doc_amount"]) for r in us_side if r["doc_ref"] not in uk_refs), Decimal(0))

    us_receivable_gbp = us_billed_usd / closing
    in_transit_gbp = in_transit_usd / closing
    retranslation_gbp = uk_booked_usd / closing - uk_booked_gbp
    return {
        "ic_gap_gbp": us_receivable_gbp - uk_booked_gbp,
        "ic_in_transit_gbp": in_transit_gbp,
        "ic_retranslation_gbp": retranslation_gbp,
        "ic_pl_leftover_gbp": us_billed_usd / average - (uk_booked_gbp + in_transit_gbp),
    }


def india_h2_profit_inr() -> Decimal:
    signed = (
        Decimal(row["amount"]) * (1 if row["dr_cr"] == "Cr" else -1)
        for row in read_rows("in_pl_monthly.csv")
        if row["month"] >= NOTE.completion_date.strftime("%Y-%m")
    )
    return sum(signed, Decimal(0))


def goodwill_inr() -> Decimal:
    return NOTE.consideration_inr.value - NOTE.interest.value * NOTE.net_assets.value


def main() -> None:
    note_issues = cross_check(
        NOTE, read_rows("tb_in.csv"), read_rows("in_pl_monthly.csv"), read_rows("tb_us.csv"), read_rows("fx_rates.csv")
    )
    print(f"acquisition_note.md cross-check issues: {len(note_issues)}")
    for issue in PACK.issues + note_issues:
        print(f"ISSUE {issue['file']}: {issue['detail']}")
    actual = {
        "opening_equity_gbp": opening_equity_gbp(),
        **intercompany(),
        "india_h2_profit_inr": india_h2_profit_inr(),
        "goodwill_inr": goodwill_inr(),
        "gbp_inr_closing": rate("GBP", "USD", "closing") * rate("USD", "INR", "closing"),
    }
    print(f"prior_year_group.csv total: {prior_year_equity_gbp()}")
    failures = 0
    for name, expected in EXPECTED.items():
        places = Decimal("0.00001") if name == "gbp_inr_closing" else CENT
        rounded = actual[name].quantize(places)
        status = "OK  " if rounded == expected else "FAIL"
        failures += status == "FAIL"
        print(f"{status} {name:<22} full={actual[name]:<36} rounded={rounded:<14} brief={expected}")
    split = (actual["ic_in_transit_gbp"] + actual["ic_retranslation_gbp"] - actual["ic_gap_gbp"]).quantize(CENT)
    print(f"IC split residual (in_transit + retranslation - gap): {split}")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()
