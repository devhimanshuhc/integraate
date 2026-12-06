"""Decide each journal: posted, rejected or held. Precedence: rejected > held > posted.

Order: general rules, then any human override, then a replay in file order that holds a
journal which would push a balance-sheet account onto the wrong side of its normal
balance (journal.flips_balance_sign). Overrides cannot post a journal that is
unbalanced, names an account that cannot be mapped, or is dated outside the entity's
in-group window (policy 6: only journals valid for FY2024 are posted). An approved
review-agent decision is replayed as an override with stricter limits: it also cannot
post over text addressed to automated tools, and the balance-sign replay still runs.
"""

from dataclasses import dataclass
from decimal import Decimal

from consolidation.figures import figures_touched, ordered
from consolidation.journal_rules import (
    HOLD,
    REJECT,
    RULES,
    JournalContext,
    RuleHit,
    duplicates,
)
from consolidation.load.journals import Journal
from consolidation.load.overrides import Override
from consolidation.model import TOLERANCE, Action, Issue, Line, SourceRef
from consolidation.text_guard import RULE as TEXT_RULE

POSTED, REJECTED, HELD = "posted", "rejected", "held"
STATUS_OF_DECISION = {"post": POSTED, "hold": HELD, "reject": REJECTED}
FLIP_RULE = "journal.flips_balance_sign"
NEVER_POSTABLE = {
    "journal.unbalanced",
    "journal.account_unknown",
    "journal.unknown_entity",
    "journal.outside_period",
}
AGENT_CANNOT_CLEAR = frozenset(NEVER_POSTABLE | {TEXT_RULE, FLIP_RULE})


@dataclass(frozen=True)
class JournalDecision:
    journal_id: str
    status: str
    rules: tuple[str, ...]
    override: SourceRef | None


@dataclass(frozen=True)
class JournalResult:
    decisions: tuple[JournalDecision, ...]
    posted_lines: dict[str, tuple[Line, ...]]
    issues: tuple[Issue, ...]
    used_overrides: frozenset[Override]


def status_from(hits: list[RuleHit]) -> str:
    outcomes = {hit.outcome for hit in hits}
    return REJECTED if REJECT in outcomes else HELD if HOLD in outcomes else POSTED


def refusal_label(override: Override) -> tuple[str, str]:
    if override.agent_decision:
        return "agent.refused", f"agent decision {override.agent_decision}"
    return "override.refused", "override"


def after_override(
    journal: Journal,
    hits: list[RuleHit],
    override: Override | None,
    ctx: JournalContext,
) -> tuple[str, Issue | None]:
    status = status_from(hits)
    if override is None:
        return status, None
    hard_rules = AGENT_CANNOT_CLEAR if override.agent_decision else NEVER_POSTABLE
    blocking = sorted({hit.rule for hit in hits} & hard_rules)
    if override.decision == "post" and blocking:
        rule, who = refusal_label(override)
        detail = (
            f"{journal.journal_id}: {who} to post "
            f"({override.reviewer}, {override.date}) "
            f"refused because of {', '.join(blocking)}; journal stays {status}"
        )
        return status, Issue(
            rule,
            Action.FLAGGED,
            (override.source, journal.source),
            detail,
            amount=journal.total,
            currency=journal_currency(journal, ctx),
        )
    return STATUS_OF_DECISION[override.decision], None


def opening_balances(ctx: JournalContext) -> dict[tuple[str, str], Decimal]:
    balances: dict[tuple[str, str], Decimal] = {}
    for entity, lines in ctx.inputs.trial_balances.items():
        for line in lines:
            key = (entity, line.account)
            balances[key] = balances.get(key, Decimal(0)) + line.amount
    return balances


def wrong_side(normal_balance: str, balance: Decimal) -> bool:
    return balance > TOLERANCE if normal_balance == "Credit" else balance < -TOLERANCE


def sign_flip(
    journal: Journal, ctx: JournalContext, balances: dict[tuple[str, str], Decimal]
) -> RuleHit | None:
    for line in journal.lines:
        account = ctx.resolver.resolve(journal.entity, line.account).group_account
        if account is None or account.statement != "BS":
            continue
        key = (journal.entity, line.account)
        before = balances.get(key, Decimal(0))
        after = before + line.debit - line.credit
        if wrong_side(account.normal_balance, after) and not wrong_side(
            account.normal_balance, before
        ):
            side = "debit" if after > 0 else "credit"
            detail = (
                f"replayed in file order, {line.account} would go from {before} to "
                f"{after}: a {side} balance on a "
                f"{account.normal_balance.lower()}-normal "
                f"account ({account.code} {account.name})"
            )
            return RuleHit(
                FLIP_RULE,
                HOLD,
                (line.source, journal.source),
                detail,
            )
    return None


def apply(journal: Journal, balances: dict[tuple[str, str], Decimal]) -> None:
    for line in journal.lines:
        key = (journal.entity, line.account)
        balances[key] = balances.get(key, Decimal(0)) + line.debit - line.credit


def posted_lines(journal: Journal, ctx: JournalContext) -> list[Line]:
    entity = ctx.entities[journal.entity]
    lines = []
    for line in journal.lines:
        resolution = ctx.resolver.resolve(journal.entity, line.account)
        assert resolution.group_account is not None
        lines.append(
            Line(
                entity=journal.entity,
                account=line.account,
                name=f"{journal.journal_id} {journal.description}",
                amount=line.debit - line.credit,
                currency=entity.functional_currency,
                sources=(line.source, journal.source, *resolution.sources),
                group_account=resolution.group_account.code,
            )
        )
    return lines


def journal_figures(journal: Journal, ctx: JournalContext) -> tuple[str, ...]:
    entity = ctx.entities.get(journal.entity)
    touched = {"journals"}
    for line in journal.lines:
        account = ctx.resolver.resolve(journal.entity, line.account).group_account
        if entity is not None and account is not None:
            touched |= figures_touched(account, entity)
    return ordered(touched)


def hit_issue(
    journal: Journal, hit: RuleHit, status: str, ctx: JournalContext
) -> Issue:
    return Issue(
        rule=hit.rule,
        action=Action.FLAGGED if status == POSTED else Action.BLOCKED,
        sources=hit.sources,
        detail=f"{journal.journal_id}: {hit.detail}; journal {status}",
        amount=journal.total,
        currency=journal_currency(journal, ctx),
        affects=journal_figures(journal, ctx),
    )


def journal_currency(journal: Journal, ctx: JournalContext) -> str | None:
    entity = ctx.entities.get(journal.entity)
    return entity.functional_currency if entity else None


def override_issue(
    journal: Journal,
    override: Override,
    status: str,
    rules: list[str],
    ctx: JournalContext,
) -> Issue:
    fired = f" over {', '.join(rules)}" if rules else ""
    detail = (
        f"{journal.journal_id} {status}{fired}, per {override.reviewer} on "
        f'{override.date}: "{override.reason}"'
    )
    return Issue(
        "override.applied",
        Action.ASSUMED,
        (override.source, journal.source),
        detail,
        amount=journal.total,
        currency=journal_currency(journal, ctx),
    )


def decide_journals(
    journals: tuple[Journal, ...], ctx: JournalContext, overrides: dict[str, Override]
) -> JournalResult:
    duplicate_hits = duplicates(journals)
    balances = opening_balances(ctx)
    decisions, issues, used = [], [], set()
    lines: dict[str, list[Line]] = {}
    for journal in journals:
        hits = [hit for rule in RULES for hit in rule(journal, ctx)]
        hits += (
            [duplicate_hits[journal.journal_id]]
            if journal.journal_id in duplicate_hits
            else []
        )
        override = overrides.get(journal.journal_id)
        status, refused = after_override(journal, hits, override, ctx)
        if status == POSTED and (
            override is None or refused is not None or override.agent_decision
        ):
            flip = sign_flip(journal, ctx, balances)
            if flip is not None:
                hits.append(flip)
                status = HELD
        if status == POSTED:
            apply(journal, balances)
            lines.setdefault(journal.entity, []).extend(posted_lines(journal, ctx))
        applied = override is not None and refused is None
        if applied and override is not None:
            used.add(override)
            issues.append(
                override_issue(journal, override, status, [h.rule for h in hits], ctx)
            )
        issues += [hit_issue(journal, hit, status, ctx) for hit in hits]
        issues += [refused] if refused else []
        override_source = override.source if applied and override else None
        rules = tuple(hit.rule for hit in hits)
        decisions.append(
            JournalDecision(journal.journal_id, status, rules, override_source)
        )
    return JournalResult(
        tuple(decisions),
        {entity: tuple(entity_lines) for entity, entity_lines in lines.items()},
        tuple(issues),
        frozenset(used),
    )


def journal_overrides(overrides: tuple[Override, ...]) -> dict[str, Override]:
    return {o.target.key[0]: o for o in overrides if o.target.kind == "journal"}


def count_statuses(decisions: tuple[JournalDecision, ...]) -> dict[str, int]:
    return {
        status: sum(d.status == status for d in decisions)
        for status in (POSTED, REJECTED, HELD)
    }
