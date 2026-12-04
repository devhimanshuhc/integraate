from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.load.acquisition_note import cross_check, parse_acquisition_note
from consolidation.load.csv_rows import csv_rows
from consolidation.model import Issue
from consolidation.pack import load_pack

ENGINE_STAGE = "step 1: data pack and acquisition note only; no statements yet"


@dataclass(frozen=True)
class RunResult:
    run_manifest: dict[str, Any]
    issues: tuple[Issue, ...]


def run(data_dir: Path) -> RunResult:
    pack = load_pack(data_dir)
    note = parse_acquisition_note(pack.text("acquisition_note.md"))
    note_issues = cross_check(
        note,
        csv_rows(pack, "tb_in.csv"),
        csv_rows(pack, "map_in.csv"),
        csv_rows(pack, "in_pl_monthly.csv"),
        csv_rows(pack, "tb_us.csv"),
        csv_rows(pack, "fx_rates.csv"),
    )
    issues = sorted((*pack.issues, *note_issues), key=Issue.sort_key)
    run_manifest = {**pack.run_manifest, "engine_stage": ENGINE_STAGE}
    return RunResult(run_manifest, tuple(issues))
