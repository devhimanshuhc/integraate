from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from consolidation.load.inputs import load_inputs
from consolidation.model import InputFormatError
from consolidation.pack import load_pack

INPUTS = load_inputs(load_pack())


def test_entities_carry_ownership_and_acquisition() -> None:
    entities = {e.entity_id: e for e in INPUTS.entities}

    assert (entities["US"].ownership, entities["US"].acquisition_date) == (None, None)
    assert (entities["IN"].ownership, entities["IN"].acquisition_date) == (
        Decimal("0.8"),
        date(2024, 7, 1),
    )
    assert entities["UK"].functional_currency == "GBP"


def test_only_entities_with_a_mapping_file_get_mappings() -> None:
    assert sorted(INPUTS.mappings) == ["IN", "UK"]


def test_mappings_are_loaded_as_given_not_corrected() -> None:
    uk = {m.local_code: m for m in INPUTS.mappings["UK"]}

    assert uk["2310"].group_code == "4100"
    assert str(uk["2310"].source) == "map_uk.csv:12"
    assert "0030" in uk


def test_monthly_amounts_are_signed_debit_positive() -> None:
    first = INPUTS.monthly_pl["IN"][0]

    assert (first.account, first.month, first.amount) == (
        "IN-REV",
        "2024-04",
        Decimal(-65600000),
    )


def test_intercompany_documents_keep_both_sides() -> None:
    refs = {(d.reporting_entity, d.doc_ref) for d in INPUTS.intercompany}

    assert ("US", "INV-US-2291") in refs
    assert ("UK", "INV-US-2291") not in refs
    assert len(INPUTS.intercompany) == 9


def test_prior_year_equity_and_subledgers_load() -> None:
    reserve = [p for p in INPUTS.prior_year_equity if p.group_account == "3300"]

    assert reserve[0].amount_gbp == Decimal("412350.00")
    assert len(INPUTS.subledger_controls) == 6


@pytest.mark.parametrize("bad", ["Apr-24", "2024-4", "2024-13", "2024/04"])
def test_month_not_written_yyyy_mm_halts(data_copy: Path, edit_input, bad: str) -> None:
    edit_input(
        "in_pl_monthly.csv",
        "IN-REV,Revenue from operations,2024-04",
        f"IN-REV,Revenue from operations,{bad}",
    )

    with pytest.raises(InputFormatError, match=r"in_pl_monthly\.csv:2 month"):
        load_inputs(load_pack(data_copy))


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "1.2530,2024-12-31,USD per 1 GBP",
            "1.2530,2024-12-31,GBP per 1 USD",
            "convention",
        ),
        ("GBP,USD,spot", "GBP,USD,forward", "rate_type"),
    ],
    ids=["inverted convention", "unknown rate type"],
)
def test_fx_layout_changes_halt(
    data_copy: Path, edit_input, old: str, new: str, message: str
) -> None:
    edit_input("fx_rates.csv", old, new)

    with pytest.raises(InputFormatError, match=message):
        load_inputs(load_pack(data_copy))
