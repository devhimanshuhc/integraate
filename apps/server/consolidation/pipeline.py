from dataclasses import dataclass
from pathlib import Path
from typing import Any

from consolidation.acquisition_checks import cross_check
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import load_inputs
from consolidation.model import Issue
from consolidation.pack import load_pack
from consolidation.tb_checks import check_tb_balances

ENGINE_STAGE = "step 2: inputs loaded and checked; no statements yet"


@dataclass(frozen=True)
class RunResult:
    run_manifest: dict[str, Any]
    issues: tuple[Issue, ...]


def run(data_dir: Path) -> RunResult:
    pack = load_pack(data_dir)
    inputs = load_inputs(pack)
    note = parse_acquisition_note(pack.text("acquisition_note.md"))
    issues = sorted(
        (
            *pack.issues,
            *check_tb_balances(inputs.trial_balances),
            *cross_check(note, inputs),
        ),
        key=Issue.sort_key,
    )
    run_manifest = {
        **pack.run_manifest,
        "engine_stage": ENGINE_STAGE,
        "loaded": inputs.counts(),
    }
    return RunResult(run_manifest, tuple(issues))
