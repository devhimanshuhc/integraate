from pathlib import Path

import pytest

from consolidation.pack import DataPackError, find_strict_problems, load_pack


def test_delivered_pack_loads_without_issues() -> None:
    pack = load_pack()

    assert pack.issues == ()
    assert len(pack.run_manifest["inputs"]) == 15
    assert all(entry["matches_delivery"] for entry in pack.run_manifest["inputs"])


def test_changed_file_is_flagged_and_used_as_found(data_copy: Path, edit_input) -> None:
    edit_input("fx_rates.csv", "1.2530", "1.2531")

    pack = load_pack(data_copy)

    assert [(i.rule, str(i.sources[0])) for i in pack.issues] == [
        ("pack.differs_from_delivery", "fx_rates.csv")
    ]
    assert b"1.2531" in pack.contents["fx_rates.csv"]


def test_unlisted_file_is_flagged_and_not_read(data_copy: Path) -> None:
    (data_copy / "notes.txt").write_text("hello")

    pack = load_pack(data_copy)

    assert [(i.rule, str(i.sources[0])) for i in pack.issues] == [
        ("pack.unlisted_file", "notes.txt")
    ]
    assert "notes.txt" not in pack.contents


def test_ds_store_is_ignored(data_copy: Path) -> None:
    (data_copy / ".DS_Store").write_bytes(b"\x00")

    assert load_pack(data_copy).issues == ()
    assert find_strict_problems(data_copy) == []


def test_missing_listed_file_halts(data_copy: Path) -> None:
    (data_copy / "tb_uk.csv").unlink()

    with pytest.raises(DataPackError, match="tb_uk.csv"):
        load_pack(data_copy)


def test_strict_check_passes_on_delivered_pack() -> None:
    assert find_strict_problems() == []


def test_strict_check_reports_added_changed_and_missing(
    data_copy: Path, edit_input
) -> None:
    (data_copy / "receipts").mkdir()
    edit_input("fx_rates.csv", "1.2530", "1.2531")
    (data_copy / "tb_uk.csv").unlink()

    assert find_strict_problems(data_copy) == [
        "added: receipts",
        "missing: tb_uk.csv",
        "changed: fx_rates.csv",
    ]
