from decimal import Decimal
from pathlib import Path

from consolidation.acquisition import Acquisition, account_for
from consolidation.load.acquisition_note import parse_acquisition_note
from consolidation.load.inputs import load_inputs
from consolidation.model import Issue
from consolidation.pack import load_pack


def run(data_dir: Path | None = None) -> tuple[Acquisition | None, list[Issue]]:
    pack = load_pack(data_dir) if data_dir else load_pack()
    note = parse_acquisition_note(pack.text("acquisition_note.md"))
    return account_for(note, load_inputs(pack))


def test_goodwill_and_nci_at_acquisition_in_inr() -> None:
    acquisition, issues = run()

    assert acquisition is not None and issues == []
    assert acquisition.goodwill.value == Decimal("147600000")
    assert acquisition.nci.value == Decimal("135600000")
    assert [str(s) for s in acquisition.goodwill.sources] == [
        "acquisition_note.md:5",
        "entities.csv:4",
        "acquisition_note.md:14",
    ]


def test_ownership_comes_from_entities_not_the_note(
    data_copy: Path, edit_input
) -> None:
    edit_input("entities.csv", "INR,80,", "INR,75,")

    acquisition, _ = run(data_copy)

    assert acquisition is not None
    assert acquisition.goodwill.value == Decimal("181500000")
    assert acquisition.nci.value == Decimal("169500000")


def test_negative_goodwill_is_flagged(data_copy: Path, edit_input) -> None:
    edit_input("acquisition_note.md", "INR 690,000,000", "INR 500,000,000")

    acquisition, issues = run(data_copy)

    assert acquisition is not None
    assert acquisition.goodwill.value == Decimal("-42400000")
    assert [(i.rule, i.action) for i in issues] == [
        ("acquisition.bargain_purchase", "flagged")
    ]


def test_no_entity_acquired_on_the_note_date_is_blocked(
    data_copy: Path, edit_input
) -> None:
    edit_input("entities.csv", "2024-07-01", "2024-08-01")

    acquisition, issues = run(data_copy)

    assert acquisition is None
    assert [(i.rule, i.action) for i in issues] == [
        ("acquisition.not_accounted", "blocked")
    ]
