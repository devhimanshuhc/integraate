"""Loader for review/overrides.json: human decisions bound to the content they target.

A malformed file halts the run. An override whose target content has changed since it
was written is ignored and flagged as stale. Print a target block to paste with:

    uv run python -m consolidation.load.overrides mapping UK 2310
"""

import argparse
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from consolidation.load.fields import parse_decimal, parse_iso_date
from consolidation.load.inputs import Inputs, load_inputs
from consolidation.load.json_lines import key_lines, require_keys
from consolidation.load.reference import RATE_TYPES
from consolidation.model import Action, InputFormatError, Issue, SourceRef
from consolidation.pack import (
    REPO_ROOT,
    decode_text,
    display_path,
    load_pack,
    sha256_hex,
)

DEFAULT_OVERRIDES = REPO_ROOT / "review" / "overrides.json"
TARGET_FIELDS = {
    "journal": ("id",),
    "mapping": ("entity", "local_code"),
    "rate": ("base", "quote", "rate_type", "as_of"),
}
# The review agent may target journals and mappings, and judge an intercompany
# document; it never targets a rate.
AGENT_TARGET_FIELDS = {
    "journal": TARGET_FIELDS["journal"],
    "mapping": TARGET_FIELDS["mapping"],
    "intercompany": ("doc_ref",),
}
JOURNAL_DECISIONS = ("post", "hold", "reject")
OVERRIDE_KEYS = {"target", "decision", "reviewer", "reason", "date"}
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class OverrideTarget:
    kind: str
    key: tuple[str, ...]
    target_sha256: str | None

    def describe(self) -> str:
        return f"{self.kind} {' / '.join(self.key)}"

    def to_json(self) -> dict[str, str | None]:
        names = {**AGENT_TARGET_FIELDS, **TARGET_FIELDS}[self.kind]
        fields = dict(zip(names, self.key, strict=True))
        return {"kind": self.kind, **fields, "target_sha256": self.target_sha256}


@dataclass(frozen=True)
class Override:
    target: OverrideTarget
    decision: str
    reviewer: str
    reason: str
    date: date
    source: SourceRef
    agent_decision: str | None = None


@dataclass(frozen=True)
class LoadedOverrides:
    overrides: tuple[Override, ...]
    file: str | None
    sha256: str | None


NO_OVERRIDES = LoadedOverrides((), None, None)


def text_field(item: dict[str, Any], field: str, where: str) -> str:
    value = item[field]
    if not isinstance(value, str) or not value.strip():
        raise InputFormatError(f"{where}: {field} must be non-empty text")
    return value


def parse_target(
    raw: Any, where: str, kinds: dict[str, tuple[str, ...]] = TARGET_FIELDS
) -> OverrideTarget:
    kind = raw.get("kind") if isinstance(raw, dict) else None
    if kind not in kinds:
        raise InputFormatError(f"{where}: target kind must be one of {list(kinds)}")
    fields = kinds[kind]
    target = require_keys(
        raw, {"kind", "target_sha256", *fields}, set(), f"{where} target"
    )
    digest = target["target_sha256"]
    if digest is not None and not (
        isinstance(digest, str) and SHA256.fullmatch(digest)
    ):
        raise InputFormatError(f"{where}: target_sha256 must be null or 64 hex digits")
    key = tuple(text_field(target, field, f"{where} target") for field in fields)
    if kind == "rate" and key[2] not in RATE_TYPES:
        raise InputFormatError(f"{where}: rate_type must be one of {RATE_TYPES}")
    return OverrideTarget(kind, key, digest)


def check_decision(kind: str, decision: str, where: str) -> None:
    if kind == "journal" and decision not in JOURNAL_DECISIONS:
        raise InputFormatError(
            f"{where}: journal decision must be one of {JOURNAL_DECISIONS}"
        )
    if kind == "rate" and parse_decimal(decision, f"{where} decision") <= 0:
        raise InputFormatError(f"{where}: rate decision must be a positive rate")


def parse_override(raw: Any, line: int, file: str) -> Override:
    where = f"{file}:{line}"
    item = require_keys(raw, OVERRIDE_KEYS, set(), where)
    target = parse_target(item["target"], where)
    decision = text_field(item, "decision", where)
    check_decision(target.kind, decision, where)
    return Override(
        target=target,
        decision=decision,
        reviewer=text_field(item, "reviewer", where),
        reason=text_field(item, "reason", where),
        date=parse_iso_date(text_field(item, "date", where), f"{where} date"),
        source=SourceRef(file, line),
    )


def parse_overrides(text: str, file: str) -> tuple[Override, ...]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise InputFormatError(f"{file}: not valid JSON ({error})") from error
    entries = require_keys(data, {"overrides"}, set(), file)["overrides"]
    if not isinstance(entries, list):
        raise InputFormatError(f"{file}: 'overrides' must be a list")
    lines = text.splitlines()
    starts = key_lines(lines, "target", 1, len(lines) + 1)
    if len(starts) != len(entries):
        raise InputFormatError(
            f"{file}: {len(entries)} overrides parsed, "
            f"{len(starts)} 'target' lines found"
        )
    overrides = tuple(
        parse_override(raw, line, file)
        for raw, line in zip(entries, starts, strict=True)
    )
    keys = [(o.target.kind, o.target.key) for o in overrides]
    if len(set(keys)) != len(keys):
        raise InputFormatError(f"{file}: two overrides name the same target")
    return overrides


def load_overrides(path: Path = DEFAULT_OVERRIDES) -> LoadedOverrides:
    file = display_path(path)
    if not path.is_file():
        raise InputFormatError(f"overrides file {file} not found")
    data = path.read_bytes()
    return LoadedOverrides(
        parse_overrides(decode_text(data, file), file), file, sha256_hex(data)
    )


def content_sha256(content: Any) -> str:
    canonical = json.dumps(
        content, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def target_content(inputs: Inputs, kind: str, key: tuple[str, ...]) -> Any:
    if kind == "mapping":
        entity, local_code = key
        found = [
            {
                "entity": m.entity,
                "local_code": m.local_code,
                "local_name": m.local_name,
                "group_code": m.group_code,
            }
            for m in inputs.mappings.get(entity, ())
            if m.local_code == local_code
        ]
    elif kind == "intercompany":
        found = [
            {
                "reporting_entity": d.reporting_entity,
                "counterparty": d.counterparty,
                "doc_ref": d.doc_ref,
                "doc_date": d.doc_date.isoformat(),
                "doc_currency": d.doc_currency,
                "doc_amount": str(d.doc_amount),
                "booked_currency": d.booked_currency,
                "booked_amount": str(d.booked_amount),
            }
            for d in inputs.intercompany
            if d.doc_ref == key[0]
        ]
    else:
        found = [
            {
                "base": r.base,
                "quote": r.quote,
                "rate_type": r.rate_type,
                "rate": str(r.rate),
                "as_of": r.as_of,
            }
            for r in inputs.fx_rates
            if (r.base, r.quote, r.rate_type, r.as_of) == key
        ]
    return found or None


def current_target(inputs: Inputs, kind: str, key: tuple[str, ...]) -> OverrideTarget:
    if kind == "journal":
        hashes = [
            j.content_sha256 for j in inputs.journals.journals if j.journal_id == key[0]
        ]
        digest = (
            hashes[0]
            if len(hashes) == 1
            else content_sha256(hashes)
            if hashes
            else None
        )
        return OverrideTarget(kind, key, digest)
    content = target_content(inputs, kind, key)
    return OverrideTarget(
        kind, key, None if content is None else content_sha256(content)
    )


def stale_issue(override: Override) -> Issue:
    target = override.target
    detail = (
        f"{target.describe()} has changed since {override.reviewer} wrote this "
        f"override on {override.date}; override ignored"
    )
    return Issue("override.stale", Action.FLAGGED, (override.source,), detail)


def unused_issue(override: Override) -> Issue:
    detail = (
        f"{override.target.describe()} -> {override.decision} "
        f"({override.reviewer}, {override.date}): no rule in this run used it"
    )
    return Issue("override.unused", Action.FLAGGED, (override.source,), detail)


def split_stale(
    loaded: LoadedOverrides, inputs: Inputs
) -> tuple[tuple[Override, ...], list[Issue]]:
    current, stale = [], []
    for override in loaded.overrides:
        target = override.target
        if current_target(inputs, target.kind, target.key) == target:
            current.append(override)
        else:
            stale.append(stale_issue(override))
    return tuple(current), stale


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="consolidation.load.overrides")
    parser.add_argument("kind", choices=list(TARGET_FIELDS))
    parser.add_argument("key", nargs="+")
    args = parser.parse_args(argv)
    if len(args.key) != len(TARGET_FIELDS[args.kind]):
        parser.error(f"{args.kind} needs: {' '.join(TARGET_FIELDS[args.kind])}")
    target = current_target(load_inputs(load_pack()), args.kind, tuple(args.key))
    print(json.dumps(target.to_json(), indent=2))


if __name__ == "__main__":
    main()
