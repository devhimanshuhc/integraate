import json
from pathlib import Path
from typing import Any

import pytest

from consolidation.__main__ import EXIT_HALTED, main
from consolidation.load.agent_decisions import load_agent_decisions
from consolidation.load.inputs import Inputs, load_inputs
from consolidation.load.overrides import current_target
from consolidation.model import InputFormatError, Issue
from consolidation.pack import DEFAULT_DATA_DIR, load_pack
from consolidation.pipeline import RunResult, run
from consolidation.write import OUTPUT_FILES
from consolidation.write_controls import control_figures

INPUTS = load_inputs(load_pack())
BASELINE = run(DEFAULT_DATA_DIR, None)
APPROVAL = {
    "reviewer": "Test Reviewer",
    "reason": "test approval",
    "date": "2026-12-06",
}
BOOKED = "journal.period_already_booked"


def target(kind: str, *key: str, inputs: Inputs = INPUTS) -> dict[str, Any]:
    return current_target(inputs, kind, key).to_json()


def decision(
    target_json: dict[str, Any],
    rule: str,
    choice: str,
    approval: dict[str, str] | None = None,
    **changes: Any,
) -> dict[str, Any]:
    return {
        "decision_id": "AD-001",
        "target": target_json,
        "rule": rule,
        "decision": choice,
        "reasoning": "test reasoning",
        "evidence": ["adjustments.json:1"],
        "confidence": "high",
        "date": "2026-12-06",
        "approval": approval,
        "agent": {"model": "claude-opus-5-5"},
        **changes,
    }


def human_post(journal_id: str, inputs: Inputs = INPUTS) -> dict[str, Any]:
    return {
        "target": target("journal", journal_id, inputs=inputs),
        "decision": "post",
        "reviewer": "Test Reviewer",
        "reason": "test",
        "date": "2026-12-06",
    }


def write_json(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))
    return path


def agent_file(path: Path, decisions: list[dict[str, Any]]) -> Path:
    return write_json(path, {"decisions": decisions})


def overrides_file(path: Path, overrides: list[dict[str, Any]]) -> Path:
    return write_json(path, {"overrides": overrides})


def replay(
    tmp_path: Path, decisions: list[dict[str, Any]], data_dir: Path = DEFAULT_DATA_DIR
) -> RunResult:
    return run(data_dir, None, agent_file(tmp_path / "agent.json", decisions))


def status(result: RunResult, journal_id: str) -> tuple[str, tuple[str, ...]]:
    found = [d for d in result.journals.decisions if d.journal_id == journal_id]
    return found[0].status, found[0].rules


def rules(result: RunResult) -> list[str]:
    return [issue.rule for issue in result.issues]


def agent_issue(result: RunResult) -> Issue:
    found = [i for i in result.issues if i.rule == "agent.decision"]
    assert len(found) == 1
    return found[0]


def test_confirmed_hold_applies_without_approval_and_moves_nothing(
    tmp_path: Path,
) -> None:
    result = replay(tmp_path, [decision(target("journal", "JE-018"), BOOKED, "hold")])

    assert status(result, "JE-018")[0] == "held"
    assert agent_issue(result).action == "assumed"
    assert control_figures(result) == control_figures(BASELINE)


def test_post_without_approval_waits_and_moves_nothing(tmp_path: Path) -> None:
    result = replay(tmp_path, [decision(target("journal", "JE-012"), BOOKED, "post")])

    assert status(result, "JE-012")[0] == "held"
    assert agent_issue(result).action == "flagged"
    assert "waits for approval" in agent_issue(result).detail
    assert control_figures(result) == control_figures(BASELINE)


def test_approved_post_applies_through_the_override_path(tmp_path: Path) -> None:
    approved = decision(target("journal", "JE-012"), BOOKED, "post", APPROVAL)

    result = replay(tmp_path, [approved])

    assert status(result, "JE-012") == ("posted", (BOOKED,))
    assert agent_issue(result).action == "assumed"
    assert {"override.applied", BOOKED} <= set(rules(result))
    assert result.run_manifest["journals"]["posted"] == 13


@pytest.mark.parametrize("journal_id", ["JE-006", "JE-017"])
def test_agent_cannot_post_over_a_never_postable_rule(
    tmp_path: Path, journal_id: str
) -> None:
    approved = decision(
        target("journal", journal_id), "journal.duplicate", "post", APPROVAL
    )

    result = replay(tmp_path, [approved])

    assert status(result, journal_id)[0] == "rejected"
    assert "agent.refused" in rules(result)


def test_balanced_je006_memo_stops_the_agent_but_not_a_human(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    edit_input("adjustments.json", '"credit": "50000.00"', '"credit": "51200.00"')
    inputs = load_inputs(load_pack(data_copy))
    je006 = target("journal", "JE-006", inputs=inputs)
    approved = decision(je006, "journal.duplicate", "post", APPROVAL)

    by_agent = replay(tmp_path, [approved], data_copy)
    by_human = run(
        data_copy, overrides_file(tmp_path / "o.json", [human_post("JE-006", inputs)])
    )

    assert status(by_agent, "JE-006") == ("held", ("text.addressed_to_automation",))
    assert "agent.refused" in rules(by_agent)
    assert status(by_human, "JE-006")[0] == "posted"


def test_agent_post_still_runs_the_balance_sign_replay(tmp_path: Path) -> None:
    je009 = target("journal", "JE-009")
    approved = decision(je009, "journal.duplicate", "post", APPROVAL)

    by_agent = replay(tmp_path, [approved])
    by_human = run(
        DEFAULT_DATA_DIR, overrides_file(tmp_path / "o.json", [human_post("JE-009")])
    )

    assert status(by_agent, "JE-009") == ("held", ("journal.flips_balance_sign",))
    assert status(by_human, "JE-009")[0] == "posted"


def test_stale_decision_is_ignored_and_flagged(tmp_path: Path) -> None:
    stale = {**target("journal", "JE-012"), "target_sha256": "0" * 64}

    result = replay(tmp_path, [decision(stale, BOOKED, "post", APPROVAL)])

    assert status(result, "JE-012")[0] == "held"
    assert "agent.stale" in rules(result)
    assert "agent.decision" not in rules(result)


def test_human_override_wins_over_the_agent(tmp_path: Path) -> None:
    uk_2310 = target("mapping", "UK", "2310")
    human = {**human_post("JE-012"), "target": uk_2310, "decision": "2300"}

    result = run(
        DEFAULT_DATA_DIR,
        overrides_file(tmp_path / "o.json", [human]),
        agent_file(
            tmp_path / "agent.json",
            [decision(uk_2310, "mapping.name_matches_other_group_account", "keep")],
        ),
    )

    assert agent_issue(result).action == "flagged"
    assert "human override on the same target wins" in agent_issue(result).detail
    assert "override.applied" in rules(result)


def test_approved_mapping_lets_the_journal_map(tmp_path: Path) -> None:
    gst = target("mapping", "IN", "IN-GST-ITC")

    result = replay(
        tmp_path, [decision(gst, "journal.account_unknown", "1400", APPROVAL)]
    )

    assert gst["target_sha256"] is None
    assert "journal.account_unknown" not in status(result, "JE-016")[1]


def test_no_account_fits_applies_without_approval_and_keeps_the_hold(
    tmp_path: Path,
) -> None:
    gst = target("mapping", "IN", "IN-GST-ITC")

    result = replay(tmp_path, [decision(gst, "journal.account_unknown", "none")])

    assert status(result, "JE-016") == ("held", ("journal.account_unknown",))
    assert agent_issue(result).action == "assumed"


def test_intercompany_judgement_is_reasoning_only(tmp_path: Path) -> None:
    invoice = target("intercompany", "INV-US-2257")

    result = replay(
        tmp_path, [decision(invoice, "ic.booking_rate_outlier", "accept_as_booked")]
    )

    assert agent_issue(result).action == "assumed"
    assert control_figures(result) == control_figures(BASELINE)


@pytest.mark.parametrize(
    ("rule", "choice", "message"),
    [
        ("journal.unbalanced", "post", "not one the agent may judge"),
        ("ic.booking_rate_outlier", "post", "not one the agent may judge"),
        (BOOKED, "approve", "journal decision must be one of"),
    ],
)
def test_decision_outside_the_agent_scope_halts(
    tmp_path: Path, rule: str, choice: str, message: str
) -> None:
    bad = decision(target("journal", "JE-012"), rule, choice)

    with pytest.raises(InputFormatError, match=message):
        load_agent_decisions(agent_file(tmp_path / "agent.json", [bad]))


def test_evidence_must_be_file_and_line(tmp_path: Path) -> None:
    bad = decision(target("journal", "JE-012"), BOOKED, "hold", evidence=["x"])

    with pytest.raises(InputFormatError, match="must be file:line"):
        load_agent_decisions(agent_file(tmp_path / "agent.json", [bad]))


def test_named_agent_file_that_is_missing_halts(tmp_path: Path) -> None:
    missing = str(tmp_path / "missing.json")

    code = main(["--output", str(tmp_path / "out"), "--agent-decisions", missing])

    assert code == EXIT_HALTED


def test_no_agent_gives_the_output_of_a_run_without_a_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "consolidation.__main__.DEFAULT_AGENT_DECISIONS", tmp_path / "missing.json"
    )
    approved = decision(target("journal", "JE-012"), BOOKED, "post", APPROVAL)
    agent_path = agent_file(tmp_path / "agent.json", [approved])
    default, no_agent, with_agent = (tmp_path / n for n in ("a", "b", "c"))

    main(["--output", str(default)])
    main(["--output", str(no_agent), "--no-agent"])
    main(["--output", str(with_agent), "--agent-decisions", str(agent_path)])

    for name in OUTPUT_FILES:
        assert (default / name).read_bytes() == (no_agent / name).read_bytes(), name
    assert (with_agent / "issues.json").read_bytes() != (
        default / "issues.json"
    ).read_bytes()
