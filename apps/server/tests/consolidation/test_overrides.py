import json
from pathlib import Path
from typing import Any

import pytest

from consolidation.__main__ import EXIT_HALTED, main
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import (
    current_target,
    load_overrides,
    split_stale,
)
from consolidation.model import InputFormatError
from consolidation.pack import load_pack

INPUTS = load_inputs(load_pack())
MAPPING_TARGET = current_target(INPUTS, "mapping", ("UK", "2310")).to_json()
JOURNAL_TARGET = current_target(INPUTS, "journal", ("JE-012",)).to_json()
RATE_TARGET = current_target(
    INPUTS, "rate", ("GBP", "SGD", "closing", "2024-12-31")
).to_json()


def entry(target: dict[str, Any], decision: str, **changes: Any) -> dict[str, Any]:
    return {
        "target": target,
        "decision": decision,
        "reviewer": "Test Reviewer",
        "reason": "test reason",
        "date": "2026-12-05",
        **changes,
    }


def write_overrides(tmp_path: Path, entries: list[Any]) -> Path:
    path = tmp_path / "overrides.json"
    path.write_text(json.dumps({"overrides": entries}, indent=2))
    return path


def test_repo_overrides_file_loads() -> None:
    loaded = load_overrides()

    assert loaded.file == "review/overrides.json"
    assert len(loaded.sha256) == 64


def test_each_kind_loads_with_its_source_line(tmp_path: Path) -> None:
    path = write_overrides(
        tmp_path,
        [
            entry(MAPPING_TARGET, "2300"),
            entry(JOURNAL_TARGET, "post"),
            entry(RATE_TARGET, "1.7000"),
        ],
    )

    overrides = load_overrides(path).overrides
    lines = path.read_text().splitlines()

    assert [(o.target.kind, o.decision) for o in overrides] == [
        ("mapping", "2300"),
        ("journal", "post"),
        ("rate", "1.7000"),
    ]
    assert all('"target": {' in lines[o.source.line - 1] for o in overrides)


def test_missing_rate_hashes_to_null_and_journal_to_its_content_hash() -> None:
    journal = next(j for j in INPUTS.journals.journals if j.journal_id == "JE-012")

    assert RATE_TARGET["target_sha256"] is None
    assert JOURNAL_TARGET["target_sha256"] == journal.content_sha256


@pytest.mark.parametrize(
    "bad",
    [
        {k: v for k, v in entry(JOURNAL_TARGET, "post").items() if k != "reviewer"},
        entry(JOURNAL_TARGET, "post", reason="   "),
        entry(JOURNAL_TARGET, "post", date="05/12/2026"),
        entry({**JOURNAL_TARGET, "kind": "account"}, "post"),
        entry(JOURNAL_TARGET, "approve"),
        entry(RATE_TARGET, "-1.7"),
        entry({**RATE_TARGET, "rate_type": "forward"}, "1.7"),
        entry({**JOURNAL_TARGET, "target_sha256": "not-a-hash"}, "post"),
        entry(JOURNAL_TARGET, "post", approved_by="someone"),
    ],
    ids=[
        "no reviewer",
        "blank reason",
        "non-ISO date",
        "unknown kind",
        "bad journal decision",
        "negative rate",
        "unknown rate type",
        "malformed hash",
        "extra key",
    ],
)
def test_malformed_override_halts(tmp_path: Path, bad: dict[str, Any]) -> None:
    with pytest.raises(InputFormatError):
        load_overrides(write_overrides(tmp_path, [bad]))


def test_two_overrides_for_one_target_halt(tmp_path: Path) -> None:
    path = write_overrides(
        tmp_path, [entry(JOURNAL_TARGET, "post"), entry(JOURNAL_TARGET, "hold")]
    )

    with pytest.raises(InputFormatError, match="same target"):
        load_overrides(path)


@pytest.mark.parametrize("text", ["not json", '{"overrides": {}}', "[]"])
def test_malformed_file_halts(tmp_path: Path, text: str) -> None:
    path = tmp_path / "overrides.json"
    path.write_text(text)

    with pytest.raises(InputFormatError):
        load_overrides(path)


def test_missing_file_halts(tmp_path: Path) -> None:
    with pytest.raises(InputFormatError, match="not found"):
        load_overrides(tmp_path / "nope.json")


def test_override_goes_stale_when_its_target_changes(
    tmp_path: Path, data_copy: Path, edit_input
) -> None:
    loaded = load_overrides(write_overrides(tmp_path, [entry(MAPPING_TARGET, "2300")]))
    current, stale = split_stale(loaded, INPUTS)
    assert (len(current), stale) == (1, [])

    edit_input("map_uk.csv", "2310,Deferred income,4100", "2310,Deferred income,2300")
    current, stale = split_stale(loaded, load_inputs(load_pack(data_copy)))

    assert current == ()
    assert [i.rule for i in stale] == ["override.stale"]
    assert stale[0].sources == (loaded.overrides[0].source,)


def test_missing_rate_override_goes_stale_once_the_rate_appears(
    tmp_path: Path, data_copy: Path, edit_input
) -> None:
    loaded = load_overrides(write_overrides(tmp_path, [entry(RATE_TARGET, "1.7000")]))
    edit_input(
        "fx_rates.csv",
        "GBP,SGD,average,1.7120,FY2024,SGD per 1 GBP",
        "GBP,SGD,average,1.7120,FY2024,SGD per 1 GBP\r\n"
        "GBP,SGD,closing,1.7300,2024-12-31,SGD per 1 GBP",
    )

    current, stale = split_stale(loaded, load_inputs(load_pack(data_copy)))

    assert (current, [i.rule for i in stale]) == ((), ["override.stale"])


def test_run_applies_current_overrides_and_reports_stale_ones(tmp_path: Path) -> None:
    stale_target = {**JOURNAL_TARGET, "target_sha256": "0" * 64}
    path = write_overrides(
        tmp_path, [entry(MAPPING_TARGET, "2300"), entry(stale_target, "post")]
    )
    output_dir = tmp_path / "out"

    args = ["--overrides", str(path), "--no-agent", "--output", str(output_dir)]
    assert main(args) == 0

    issues = json.loads((output_dir / "issues.json").read_text())
    manifest = json.loads((output_dir / "run_manifest.json").read_text())
    override_rules = sorted(
        i["rule"] for i in issues if i["rule"].startswith("override.")
    )
    assert override_rules == ["override.applied", "override.stale"]
    assert (manifest["overrides"]["count"], manifest["overrides"]["stale"]) == (2, 1)


def test_malformed_overrides_halt_the_run(tmp_path: Path) -> None:
    path = write_overrides(tmp_path, [entry(JOURNAL_TARGET, "approve")])

    exit_code = main(["--overrides", str(path), "--output", str(tmp_path / "o")])

    assert exit_code == EXIT_HALTED
