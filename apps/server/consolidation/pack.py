"""The data pack: the 15 files the PDF lists, and whether they are as delivered.

`python -m consolidation.pack` is the strict pre-commit check: it halts unless the
pack is exactly those files, byte for byte. The engine uses `load_pack`, which halts
only when a listed file is missing and reports any other difference as an issue.
"""

import codecs
import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.model import Action, InputFormatError, Issue, SourceRef

REPO_ROOT = Path(__file__).resolve().parents[3]
BUNDLE = REPO_ROOT / "docs" / "Northwind_TakeHome_v2"
DEFAULT_DATA_DIR = BUNDLE / "data"
DELIVERY_MANIFEST = BUNDLE / "data.sha256"

# Section 2 of AI_Agentic_Engineer_TakeHome_v2.pdf. Only these names are ever opened.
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
    issues: tuple[Issue, ...]

    def text(self, name: str) -> str:
        return decode_text(self.contents[name], name)


def decode_text(data: bytes, name: str) -> str:
    """UTF-8; a leading byte-order mark, as Excel writes, is accepted and dropped."""
    body = data.removeprefix(codecs.BOM_UTF8)
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as error:
        line = body[: error.start].count(b"\n") + 1
        raise InputFormatError(
            f"{name}:{line}: not UTF-8 text (byte {body[error.start]:#04x})"
        ) from error


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_delivery_manifest() -> dict[str, str]:
    entries = {}
    for line in DELIVERY_MANIFEST.read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        entries[name] = digest
    return entries


def unlisted_names(data_dir: Path) -> list[str]:
    return sorted(set(os.listdir(data_dir)) - set(DATA_FILES) - IGNORED_NAMES)


def display_path(path: Path) -> str:
    resolved = path.resolve()
    if resolved.is_relative_to(REPO_ROOT):
        return str(resolved.relative_to(REPO_ROOT))
    return str(resolved)


def changed_file_issue(name: str, digest: str, delivered: str | None) -> Issue:
    return Issue(
        rule="pack.differs_from_delivery",
        action=Action.FLAGGED,
        sources=(SourceRef(name),),
        detail=f"sha256 {digest} differs from delivered {delivered}; used as found",
    )


def unlisted_file_issue(name: str) -> Issue:
    return Issue(
        rule="pack.unlisted_file",
        action=Action.FLAGGED,
        sources=(SourceRef(name),),
        detail="file is not listed in the PDF; not read",
    )


def load_pack(data_dir: Path = DEFAULT_DATA_DIR) -> LoadedPack:
    missing = [name for name in DATA_FILES if not (data_dir / name).is_file()]
    if missing:
        raise DataPackError(
            f"missing listed input file(s) in {data_dir}: " + ", ".join(missing)
        )

    delivered = read_delivery_manifest()
    contents = {name: (data_dir / name).read_bytes() for name in DATA_FILES}
    inputs = []
    issues = []
    for name, data in contents.items():
        digest = sha256_hex(data)
        matches = digest == delivered.get(name)
        inputs.append(
            {
                "file": name,
                "sha256": digest,
                "delivered_sha256": delivered.get(name),
                "matches_delivery": matches,
            }
        )
        if not matches:
            issues.append(changed_file_issue(name, digest, delivered.get(name)))
    unlisted = unlisted_names(data_dir)
    issues += [unlisted_file_issue(name) for name in unlisted]
    run_manifest = {
        "data_dir": display_path(data_dir),
        "delivery_manifest": display_path(DELIVERY_MANIFEST),
        "inputs": inputs,
        "unlisted_files": unlisted,
    }
    return LoadedPack(contents, run_manifest, tuple(issues))


def find_strict_problems(data_dir: Path = DEFAULT_DATA_DIR) -> list[str]:
    delivered = read_delivery_manifest()
    if sorted(delivered) != sorted(DATA_FILES):
        return [f"{DELIVERY_MANIFEST.name} does not list exactly the PDF's files"]
    present = set(os.listdir(data_dir))
    problems = [f"added: {name}" for name in unlisted_names(data_dir)]
    problems += [f"missing: {name}" for name in DATA_FILES if name not in present]
    problems += [
        f"changed: {name}"
        for name in DATA_FILES
        if name in present
        and sha256_hex((data_dir / name).read_bytes()) != delivered[name]
    ]
    return problems


def main() -> None:
    problems = find_strict_problems()
    if problems:
        sys.exit("HALT: data pack is not as delivered:\n  " + "\n  ".join(problems))
    print(f"data pack OK: {len(DATA_FILES)} files match {DELIVERY_MANIFEST.name}")


if __name__ == "__main__":
    main()
