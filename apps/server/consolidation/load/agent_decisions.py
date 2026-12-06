"""Loader for review/agent_decisions.json: the review agent's decisions, replayed.

`pnpm review` writes this file and `pnpm consolidate` only reads it, so a run needs no
LLM or API key. Each decision names a target bound to a hash of the content the agent
saw, like review/overrides.json. A malformed file halts the run.
"""

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from consolidation.agent_scope import (
    JOURNAL_JUDGEABLE,
    MAPPING_JUDGEABLE,
    REASONING_ONLY,
)
from consolidation.load.fields import parse_iso_date
from consolidation.load.json_lines import key_lines, require_keys
from consolidation.load.overrides import (
    AGENT_TARGET_FIELDS,
    JOURNAL_DECISIONS,
    OverrideTarget,
    parse_target,
    text_field,
)
from consolidation.model import InputFormatError, SourceRef
from consolidation.pack import REPO_ROOT, decode_text, display_path, sha256_hex

DEFAULT_AGENT_DECISIONS = REPO_ROOT / "review" / "agent_decisions.json"
KIND_OF_RULE = {
    **dict.fromkeys(JOURNAL_JUDGEABLE, "journal"),
    **dict.fromkeys(MAPPING_JUDGEABLE, "mapping"),
    **dict.fromkeys(REASONING_ONLY, "intercompany"),
}
KEEP_MAPPING, NO_ACCOUNT_FITS = "keep", "none"
INTERCOMPANY_DECISIONS = ("accept_as_booked", "escalate")
CONFIDENCE_LEVELS = ("high", "medium", "low")
DECISION_KEYS = {
    "decision_id",
    "target",
    "rule",
    "decision",
    "reasoning",
    "evidence",
    "confidence",
    "date",
    "approval",
    "agent",
}
APPROVAL_KEYS = {"reviewer", "reason", "date"}
EVIDENCE = re.compile(r"(?P<file>[^:\s]+):(?P<line>[1-9][0-9]*)")


@dataclass(frozen=True)
class Approval:
    reviewer: str
    reason: str
    date: date


@dataclass(frozen=True)
class AgentDecision:
    decision_id: str
    target: OverrideTarget
    rule: str
    decision: str
    reasoning: str
    evidence: tuple[SourceRef, ...]
    confidence: str
    date: date
    approval: Approval | None
    model: str
    source: SourceRef


@dataclass(frozen=True)
class LoadedAgentDecisions:
    decisions: tuple[AgentDecision, ...]
    file: str | None
    sha256: str | None


NO_AGENT_DECISIONS = LoadedAgentDecisions((), None, None)


def check_decision(kind: str, decision: str, where: str) -> None:
    allowed = {"journal": JOURNAL_DECISIONS, "intercompany": INTERCOMPANY_DECISIONS}
    if kind in allowed and decision not in allowed[kind]:
        raise InputFormatError(
            f"{where}: {kind} decision must be one of {allowed[kind]}"
        )


def parse_rule(item: dict[str, Any], target: OverrideTarget, where: str) -> str:
    rule = text_field(item, "rule", where)
    if KIND_OF_RULE.get(rule) != target.kind:
        raise InputFormatError(
            f"{where}: rule {rule!r} is not one the agent may judge "
            f"for a {target.kind} target"
        )
    return rule


def parse_evidence(raw: Any, where: str) -> tuple[SourceRef, ...]:
    if not isinstance(raw, list) or not raw:
        raise InputFormatError(f"{where}: evidence must be a non-empty list")
    refs = []
    for ref in raw:
        match = EVIDENCE.fullmatch(ref) if isinstance(ref, str) else None
        if match is None:
            raise InputFormatError(f"{where}: evidence {ref!r} must be file:line")
        refs.append(SourceRef(match["file"], int(match["line"])))
    return tuple(refs)


def parse_approval(raw: Any, where: str) -> Approval | None:
    if raw is None:
        return None
    where = f"{where} approval"
    item = require_keys(raw, APPROVAL_KEYS, set(), where)
    return Approval(
        reviewer=text_field(item, "reviewer", where),
        reason=text_field(item, "reason", where),
        date=parse_iso_date(text_field(item, "date", where), f"{where} date"),
    )


def parse_model(raw: Any, where: str) -> str:
    if not isinstance(raw, dict) or not isinstance(raw.get("model"), str):
        raise InputFormatError(f"{where}: agent must be an object naming its model")
    return str(raw["model"])


def parse_confidence(item: dict[str, Any], where: str) -> str:
    confidence = text_field(item, "confidence", where)
    if confidence not in CONFIDENCE_LEVELS:
        raise InputFormatError(
            f"{where}: confidence must be one of {CONFIDENCE_LEVELS}"
        )
    return confidence


def parse_decision(raw: Any, line: int, file: str) -> AgentDecision:
    where = f"{file}:{line}"
    item = require_keys(raw, DECISION_KEYS, set(), where)
    target = parse_target(item["target"], where, AGENT_TARGET_FIELDS)
    decision = text_field(item, "decision", where)
    check_decision(target.kind, decision, where)
    return AgentDecision(
        decision_id=text_field(item, "decision_id", where),
        target=target,
        rule=parse_rule(item, target, where),
        decision=decision,
        reasoning=text_field(item, "reasoning", where),
        evidence=parse_evidence(item["evidence"], where),
        confidence=parse_confidence(item, where),
        date=parse_iso_date(text_field(item, "date", where), f"{where} date"),
        approval=parse_approval(item["approval"], where),
        model=parse_model(item["agent"], where),
        source=SourceRef(file, line),
    )


def parse_agent_decisions(text: str, file: str) -> tuple[AgentDecision, ...]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise InputFormatError(f"{file}: not valid JSON ({error})") from error
    entries = require_keys(data, {"decisions"}, set(), file)["decisions"]
    if not isinstance(entries, list):
        raise InputFormatError(f"{file}: 'decisions' must be a list")
    lines = text.splitlines()
    starts = key_lines(lines, "decision_id", 1, len(lines) + 1)
    if len(starts) != len(entries):
        raise InputFormatError(
            f"{file}: {len(entries)} decisions parsed, "
            f"{len(starts)} 'decision_id' lines found"
        )
    decisions = tuple(
        parse_decision(raw, line, file)
        for raw, line in zip(entries, starts, strict=True)
    )
    ids = [d.decision_id for d in decisions]
    targets = [(d.target.kind, d.target.key) for d in decisions]
    if len(set(ids)) != len(ids) or len(set(targets)) != len(targets):
        raise InputFormatError(f"{file}: two decisions share an id or a target")
    return decisions


def load_agent_decisions(path: Path) -> LoadedAgentDecisions:
    file = display_path(path)
    if not path.is_file():
        raise InputFormatError(f"agent decisions file {file} not found")
    data = path.read_bytes()
    return LoadedAgentDecisions(
        parse_agent_decisions(decode_text(data, file), file), file, sha256_hex(data)
    )
