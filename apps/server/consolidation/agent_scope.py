"""Which rules the review agent may judge, and which it can never clear.

Code detects, the agent judges, code calculates. A judgeable rule still holds or
flags its item exactly as before; the agent may only propose a decision about it,
which code verifies. Rules in AGENT_CANNOT_CLEAR stand whatever the agent says.
"""

from collections.abc import Iterable

from consolidation.journal_decisions import NEVER_POSTABLE
from consolidation.mapping import NAME_RULE
from consolidation.model import Issue
from consolidation.text_guard import RULE as TEXT_RULE

JOURNAL_JUDGEABLE = frozenset(
    {
        "journal.period_already_booked",
        "journal.duplicate",
        "journal.possible_duplicate",
    }
)
# journal.account_unknown is here only as a prompt to propose a mapping for the
# account; the journal itself stays blocked until the account maps.
MAPPING_JUDGEABLE = frozenset(
    {NAME_RULE, "mapping.unmapped", "journal.account_unknown"}
)
REASONING_ONLY = frozenset({"ic.booking_rate_outlier"})
JUDGEABLE = JOURNAL_JUDGEABLE | MAPPING_JUDGEABLE | REASONING_ONLY

AGENT_CANNOT_CLEAR = frozenset(
    NEVER_POSTABLE | {TEXT_RULE, "journal.flips_balance_sign"}
)


def judgeable_issues(issues: Iterable[Issue]) -> list[Issue]:
    return [issue for issue in issues if issue.rule in JUDGEABLE]
