from collections import Counter

from consolidation.agent_scope import (
    AGENT_CANNOT_CLEAR,
    JOURNAL_JUDGEABLE,
    judgeable_issues,
)
from consolidation.journal_decisions import NEVER_POSTABLE
from consolidation.mapping import NAME_RULE
from consolidation.pack import DEFAULT_DATA_DIR
from consolidation.pipeline import run
from consolidation.text_guard import RULE as TEXT_RULE


def test_agent_cannot_clear_anything_an_override_cannot_post() -> None:
    assert NEVER_POSTABLE <= AGENT_CANNOT_CLEAR


def test_agent_cannot_clear_text_or_sign_flip_holds() -> None:
    assert {TEXT_RULE, "journal.flips_balance_sign"} <= AGENT_CANNOT_CLEAR


def test_no_journal_rule_is_both_judgeable_and_hard() -> None:
    assert not JOURNAL_JUDGEABLE & AGENT_CANNOT_CLEAR


def test_judgeable_items_on_the_pack() -> None:
    issues = judgeable_issues(run(DEFAULT_DATA_DIR, None).issues)

    journal_ids = sorted(
        issue.detail.split(":")[0]
        for issue in issues
        if issue.rule.startswith("journal.")
    )

    assert Counter(issue.rule for issue in issues) == {
        "journal.period_already_booked": 3,
        "journal.duplicate": 1,
        "journal.account_unknown": 1,
        NAME_RULE: 1,
        "ic.booking_rate_outlier": 1,
    }
    assert journal_ids == ["JE-012", "JE-016", "JE-018", "JE-019", "JE-020"]
