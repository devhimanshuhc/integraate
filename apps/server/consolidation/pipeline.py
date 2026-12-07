from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.accounts import AccountResolver, mapping_overrides
from consolidation.acquisition import Acquisition, account_for
from consolidation.acquisition_checks import cross_check, ownership_gap_in_points
from consolidation.agent_replay import Replay, replay_agent_decisions
from consolidation.checks import (
    Check,
    entity_checks,
    failed_issue,
    ownership_check,
    run_checks,
)
from consolidation.consolidate import GroupTrialBalance, build_group_tb
from consolidation.fx import (
    RateFinder,
    applied_rate_overrides,
    rate_overrides,
    rate_problems,
)
from consolidation.ic_eliminate import Intercompany, eliminate_intercompany
from consolidation.ic_transit import Transit, find_in_transit
from consolidation.investments import Investments, eliminate_investments
from consolidation.journal_decisions import (
    JournalResult,
    count_statuses,
    decide_journals,
    journal_overrides,
)
from consolidation.journal_rules import JournalContext
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.agent_decisions import (
    NO_AGENT_DECISIONS,
    LoadedAgentDecisions,
    load_agent_decisions,
)
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import (
    NO_OVERRIDES,
    load_overrides,
    split_stale,
    unused_issue,
)
from consolidation.mapping import (
    MappedTrialBalances,
    applied_mapping_overrides,
    map_trial_balances,
)
from consolidation.model import Issue, Line
from consolidation.pack import load_pack
from consolidation.pre_acquisition import Split, split_acquired
from consolidation.reconcile import (
    Reconciliation,
    opening_equity_tie,
    reconcile_subledgers,
)
from consolidation.retranslate import Retranslation, retranslate
from consolidation.statements import Statements, build_statements
from consolidation.tb_checks import check_tb_balances
from consolidation.text_guard import scan_non_journal_text
from consolidation.translate import Translation, translate

ENGINE_STAGE = (
    "step 6: every output written; a failed check writes only issues.json and "
    "run_manifest.json"
)


@dataclass(frozen=True)
class RunResult:
    run_manifest: dict[str, Any]
    issues: tuple[Issue, ...]
    mapped: MappedTrialBalances
    journals: JournalResult
    retranslation: Retranslation
    splits: tuple[Split, ...]
    acquisition: Acquisition | None
    translation: Translation
    transit: Transit
    intercompany: Intercompany
    investments: Investments
    group_tb: GroupTrialBalance
    statements: Statements
    subledgers: tuple[Reconciliation, ...]
    opening_tie: Reconciliation | None
    checks: tuple[Check, ...]

    @property
    def checks_passed(self) -> bool:
        return all(check.passed for check in self.checks)


def entity_lines(
    mapped: MappedTrialBalances,
    journals: JournalResult,
    retranslation: Retranslation,
    splits: tuple[Split, ...],
    transit: Transit,
) -> dict[str, list[Line]]:
    """Every line in each entity's own currency, ready to translate."""
    lines: dict[str, list[Line]] = {e: list(ls) for e, ls in mapped.lines.items()}
    extra = (
        *(line for ls in journals.posted_lines.values() for line in ls),
        *retranslation.lines,
        *(line for split in splits for line in split.lines),
        *(line for item in transit.in_transit for line in item.lines),
    )
    for line in extra:
        lines.setdefault(line.entity, []).append(line)
    return lines


def agent_manifest(loaded: LoadedAgentDecisions, replay: Replay) -> dict[str, Any]:
    if loaded.file is None:
        return {}
    return {
        "agent_decisions": {
            "file": loaded.file,
            "sha256": loaded.sha256,
            "count": len(loaded.decisions),
            "applied_through_overrides": len(replay.overrides),
            "stale": sum(i.rule == "agent.stale" for i in replay.issues),
        }
    }


def run(
    data_dir: Path, overrides_path: Path | None, agent_path: Path | None = None
) -> RunResult:
    """overrides_path None runs without any human overrides (--no-overrides);
    agent_path None runs without any review-agent decision (--no-agent)."""
    pack = load_pack(data_dir)
    inputs = load_inputs(pack)
    loaded_overrides = (
        NO_OVERRIDES if overrides_path is None else load_overrides(overrides_path)
    )
    current_overrides, stale = split_stale(loaded_overrides, inputs)
    loaded_agent = (
        NO_AGENT_DECISIONS if agent_path is None else load_agent_decisions(agent_path)
    )
    agent = replay_agent_decisions(loaded_agent, inputs, current_overrides)
    decided = (*current_overrides, *agent.overrides)
    note = parse_acquisition_note(pack.text("acquisition_note.md"))
    resolver = AccountResolver(inputs, mapping_overrides(decided))
    mapped = map_trial_balances(inputs, resolver)
    context = JournalContext(
        inputs, resolver, {e.entity_id: e for e in inputs.entities}
    )
    journals = decide_journals(
        inputs.journals.journals, context, journal_overrides(decided)
    )
    finder = RateFinder(inputs.fx_rates, rate_overrides(current_overrides))
    retranslation = retranslate(mapped.lines, inputs, finder)
    splits = tuple(split_acquired(mapped.lines, inputs))
    acquisition, acquisition_issues = account_for(note, inputs)
    transit = find_in_transit(inputs, mapped.lines, finder)
    lines_by_entity = entity_lines(mapped, journals, retranslation, splits, transit)
    translation = translate(lines_by_entity, inputs, finder)
    intercompany = eliminate_intercompany(
        translation, transit, retranslation, inputs.intercompany
    )
    investments = eliminate_investments(translation, acquisition, inputs)
    group_tb = build_group_tb(
        translation, (*intercompany.entries, *investments.entries), inputs
    )
    statements = build_statements(group_tb, inputs)
    subledgers, subledger_issues = reconcile_subledgers(inputs, mapped.lines)
    opening_tie, tie_issues = opening_equity_tie(inputs, mapped.lines, finder)
    checks = [
        *run_checks(group_tb, statements, journals),
        *entity_checks(lines_by_entity, translation, inputs),
        ownership_check(ownership_gap_in_points(note, inputs)),
    ]
    used = resolver.used | journals.used_overrides | finder.used
    issues = sorted(
        (
            *pack.issues,
            *check_tb_balances(inputs.trial_balances),
            *rate_problems(inputs.fx_rates),
            *cross_check(note, inputs),
            *scan_non_journal_text(pack, inputs),
            *mapped.issues,
            *journals.issues,
            *retranslation.issues,
            *(issue for split in splits for issue in split.issues),
            *acquisition_issues,
            *translation.issues,
            *transit.issues,
            *intercompany.issues,
            *investments.issues,
            *subledger_issues,
            *tie_issues,
            *(failed_issue(check) for check in checks if not check.passed),
            *applied_mapping_overrides(inputs, resolver),
            *applied_rate_overrides(finder),
            *stale,
            *agent.issues,
            *(unused_issue(o) for o in decided if o not in used),
        ),
        key=Issue.sort_key,
    )
    run_manifest = {
        **pack.run_manifest,
        "engine_stage": ENGINE_STAGE,
        "loaded": inputs.counts(),
        "journals": count_statuses(journals.decisions),
        "journal_decisions": [
            {"id": d.journal_id, "status": d.status, "rules": list(d.rules)}
            for d in journals.decisions
        ],
        "checks": {
            "status": "passed" if all(c.passed for c in checks) else "failed",
            "failed": [c.name for c in checks if not c.passed],
            "count": len(checks),
        },
        "overrides": {
            "file": loaded_overrides.file,
            "sha256": loaded_overrides.sha256,
            "count": len(loaded_overrides.overrides),
            "stale": len(stale),
        },
        **agent_manifest(loaded_agent, agent),
    }
    return RunResult(
        run_manifest,
        tuple(issues),
        mapped,
        journals,
        retranslation,
        splits,
        acquisition,
        translation,
        transit,
        intercompany,
        investments,
        group_tb,
        statements,
        tuple(subledgers),
        opening_tie,
        tuple(checks),
    )
