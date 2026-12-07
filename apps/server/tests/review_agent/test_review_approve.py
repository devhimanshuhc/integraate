"""pnpm approve, always on a decisions file in a temp folder."""

import json
from pathlib import Path
from typing import Any

import pytest

from consolidation.load.agent_decisions import load_agent_decisions
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import DEFAULT_OVERRIDES, current_target
from consolidation.pack import DEFAULT_DATA_DIR, load_pack
from consolidation.pipeline import run
from review_agent.approve import EXIT_REFUSED, main

INPUTS = load_inputs(load_pack())
BOOKED = "journal.period_already_booked"


def entry(
    decision_id: str, kind: str, key: tuple[str, ...], rule: str, choice: str
) -> dict[str, Any]:
    return {
        "decision_id": decision_id,
        "target": current_target(INPUTS, kind, key).to_json(),
        "rule": rule,
        "decision": choice,
        "reasoning": "test reasoning",
        "evidence": ["adjustments.json:1"],
        "confidence": "high",
        "date": "2026-12-06",
        "approval": None,
        "agent": {"model": "claude-opus-5-5"},
    }


ENTRIES = [
    entry("AD-001", "journal", ("JE-012",), BOOKED, "post"),
    entry("AD-002", "journal", ("JE-018",), BOOKED, "hold"),
    entry(
        "AD-003",
        "mapping",
        ("UK", "2310"),
        "mapping.name_matches_other_group_account",
        "2300",
    ),
    entry("AD-004", "journal", ("JE-006",), "journal.duplicate", "post"),
]


@pytest.fixture
def decisions(tmp_path: Path) -> Path:
    path = tmp_path / "agent_decisions.json"
    path.write_text(json.dumps({"decisions": ENTRIES}, indent=2))
    return path


def approve(decisions: Path, *args: str) -> int:
    return main([*args, "--decisions", str(decisions)])


def status(decisions: Path, journal_id: str) -> str:
    result = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES, decisions)
    return next(
        d.status for d in result.journals.decisions if d.journal_id == journal_id
    )


def test_show_previews_the_figures_and_writes_nothing(
    decisions: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = decisions.read_bytes()

    code = approve(decisions, "AD-001", "--show")
    shown = capsys.readouterr().out

    assert code == 0
    assert "group_profit:" in shown and "->" in shown
    assert "read only, nothing written" in shown
    assert decisions.read_bytes() == before


def test_approval_records_who_why_and_when_and_then_applies(
    decisions: Path,
) -> None:
    assert status(decisions, "JE-012") == "held"

    code = approve(
        decisions, "AD-001", "--reviewer", "Test Reviewer", "--reason", "real accrual"
    )
    approval = load_agent_decisions(decisions).decisions[0].approval

    assert code == 0
    assert approval is not None
    assert (approval.reviewer, approval.reason) == ("Test Reviewer", "real accrual")
    assert status(decisions, "JE-012") == "posted"


def test_the_other_decisions_are_left_as_they_were(decisions: Path) -> None:
    approve(decisions, "AD-001", "--reviewer", "Test Reviewer", "--reason", "ok")

    written = json.loads(decisions.read_text())["decisions"]

    assert written[1:] == ENTRIES[1:]


def test_approving_twice_is_refused(decisions: Path) -> None:
    approve(decisions, "AD-001", "--reviewer", "Test Reviewer", "--reason", "ok")

    code = approve(decisions, "AD-001", "--reviewer", "Other", "--reason", "x")

    assert code == EXIT_REFUSED


@pytest.mark.parametrize(
    ("decision_id", "args", "message"),
    [
        ("AD-001", ["--reviewer", "Test Reviewer"], "needs --reason"),
        ("AD-002", ["--reason", "x"], "applies without approval"),
        ("AD-003", ["--reason", "x"], "your override already decides"),
        ("AD-004", ["--reason", "x"], "code would refuse it anyway"),
        ("AD-999", ["--reason", "x"], "no decision AD-999"),
    ],
)
def test_refusals_write_nothing(
    decisions: Path,
    capsys: pytest.CaptureFixture[str],
    decision_id: str,
    args: list[str],
    message: str,
) -> None:
    before = decisions.read_bytes()

    code = approve(decisions, decision_id, *args)

    assert code == EXIT_REFUSED
    assert message in capsys.readouterr().err
    assert decisions.read_bytes() == before


def test_a_stale_decision_cannot_be_approved(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    stale: dict[str, Any] = {**ENTRIES[0]}
    stale["target"] = {**stale["target"], "target_sha256": "0" * 64}
    path = tmp_path / "agent_decisions.json"
    path.write_text(json.dumps({"decisions": [stale]}, indent=2))

    assert approve(path, "AD-001", "--reason", "x") == EXIT_REFUSED
    assert "target has changed" in capsys.readouterr().err


APPROVAL_GIVEN = {"reviewer": "Test Reviewer", "reason": "ok", "date": "2026-12-06"}


def approved_file(tmp_path: Path) -> Path:
    entries = [
        {**ENTRIES[0], "approval": {**APPROVAL_GIVEN}},
        *ENTRIES[1:],
    ]
    path = tmp_path / "agent_decisions.json"
    path.write_text(json.dumps({"decisions": entries}, indent=2))
    return path


@pytest.mark.parametrize(
    ("decision_id", "status"),
    [
        ("AD-001", "already approved by Test Reviewer on 2026-12-06"),
        ("AD-002", "it changes no figure, so it applies without approval"),
        ("AD-003", "your override already decides this target"),
        ("AD-004", "the code would refuse it anyway"),
    ],
)
def test_show_prints_any_decision_read_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    decision_id: str,
    status: str,
) -> None:
    path = approved_file(tmp_path)
    before = path.read_bytes()

    code = approve(path, decision_id, "--show")
    shown = capsys.readouterr().out

    assert code == 0
    assert f"status: {status}" in shown
    assert "read only, nothing written" in shown
    assert path.read_bytes() == before


def test_show_on_an_approved_decision_still_lists_what_it_moves(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    approve(approved_file(tmp_path), "AD-001", "--show")

    assert "group_profit:" in capsys.readouterr().out
