import json
from pathlib import Path

import pytest

from consolidation.__main__ import EXIT_CHECK_FAILED, EXIT_HALTED, main
from consolidation.write import OUTPUT_FILES


def run_cli(data_dir: Path | None, output_dir: Path) -> int:
    data_args = [] if data_dir is None else ["--data", str(data_dir)]
    return main([*data_args, "--output", str(output_dir)])


def test_writes_every_required_output(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"

    assert run_cli(None, output_dir) == 0
    assert sorted(p.name for p in output_dir.iterdir()) == sorted(OUTPUT_FILES)


def test_removes_stale_outputs_but_keeps_other_files(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    (output_dir / "control_figures_hc.json").write_text("stale")
    (output_dir / "notes.md").write_text("not ours")

    run_cli(None, output_dir)

    assert (output_dir / "control_figures_hc.json").read_text() != "stale"
    assert (output_dir / "notes.md").read_text() == "not ours"


def test_two_runs_are_byte_identical(tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"

    run_cli(None, first)
    run_cli(None, second)

    for name in OUTPUT_FILES:
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_missing_input_halts_and_leaves_no_outputs(
    data_copy: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output_dir = tmp_path / "out"
    run_cli(data_copy, output_dir)
    (data_copy / "tb_in.csv").unlink()

    assert run_cli(data_copy, output_dir) == EXIT_HALTED
    assert not any((output_dir / name).exists() for name in OUTPUT_FILES)
    assert (
        f"HALT: missing listed input file(s) in {data_copy}: tb_in.csv"
        in capsys.readouterr().err
    )


def test_changed_input_is_reported_not_halted(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    output_dir = tmp_path / "out"
    edit_input(
        "tb_in.csv",
        "IN-SC,Equity share capital,FY25 YTD,250000000.00",
        "IN-SC,Equity share capital,FY25 YTD,250000001.00",
    )
    edit_input(
        "tb_in.csv",
        "IN-RE,Reserves and surplus (opening 1 Apr 2024),FY25 YTD,410000000.00",
        "IN-RE,Reserves and surplus (opening 1 Apr 2024),FY25 YTD,409999999.00",
    )

    assert run_cli(data_copy, output_dir) == 0
    issues = (output_dir / "issues.json").read_text()
    assert '"rule": "pack.differs_from_delivery"' in issues
    assert '"rule": "note.vs_acquiree_tb"' in issues


def blocked_run(data_copy: Path, output_dir: Path) -> list[dict[str, object]]:
    assert run_cli(data_copy, output_dir) == EXIT_CHECK_FAILED
    assert sorted(p.name for p in output_dir.iterdir()) == [
        "issues.json",
        "run_manifest.json",
    ]
    issues: list[dict[str, object]] = json.loads(
        (output_dir / "issues.json").read_text()
    )
    return issues


def failed_checks(issues: list[dict[str, object]]) -> list[str]:
    return [str(i["detail"]) for i in issues if i["rule"] == "check.failed"]


def test_unbalanced_trial_balance_blocks_and_is_not_plugged(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    edit_input("tb_uk.csv", "-9850000.00", "-9851000.00")

    issues = blocked_run(data_copy, tmp_path / "out")

    tb = [i for i in issues if i["rule"] == "tb.balances"]
    assert [(i["action"], i["amount"]) for i in tb] == [("blocked", "-1000.00")]
    assert any(
        d.startswith("entity_nets_to_zero_before_translation: UK: off by -1000")
        for d in failed_checks(issues)
    )


def test_unmapped_account_blocks_even_when_the_trial_balance_balances(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    edit_input("tb_uk.csv", "GBP,,1240000.00", "GBP,,1235000.00")
    path = data_copy / "tb_uk.csv"
    path.write_bytes(path.read_bytes() + b"9999,Suspense,,GBP,,5000.00\r\n")

    issues = blocked_run(data_copy, tmp_path / "out")

    assert "tb.balances" not in [i["rule"] for i in issues]
    assert [i["action"] for i in issues if i["rule"] == "mapping.unmapped"] == [
        "blocked"
    ]
    assert any(
        d.startswith("entity_nets_to_zero_before_translation: UK: off by -5000")
        for d in failed_checks(issues)
    )


def test_ownership_conflict_with_the_note_blocks(
    data_copy: Path, edit_input, tmp_path: Path
) -> None:
    edit_input("entities.csv", "INR,80,", "INR,75,")

    issues = blocked_run(data_copy, tmp_path / "out")

    conflict = [i for i in issues if i["rule"] == "note.vs_entities"]
    assert [i["action"] for i in conflict] == ["blocked"]
    assert "goodwill, NCI and the split of profit" in str(conflict[0]["detail"])
    assert any(
        d.startswith("ownership_agrees_with_acquisition_note")
        for d in failed_checks(issues)
    )


@pytest.mark.parametrize("variable", ["INIT_CWD", "PWD"])
def test_relative_paths_resolve_from_where_the_command_was_typed(
    data_copy: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.delenv("INIT_CWD", raising=False)
    monkeypatch.setenv(variable, str(tmp_path))

    assert main(["--data", data_copy.name, "--output", "out"]) == 0
    assert (tmp_path / "out" / "control_figures_hc.json").is_file()


def test_missing_data_folder_names_the_folder_it_looked_in(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("INIT_CWD", str(tmp_path))

    assert main(["--data", "nowhere", "--output", "out"]) == EXIT_HALTED
    assert f"in {tmp_path / 'nowhere'}:" in capsys.readouterr().err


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

    assert main(["--no-overrides", "--no-agent", "--output", str(output_dir)]) == 0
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
