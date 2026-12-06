"""The items the review agent judges, found from engine data rather than issue text.

One item per target: a journal held by a judgeable rule, an account no mapping covers,
a mapping whose name matches another group account, an intercompany booking-rate
outlier. Each carries the closed list of decisions the agent may choose from and the
cautious one that leaves the item as the code rules left it.
"""

from dataclasses import dataclass

from consolidation.accounts import AccountResolver
from consolidation.agent_scope import JOURNAL_JUDGEABLE
from consolidation.load.agent_decisions import (
    INTERCOMPANY_DECISIONS,
    KEEP_MAPPING,
    NO_ACCOUNT_FITS,
)
from consolidation.load.overrides import (
    JOURNAL_DECISIONS,
    OverrideTarget,
    current_target,
)
from consolidation.mapping import NAME_RULE, name_conflict
from consolidation.model import Issue, SourceRef
from review_agent.tools import ReviewContext

UNKNOWN_ACCOUNT_RULE = "journal.account_unknown"
OUTLIER_RULE = "ic.booking_rate_outlier"


@dataclass(frozen=True)
class ReviewItem:
    target: OverrideTarget
    rule: str
    allowed: tuple[str, ...]
    cautious: str
    issue: Issue


def detecting_issue(ctx: ReviewContext, rule: str, *anchors: SourceRef) -> Issue:
    found = [i for i in ctx.issues if i.rule == rule and set(anchors) & set(i.sources)]
    assert found, f"no {rule} issue cites {anchors}"
    return found[0]


def group_codes(ctx: ReviewContext) -> tuple[str, ...]:
    return tuple(sorted(ctx.inputs.group_accounts))


def journal_items(ctx: ReviewContext) -> list[ReviewItem]:
    journals = {j.journal_id: j for j in ctx.inputs.journals.journals}
    items = []
    for decided in ctx.baseline.journals.decisions:
        judgeable = [r for r in decided.rules if r in JOURNAL_JUDGEABLE]
        if not judgeable:
            continue
        journal = journals[decided.journal_id]
        own_rows = (
            journal.source,
            journal.description_source,
            *(line.source for line in journal.lines),
        )
        items.append(
            ReviewItem(
                current_target(ctx.inputs, "journal", (journal.journal_id,)),
                judgeable[0],
                JOURNAL_DECISIONS,
                "hold",
                detecting_issue(ctx, judgeable[0], *own_rows),
            )
        )
    return items


def unknown_account_items(ctx: ReviewContext) -> list[ReviewItem]:
    resolver = AccountResolver(ctx.inputs, {})
    items, seen = [], set()
    for journal in ctx.inputs.journals.journals:
        for line in journal.lines:
            key = (journal.entity, line.account)
            resolution = resolver.resolve(*key)
            if resolution.problem != "unmapped" or key in seen:
                continue
            seen.add(key)
            items.append(
                ReviewItem(
                    current_target(ctx.inputs, "mapping", key),
                    UNKNOWN_ACCOUNT_RULE,
                    (*group_codes(ctx), NO_ACCOUNT_FITS),
                    NO_ACCOUNT_FITS,
                    detecting_issue(ctx, UNKNOWN_ACCOUNT_RULE, line.source),
                )
            )
    return items


def name_conflict_items(ctx: ReviewContext) -> list[ReviewItem]:
    return [
        ReviewItem(
            current_target(ctx.inputs, "mapping", (m.entity, m.local_code)),
            NAME_RULE,
            (*group_codes(ctx), KEEP_MAPPING),
            KEEP_MAPPING,
            detecting_issue(ctx, NAME_RULE, m.source),
        )
        for rows in ctx.inputs.mappings.values()
        for m in rows
        if name_conflict(m, ctx.inputs.group_accounts) is not None
    ]


def outlier_items(ctx: ReviewContext) -> list[ReviewItem]:
    docs = {d.source: d for d in ctx.inputs.intercompany}
    return [
        ReviewItem(
            current_target(ctx.inputs, "intercompany", (docs[i.sources[0]].doc_ref,)),
            OUTLIER_RULE,
            INTERCOMPANY_DECISIONS,
            "escalate",
            i,
        )
        for i in ctx.issues
        if i.rule == OUTLIER_RULE
    ]


def review_items(ctx: ReviewContext) -> list[ReviewItem]:
    return [
        *journal_items(ctx),
        *unknown_account_items(ctx),
        *name_conflict_items(ctx),
        *outlier_items(ctx),
    ]
