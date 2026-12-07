from dataclasses import replace
from datetime import date
from decimal import Decimal

from consolidation.acquisition_checks import cross_check, ownership_gap_in_points
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import Inputs, load_inputs
from consolidation.pack import load_pack

PACK = load_pack()
INPUTS = load_inputs(PACK)
NOTE_TEXT = PACK.text("acquisition_note.md")
NOTE = parse_acquisition_note(NOTE_TEXT)


def with_us_investment(inputs: Inputs, amount: str) -> Inputs:
    us = tuple(
        replace(line, amount=Decimal(amount)) if line.account == "1610" else line
        for line in inputs.trial_balances["US"]
    )
    return replace(inputs, trial_balances={**inputs.trial_balances, "US": us})


def with_india_entity(inputs: Inputs, **changes: object) -> Inputs:
    entities = tuple(
        replace(e, **changes) if e.entity_id == "IN" else e for e in inputs.entities
    )
    return replace(inputs, entities=entities)


def test_delivered_note_agrees_with_every_other_input() -> None:
    assert cross_check(NOTE, INPUTS) == []


def test_profit_change_flags_total_and_monthly_pl() -> None:
    note = parse_acquisition_note(NOTE_TEXT.replace("| 18,000,000 |", "| 18,000,001 |"))

    issues = cross_check(note, INPUTS)

    assert [(i.rule, i.sources[0].line, i.amount) for i in issues] == [
        ("note.total", 14, -1),
        ("note.vs_monthly_pl", 13, 1),
    ]
    monthly = [s for s in issues[1].sources if s.file == "in_pl_monthly.csv"]
    assert len(monthly) == 24


def test_share_capital_is_found_through_the_mapping_file() -> None:
    note = parse_acquisition_note(
        NOTE_TEXT.replace("| 250,000,000 |", "| 250,000,100 |")
    )

    issues = cross_check(note, INPUTS)

    capital = [i for i in issues if i.rule == "note.vs_acquiree_tb"]
    assert [str(s) for s in capital[0].sources] == [
        "acquisition_note.md:11",
        "tb_in.csv:12",
    ]


def test_missing_spot_rate_is_flagged_not_guessed() -> None:
    inputs = replace(
        INPUTS, fx_rates=tuple(r for r in INPUTS.fx_rates if r.rate_type != "spot")
    )

    issues = cross_check(NOTE, inputs)

    assert [(i.rule, i.amount) for i in issues] == [("fx.rate_missing", None)]


def test_investment_gap_beyond_tolerance_is_flagged() -> None:
    issues = cross_check(NOTE, with_us_investment(INPUTS, "8274373.44"))

    assert len(issues) == 1
    assert issues[0].rule == "note.vs_parent_tb"
    assert issues[0].amount is not None and -0.014 < issues[0].amount < -0.013
    assert [str(s) for s in issues[0].sources] == [
        "acquisition_note.md:5",
        "tb_us.csv:10",
        "fx_rates.csv:10",
    ]


def test_gap_within_tolerance_passes() -> None:
    assert cross_check(NOTE, with_us_investment(INPUTS, "8274373.43")) == []


def test_ownership_in_entities_must_match_interest() -> None:
    issues = cross_check(NOTE, with_india_entity(INPUTS, ownership=Decimal("0.7")))

    assert [(i.rule, i.action, i.amount) for i in issues] == [
        ("note.vs_entities", "blocked", Decimal("10.0"))
    ]
    assert {"goodwill_closing", "nci_closing", "profit_owners", "profit_nci"} <= set(
        issues[0].affects
    )


def test_ownership_gap_is_zero_on_the_delivered_pack() -> None:
    assert ownership_gap_in_points(NOTE, INPUTS) == 0


def test_no_entity_acquired_on_completion_date_skips_checks() -> None:
    inputs = with_india_entity(INPUTS, acquisition_date=date(2024, 8, 1))

    issues = cross_check(NOTE, inputs)

    assert [i.rule for i in issues] == ["note.vs_entities"]
    assert "not cross-checked" in issues[0].detail
