import json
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


def test_csv_with_a_byte_order_mark_loads(data_copy: Path, tmp_path: Path) -> None:
    path = data_copy / "tb_uk.csv"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())

    assert run_cli(data_copy, tmp_path / "out") == 0


def test_json_number_amount_halts_with_file_and_line(
    data_copy: Path, edit_input, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_input("adjustments.json", '"debit": "85000.00"', '"debit": 85000.00')

    assert run_cli(data_copy, tmp_path / "out") == EXIT_HALTED
    assert "HALT: adjustments.json:15 debit:" in capsys.readouterr().err


def test_non_utf8_file_halts_with_file_and_line(
    data_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = data_copy / "tb_uk.csv"
    path.write_bytes(path.read_bytes().replace(b"Barclays GBP", b"Barclays \xa3"))

    assert run_cli(data_copy, tmp_path / "out") == EXIT_HALTED
    assert "HALT: tb_uk.csv:2: not UTF-8 text (byte 0xa3)" in capsys.readouterr().err


def test_no_overrides_runs_on_the_data_as_given(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"

    assert main(["--no-overrides", "--output", str(output_dir)]) == 0
    manifest = json.loads((output_dir / "run_manifest.json").read_text())
    rules = [i["rule"] for i in json.loads((output_dir / "issues.json").read_text())]
    assert manifest["overrides"] == {
        "file": None,
        "sha256": None,
        "count": 0,
        "stale": 0,
    }
    assert "mapping.name_matches_other_group_account" in rules
    assert "override.applied" not in rules


def test_overrides_and_no_overrides_together_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        main(["--no-overrides", "--overrides", "x.json", "--output", str(tmp_path)])


def test_moving_the_acquisition_date_does_not_halt(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    edit_input("acquisition_note.md", "1 July 2024", "1 October 2024")
    edit_input("entities.csv", "2024-07-01", "2024-10-01")

    assert run_cli(data_copy, tmp_path / "out") == 0
