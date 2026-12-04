"""Integrity checks for the data pack.

Strict (pre-commit only): uv run --project apps/server python validation/data_guard.py halts unless the pack is exactly the
15 files the PDF lists, byte-for-byte as delivered.
Lenient (engine): load_pack() halts only when a listed file is missing; any other difference
becomes an issue and is recorded in the run manifest.
"""

import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BUNDLE = Path(__file__).resolve().parent.parent / "docs" / "Northwind_TakeHome_v2"
DATA = BUNDLE / "data"
MANIFEST = BUNDLE / "data.sha256"

# The file list from section 2 of AI_Agentic_Engineer_TakeHome_v2.pdf. Only these names are ever opened.
DATA_FILES = (
    "entities.csv",
    "tb_us.csv",
    "tb_uk.csv",
    "tb_in.csv",
    "in_pl_monthly.csv",
    "group_coa.csv",
    "map_uk.csv",
    "map_in.csv",
    "intercompany.csv",
    "subledger_controls.csv",
    "acquisition_note.md",
    "group_policies.md",
    "fx_rates.csv",
    "prior_year_group.csv",
    "adjustments.json",
)


IGNORED_NAMES = frozenset({".DS_Store"})


class DataPackError(Exception):
    pass


@dataclass(frozen=True)
class LoadedPack:
    contents: dict[str, bytes]
    run_manifest: dict[str, Any]
    issues: list[dict[str, Any]]


def data_path(name: str) -> Path:
    if name not in DATA_FILES:
        raise DataPackError(f"{name} is not a data file listed in the PDF")
    return DATA / name


def read_manifest() -> dict[str, str]:
    entries = {}
    for line in MANIFEST.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        entries[name] = digest
    return entries


def sha256(name: str) -> str:
    return hashlib.sha256(data_path(name).read_bytes()).hexdigest()


def unlisted_names() -> list[str]:
    return sorted(set(os.listdir(DATA)) - set(DATA_FILES) - IGNORED_NAMES)


def find_problems() -> list[str]:
    manifest = read_manifest()
    if sorted(manifest) != sorted(DATA_FILES):
        return [f"manifest lists {sorted(manifest)}, expected the {len(DATA_FILES)} PDF files"]

    present = set(os.listdir(DATA))
    problems = [f"added: {name}" for name in unlisted_names()]
    problems += [f"missing: {name}" for name in DATA_FILES if name not in present]
    problems += [
        f"changed: {name}" for name in DATA_FILES if name in present and sha256(name) != manifest[name]
    ]
    return problems


def verify_data_pack() -> None:
    problems = find_problems()
    if problems:
        raise DataPackError("data pack is not as delivered:\n  " + "\n  ".join(problems))


def pack_issue(name: str, detail: str) -> dict[str, Any]:
    return {
        "file": name,
        "line": None,
        "amount": None,
        "currency": None,
        "action": "flagged",
        "rule": "data_pack_differs_from_delivery",
        "detail": detail,
    }


def load_pack() -> LoadedPack:
    missing = [name for name in DATA_FILES if not data_path(name).is_file()]
    if missing:
        raise DataPackError("missing listed input file(s): " + ", ".join(missing))

    manifest = read_manifest()
    contents = {name: data_path(name).read_bytes() for name in DATA_FILES}
    inputs = []
    issues = []
    for name, data in contents.items():
        digest = hashlib.sha256(data).hexdigest()
        expected = manifest.get(name)
        inputs.append(
            {"file": name, "sha256": digest, "delivered_sha256": expected, "matches_delivery": digest == expected}
        )
        if digest != expected:
            issues.append(pack_issue(name, f"sha256 {digest} differs from delivered {expected}; used as found"))
    unlisted = unlisted_names()
    issues += [pack_issue(name, "file not listed in the PDF; not read") for name in unlisted]
    run_manifest = {"delivery_manifest": MANIFEST.name, "inputs": inputs, "unlisted_files": unlisted}
    return LoadedPack(contents, run_manifest, issues)


def main() -> None:
    try:
        verify_data_pack()
    except DataPackError as error:
        sys.exit(f"HALT: {error}")
    print(f"data pack OK: {len(DATA_FILES)} files match {MANIFEST.name}, nothing added")


if __name__ == "__main__":
    main()
