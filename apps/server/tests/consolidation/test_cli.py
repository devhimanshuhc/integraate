from pathlib import Path

import pytest

from consolidation.__main__ import EXIT_HALTED, main
from consolidation.write import OUTPUT_FILES


def run_cli(data_dir: Path | None, output_dir: Path) -> int:
    data_args = [] if data_dir is None else ["--data", str(data_dir)]
    return main([*data_args, "--output", str(output_dir)])


def test_writes_only_issues_and_manifest_at_this_stage(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"

    assert run_cli(None, output_dir) == 0
    assert sorted(p.name for p in output_dir.iterdir()) == [
        "issues.json",
        "run_manifest.json",
    ]


def test_removes_stale_outputs_but_keeps_other_files(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    (output_dir / "control_figures_hc.json").write_text("stale")
    (output_dir / "notes.md").write_text("not ours")

    run_cli(None, output_dir)

    assert not (output_dir / "control_figures_hc.json").exists()
    assert (output_dir / "notes.md").read_text() == "not ours"


def test_two_runs_are_byte_identical(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"

    run_cli(None, first)
    run_cli(None, second)

    for name in ("issues.json", "run_manifest.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_missing_input_halts_and_leaves_no_outputs(
    data_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_dir = tmp_path / "out"
    run_cli(data_copy, output_dir)
    (data_copy / "tb_in.csv").unlink()

    assert run_cli(data_copy, output_dir) == EXIT_HALTED
    assert not any((output_dir / name).exists() for name in OUTPUT_FILES)
    assert "HALT: missing listed input file(s): tb_in.csv" in capsys.readouterr().err


def test_changed_input_is_reported_not_halted(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    output_dir = tmp_path / "out"
    edit_input(
        "tb_in.csv",
        "IN-SC,Equity share capital,FY25 YTD,250000000.00",
        "IN-SC,Equity share capital,FY25 YTD,250000001.00",
    )

    assert run_cli(data_copy, output_dir) == 0
    issues = (output_dir / "issues.json").read_text()
    assert '"rule": "pack.differs_from_delivery"' in issues
    assert '"rule": "note.vs_acquiree_tb"' in issues
    assert '"rule": "tb.balances"' in issues
