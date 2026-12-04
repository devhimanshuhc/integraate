from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.acquisition_checks import cross_check
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import load_overrides, split_stale, unused_issue
from consolidation.model import Issue
from consolidation.pack import load_pack
from consolidation.tb_checks import check_tb_balances

ENGINE_STAGE = "step 3 in progress: overrides loaded, not yet applied; no statements"


@dataclass(frozen=True)
class RunResult:
    run_manifest: dict[str, Any]
    issues: tuple[Issue, ...]


def run(data_dir: Path, overrides_path: Path) -> RunResult:
    pack = load_pack(data_dir)
    inputs = load_inputs(pack)
    loaded_overrides = load_overrides(overrides_path)
    current_overrides, stale = split_stale(loaded_overrides, inputs)
    note = parse_acquisition_note(pack.text("acquisition_note.md"))
    issues = sorted(
        (
            *pack.issues,
            *check_tb_balances(inputs.trial_balances),
            *cross_check(note, inputs),
            *stale,
            *(unused_issue(override) for override in current_overrides),
        ),
        key=Issue.sort_key,
    )
    run_manifest = {
        **pack.run_manifest,
        "engine_stage": ENGINE_STAGE,
        "loaded": inputs.counts(),
        "overrides": {
            "file": loaded_overrides.file,
            "sha256": loaded_overrides.sha256,
            "count": len(loaded_overrides.overrides),
            "stale": len(stale),
        },
    }
    return RunResult(run_manifest, tuple(issues))
