import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from consolidation import pipeline
from consolidation.__main__ import EXIT_CHECK_FAILED, main
from consolidation.checks import entity_checks, run_checks
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR, load_pack
from consolidation.pipeline import RunResult, run
from consolidation.statements import Statements

CENT = Decimal("0.01")
RESULT = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES)
BASE_CHECK_NAMES = {
    c.name for c in run_checks(RESULT.group_tb, RESULT.statements, RESULT.journals)
}


def gaps(result: RunResult) -> dict[str, Decimal]:
    return {r.name: r.gap.quantize(CENT) for r in result.subledgers}


def test_uk_debtors_and_creditors_both_exceed_their_subledgers_by_45000() -> None:
    assert gaps(RESULT) == {
        "US Accounts receivable (trade)": 0,
        "US Accounts payable (trade)": 0,
        "UK Accounts receivable (trade)": Decimal("45000.00"),
        "UK Accounts payable (trade)": Decimal("45000.00"),
        "IN Accounts receivable (trade)": 0,
        "IN Accounts payable (trade)": 0,
    }
    flagged = [i for i in RESULT.issues if i.rule == "subledger.reconciles"]
    assert [str(i.sources[0]) for i in flagged] == [
        "subledger_controls.csv:4",
        "subledger_controls.csv:5",
    ]


def test_unknown_ledger_is_reported_as_not_checked(data_copy: Path, edit_input) -> None:
    edit_input("subledger_controls.csv", "US,Accounts payable (trade)", "US,Accruals")

    result = run(data_copy, DEFAULT_OVERRIDES)

    assert "subledger.not_checked" in [i.rule for i in result.issues]


def test_opening_equity_ties_to_the_prior_year_file() -> None:
    tie = RESULT.opening_tie

    assert tie is not None
    assert tie.control == Decimal("14267097.93")
    assert tie.gap.quantize(CENT) == 0


def test_a_changed_prior_year_figure_breaks_the_tie(
    data_copy: Path, edit_input
) -> None:
    edit_input("prior_year_group.csv", "12604747.93", "12604748.93")

    result = run(data_copy, DEFAULT_OVERRIDES)

    assert result.opening_tie is not None
    assert result.opening_tie.gap.quantize(CENT) == Decimal("-1.00")
    assert "equity.opening_ties" in [i.rule for i in result.issues]


def test_every_check_passes_on_the_delivered_pack() -> None:
    assert RESULT.checks_passed
    assert {c.name for c in RESULT.checks} >= {
        "group_tb_nets_to_zero",
        "balance_sheet_balances",
    }


def test_new_entity_and_ownership_checks_run_and_pass_on_the_delivered_pack() -> None:
    new = {c.name: c for c in RESULT.checks if c.name not in BASE_CHECK_NAMES}
    assert sorted(new) == [
        "entity_nets_to_zero_before_translation: IN",
        "entity_nets_to_zero_before_translation: UK",
        "entity_nets_to_zero_before_translation: US",
        "ownership_agrees_with_acquisition_note (percentage points)",
        "translation_difference_is_zero: UK",
    ]
    assert all(c.value == 0 for c in new.values())


def test_gbp_entity_with_a_translation_difference_fails() -> None:
    plugged = tuple(
        dataclasses.replace(
            t, difference=dataclasses.replace(t.difference, amount=Decimal("5"))
        )
        if t.entity.entity_id == "UK"
        else t
        for t in RESULT.translation.entities
    )
    translation = dataclasses.replace(RESULT.translation, entities=plugged)

    checks = entity_checks({}, translation, load_inputs(load_pack()))

    assert [(c.name, c.passed) for c in checks] == [
        ("translation_difference_is_zero: UK", False)
    ]


def test_failed_check_writes_only_issues_and_manifest_and_exits_1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = pipeline.build_statements

    def unbalanced(*args: object) -> Statements:
        statements = real(*args)  # type: ignore[arg-type]
        return dataclasses.replace(statements, balance_difference=Decimal("1"))

    monkeypatch.setattr(pipeline, "build_statements", unbalanced)
    output = tmp_path / "out"

    assert main(["--output", str(output)]) == EXIT_CHECK_FAILED
    assert sorted(p.name for p in output.iterdir()) == [
        "issues.json",
        "run_manifest.json",
    ]
    assert '"rule": "check.failed"' in (output / "issues.json").read_text()
