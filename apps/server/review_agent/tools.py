"""Read-only tools the review agent may call. None of them writes anything.

Each tool wraps existing engine loaders and returns JSON text. Every value carries the
line it was read from, as the engine's issues do: a journal's id line, and its
description, preparer, memo and amount lines each as their own file:line. Every
free-text value copied from the data pack is wrapped in <untrusted_data> tags with
angle brackets escaped, so data can never close the tag and pose as an instruction.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.load.inputs import Inputs, load_inputs
from consolidation.load.overrides import (
    DEFAULT_OVERRIDES,
    NO_OVERRIDES,
    load_overrides,
    split_stale,
)
from consolidation.model import Issue, SourceRef
from consolidation.pack import LoadedPack, load_pack
from consolidation.pipeline import RunResult, run

POLICIES_FILE = "group_policies.md"
Target = tuple[str, tuple[str, ...]]


@dataclass(frozen=True)
class ReviewContext:
    """The real current run: the data with the human overrides applied and no agent
    decision, so the impact of a decision is measured against what is published now."""

    data_dir: Path
    overrides_path: Path | None
    pack: LoadedPack
    inputs: Inputs
    baseline: RunResult
    human_targets: frozenset[Target]

    @property
    def issues(self) -> tuple[Issue, ...]:
        return self.baseline.issues


def load_context(
    data_dir: Path, overrides_path: Path | None = DEFAULT_OVERRIDES
) -> ReviewContext:
    pack = load_pack(data_dir)
    inputs = load_inputs(pack)
    loaded = NO_OVERRIDES if overrides_path is None else load_overrides(overrides_path)
    current, _ = split_stale(loaded, inputs)
    return ReviewContext(
        data_dir,
        overrides_path,
        pack,
        inputs,
        run(data_dir, overrides_path),
        frozenset((o.target.kind, o.target.key) for o in current),
    )


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    properties: dict[str, Any]
    handler: Callable[[ReviewContext, dict[str, str]], Any]

    def definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": self.properties,
                "required": sorted(self.properties),
                "additionalProperties": False,
            },
        }


def untrusted(text: str) -> str:
    escaped = text.replace("<", "&lt;").replace(">", "&gt;")
    return f"<untrusted_data>{escaped}</untrusted_data>"


def ref(source: SourceRef) -> str:
    return str(source)


def journal(ctx: ReviewContext, args: dict[str, str]) -> Any:
    journals = ctx.inputs.journals.journals
    return [
        {
            "journal_id": j.journal_id,
            "entity": j.entity,
            "date": j.date.isoformat(),
            "description": untrusted(j.description),
            "description_source": ref(j.description_source),
            "prepared_by": untrusted(j.prepared_by),
            "prepared_by_source": ref(j.prepared_by_source),
            "source": ref(j.source),
            "lines": [
                {
                    "account": line.account,
                    "debit": str(line.debit),
                    "credit": str(line.credit),
                    "memo": None if line.memo is None else untrusted(line.memo),
                    "memo_source": None
                    if line.memo_source is None
                    else ref(line.memo_source),
                    "source": ref(line.source),
                }
                for line in j.lines
            ],
        }
        for j in journals
        if j.journal_id == args["journal_id"]
    ]


def monthly_pl(ctx: ReviewContext, args: dict[str, str]) -> Any:
    rows = ctx.inputs.monthly_pl.get(args["entity"], ())
    return [
        {"month": r.month, "amount": str(r.amount), "source": ref(r.source)}
        for r in rows
        if r.account == args["account"]
    ]


def trial_balance_rows(ctx: ReviewContext, args: dict[str, str]) -> Any:
    lines = ctx.inputs.trial_balances.get(args["entity"], ())
    return [
        {
            "account": line.account,
            "name": untrusted(line.name),
            "amount": str(line.amount),
            "currency": line.currency,
            "sources": [ref(s) for s in line.sources],
        }
        for line in lines
        if line.account == args["account"]
    ]


def mapping_row(ctx: ReviewContext, args: dict[str, str]) -> Any:
    rows = ctx.inputs.mappings.get(args["entity"], ())
    return [
        {
            "local_code": m.local_code,
            "local_name": untrusted(m.local_name),
            "group_code": m.group_code,
            "source": ref(m.source),
        }
        for m in rows
        if m.local_code == args["local_code"]
    ]


def group_accounts(ctx: ReviewContext, args: dict[str, str]) -> Any:
    return [
        {
            "code": a.code,
            "name": untrusted(a.name),
            "account_type": a.account_type,
            "statement": a.statement,
            "normal_balance": a.normal_balance,
            "source": ref(a.source),
        }
        for a in ctx.inputs.group_accounts.values()
    ]


def intercompany(ctx: ReviewContext, args: dict[str, str]) -> Any:
    return [
        {
            "reporting_entity": d.reporting_entity,
            "counterparty": d.counterparty,
            "doc_date": d.doc_date.isoformat(),
            "doc_currency": d.doc_currency,
            "doc_amount": str(d.doc_amount),
            "booked_currency": d.booked_currency,
            "booked_amount": str(d.booked_amount),
            "description": untrusted(d.description),
            "source": ref(d.source),
        }
        for d in ctx.inputs.intercompany
        if d.doc_ref == args["doc_ref"]
    ]


def group_policies(ctx: ReviewContext, args: dict[str, str]) -> Any:
    lines = ctx.pack.text(POLICIES_FILE).splitlines()
    return [
        {"text": untrusted(text), "source": f"{POLICIES_FILE}:{number}"}
        for number, text in enumerate(lines, start=1)
        if text.strip()
    ]


def issues_mentioning(ctx: ReviewContext, args: dict[str, str]) -> Any:
    return [
        {
            "rule": issue.rule,
            "action": str(issue.action),
            "detail": untrusted(issue.detail),
            "sources": [ref(s) for s in issue.sources],
        }
        for issue in ctx.issues
        if args["reference"] in issue.detail
    ]


TEXT = {"type": "string"}
TOOLS = {
    tool.name: tool
    for tool in (
        Tool(
            "get_journal",
            "One manual journal and its lines.",
            {"journal_id": TEXT},
            journal,
        ),
        Tool(
            "get_monthly_pl",
            "An entity's monthly P&L rows for one local account.",
            {"entity": TEXT, "account": TEXT},
            monthly_pl,
        ),
        Tool(
            "get_trial_balance_rows",
            "An entity's trial-balance rows for one local account.",
            {"entity": TEXT, "account": TEXT},
            trial_balance_rows,
        ),
        Tool(
            "get_mapping_row",
            "The mapping-file row for one local account.",
            {"entity": TEXT, "local_code": TEXT},
            mapping_row,
        ),
        Tool(
            "list_group_accounts",
            "Every account in the group chart of accounts.",
            {},
            group_accounts,
        ),
        Tool(
            "get_intercompany",
            "Both sides' rows for one intercompany document.",
            {"doc_ref": TEXT},
            intercompany,
        ),
        Tool(
            "get_group_policies",
            "The group accounting policies, line by line.",
            {},
            group_policies,
        ),
        Tool(
            "get_issues",
            "Issues the engine raised whose detail mentions a reference.",
            {"reference": TEXT},
            issues_mentioning,
        ),
    )
}


def tool_definitions() -> list[dict[str, Any]]:
    return [TOOLS[name].definition() for name in sorted(TOOLS)]


def run_tool(ctx: ReviewContext, name: str, args: Any) -> tuple[str, bool]:
    """Returns (JSON text, is_error). A bad call is an error result, never a crash."""
    tool = TOOLS.get(name)
    if tool is None:
        return f"unknown tool {name!r}", True
    expected = set(tool.properties)
    if not isinstance(args, dict) or set(args) != expected:
        return f"{name} takes exactly {sorted(expected)}", True
    if not all(isinstance(value, str) for value in args.values()):
        return f"{name} arguments must be text", True
    result = tool.handler(ctx, args)
    return json.dumps(result, sort_keys=True, ensure_ascii=False), False
