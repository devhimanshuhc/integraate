"""pnpm eval on the committed record: review/agent_decisions.json and my answers."""

from consolidation.load.agent_decisions import DEFAULT_AGENT_DECISIONS
from consolidation.load.overrides import DEFAULT_OVERRIDES
from consolidation.pack import DEFAULT_DATA_DIR
from review_agent.eval_report import DEFAULT_EVAL, report

REPORT = report(
    DEFAULT_DATA_DIR, DEFAULT_OVERRIDES, DEFAULT_AGENT_DECISIONS, DEFAULT_EVAL
)


def test_agreement_on_the_judged_items() -> None:
    assert "agrees with me on 4 of the 6 items" in REPORT
    assert "| journal JE-012 | post | hold | medium | no |" in REPORT
    assert "| journal JE-020 | reject | hold | medium | no |" in REPORT


def test_end_to_end_agreement_with_and_without_the_agent() -> None:
    assert "matches mine for 17 with the code rules alone" in REPORT
    assert "and 18 with the agent's decisions and my approvals" in REPORT
    assert "| JE-019 | rejected | held | rejected |" in REPORT


def test_each_disagreement_quotes_both_reasons() -> None:
    assert '- My reason: "December depreciation is already in the monthly' in REPORT
    assert REPORT.count("- The agent's reason:") == 2
