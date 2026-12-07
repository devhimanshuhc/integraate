"""Verifier, retry loop and the pnpm review command, with replayed responses only."""

import json
from pathlib import Path

import pytest

from consolidation.load.agent_decisions import load_agent_decisions
from consolidation.load.overrides import (
    DEFAULT_OVERRIDES,
    JOURNAL_DECISIONS,
    current_target,
)
from consolidation.pack import DEFAULT_DATA_DIR, REPO_ROOT
from consolidation.pipeline import run
from consolidation.write_controls import control_figures
from review_agent.__main__ import EXIT_REFUSED, main
from review_agent.items import ReviewItem, review_items
from review_agent.record import summary
from review_agent.review import MAX_RETRIES, review_item
from review_agent.runner import Answer, Settings
from review_agent.tools import load_context
from review_agent.transport import KEY_NAME
from review_agent.verify import verify
from tests.review_agent.api_shapes import PerItemTransport, ReplayTransport, answer

CONTEXT = load_context(DEFAULT_DATA_DIR)
ITEMS = {i.target.key[-1]: i for i in review_items(CONTEXT)}
CAUTIOUS = {key: item.cautious for key, item in ITEMS.items()}
JE006_POST = ReviewItem(
    current_target(CONTEXT.inputs, "journal", ("JE-006",)),
    "journal.duplicate",
    JOURNAL_DECISIONS,
    "hold",
    ITEMS["JE-012"].issue,
)


def checked(item: ReviewItem, decision: str, *evidence: str) -> tuple[str, ...]:
    cited = evidence or ("adjustments.json:1",)
    return verify(CONTEXT, item, Answer(decision, "why", cited, "high")).problems


def test_confirmed_hold_passes_and_moves_nothing() -> None:
    outcome = review_item(
        CONTEXT, ITEMS["JE-018"], ReplayTransport([answer("hold")]), Settings()
    )

    assert outcome.answer is not None and outcome.answer.decision == "hold"
    assert outcome.figures_moved == ()
    assert outcome.attempts == 1


def test_post_passes_and_records_the_figures_it_moves() -> None:
    outcome = review_item(
        CONTEXT, ITEMS["JE-012"], ReplayTransport([answer("post")]), Settings()
    )

    assert outcome.answer is not None
    assert {"group_profit", "total_equity", "journals"} <= set(outcome.figures_moved)


def test_mapping_your_override_already_decides_moves_nothing() -> None:
    outcome = review_item(
        CONTEXT, ITEMS["2310"], ReplayTransport([answer("2300")]), Settings()
    )

    assert outcome.answer is not None
    assert outcome.figures_moved == ()
    assert outcome.superseded


def test_without_overrides_the_same_mapping_moves_revenue() -> None:
    raw = load_context(DEFAULT_DATA_DIR, None)
    item = {i.target.key[-1]: i for i in review_items(raw)}["2310"]

    outcome = review_item(raw, item, ReplayTransport([answer("2300")]), Settings())

    assert "group_revenue" in outcome.figures_moved
    assert not outcome.superseded


def test_summary_lines_are_short_and_keep_their_spaces() -> None:
    outcome = review_item(
        CONTEXT, ITEMS["JE-012"], ReplayTransport([answer("post")]), Settings()
    )

    text = summary([outcome])

    assert all(len(line) <= 80 for line in text.splitlines())
    assert "needs your approval" in text


@pytest.mark.parametrize(
    ("evidence", "problem"),
    [
        ("adjustments.json:99999", "does not exist"),
        ("../.env:1", "not file:line in the data pack"),
        ("adjustments.json", "not file:line in the data pack"),
    ],
)
def test_evidence_must_be_a_real_line_of_the_pack(evidence: str, problem: str) -> None:
    problems = checked(ITEMS["JE-018"], "hold", evidence)

    assert any(problem in p for p in problems)


def test_decision_off_the_list_fails() -> None:
    assert "not an allowed decision" in checked(ITEMS["JE-018"], "approve")[0]


def test_code_refusal_fails_verification() -> None:
    problems = checked(JE006_POST, "post")

    assert any("code refuses it" in p for p in problems)
    assert any("leaves JE-006 rejected" in p for p in problems)


def test_failed_check_goes_back_to_the_agent_and_a_fixed_answer_passes() -> None:
    transport = ReplayTransport(
        [answer("hold", evidence=["adjustments.json:99999"]), answer("hold")]
    )

    outcome = review_item(CONTEXT, ITEMS["JE-018"], transport, Settings())
    retry = transport.sent[1]["messages"][-1]

    assert outcome.answer is not None and outcome.attempts == 2
    assert "does not exist" in outcome.failures[0]
    assert retry["role"] == "user" and "did not accept it" in retry["content"]


def test_three_failures_leave_the_item_without_a_decision() -> None:
    transport = ReplayTransport([answer("post")])

    outcome = review_item(CONTEXT, JE006_POST, transport, Settings())

    assert outcome.answer is None
    assert len(outcome.failures) == MAX_RETRIES + 1
    assert len(transport.sent) == MAX_RETRIES + 1


def cautious_transport() -> PerItemTransport:
    return PerItemTransport({key: [answer(choice)] for key, choice in CAUTIOUS.items()})


def test_review_writes_a_record_the_engine_replays(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    decisions = tmp_path / "agent_decisions.json"

    code = main(["--decisions", str(decisions)], transport=cautious_transport())
    loaded = load_agent_decisions(decisions)
    result = run(DEFAULT_DATA_DIR, DEFAULT_OVERRIDES, decisions)
    actions = {
        i.detail.split(" ", 3)[2]: i.action
        for i in result.issues
        if i.rule == "agent.decision"
    }

    assert code == 0
    assert len(loaded.decisions) == len(ITEMS)
    assert all(d.approval is None for d in loaded.decisions)
    assert control_figures(result) == control_figures(CONTEXT.baseline)
    assert actions.pop("UK") == "flagged"
    assert set(actions.values()) == {"assumed"}
    assert len(list((tmp_path / "agent_runs").glob("AD-*.json"))) == len(ITEMS)
    assert "applies" in capsys.readouterr().out


def test_transcript_keeps_the_whole_conversation(tmp_path: Path) -> None:
    decisions = tmp_path / "agent_decisions.json"

    main(["--decisions", str(decisions), "--item", "JE-012"], cautious_transport())
    record = json.loads((tmp_path / "agent_runs" / "AD-001.json").read_text())

    assert record["target"]["id"] == "JE-012"
    assert record["request"]["model"] == "claude-opus-5-5"
    assert "<untrusted_data>" in record["messages"][0]["content"]
    assert record["messages"][-1]["role"] == "assistant"


def test_review_never_overwrites_a_decisions_file_without_replace(
    tmp_path: Path,
) -> None:
    decisions = tmp_path / "agent_decisions.json"
    decisions.write_text("keep me")

    code = main(["--decisions", str(decisions)], transport=cautious_transport())

    assert code == EXIT_REFUSED
    assert decisions.read_text() == "keep me"


def test_missing_key_stops_before_any_request(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        ["--decisions", str(tmp_path / "agent_decisions.json")],
        environ={},
        dotenv=tmp_path / ".env",
    )

    assert code == EXIT_REFUSED
    assert f"{KEY_NAME} is not set" in capsys.readouterr().err
    assert not (tmp_path / "agent_decisions.json").exists()


def test_missing_key_is_reported_before_the_overwrite_guard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    decisions = tmp_path / "agent_decisions.json"
    decisions.write_text("keep me")

    code = main(["--out", str(decisions)], environ={}, dotenv=tmp_path / ".env")

    assert code == EXIT_REFUSED
    assert f"{KEY_NAME} is not set" in capsys.readouterr().err
    assert decisions.read_text() == "keep me"


def test_out_writes_elsewhere_and_leaves_the_record_alone(tmp_path: Path) -> None:
    record = REPO_ROOT / "review" / "agent_decisions.json"
    before = record.read_bytes()
    out = tmp_path / "try" / "decisions.json"

    code = main(["--out", str(out), "--item", "JE-012"], transport=cautious_transport())

    assert code == 0
    assert load_agent_decisions(out).decisions
    assert (tmp_path / "try" / "agent_runs" / "AD-001.json").is_file()
    assert record.read_bytes() == before
