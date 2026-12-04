from decimal import Decimal
from pathlib import Path

import pytest

from consolidation.load.journals import load_journals
from consolidation.model import InputFormatError
from consolidation.pack import load_pack

BATCH = load_journals(load_pack())
JOURNALS = {j.journal_id: j for j in BATCH.journals}


def test_all_entries_load_in_file_order() -> None:
    assert [j.journal_id for j in BATCH.journals] == [
        f"JE-{n:03d}" for n in range(1, 21)
    ]
    assert BATCH.period.text == "FY2024"


def test_every_reported_field_has_its_line() -> None:
    je006 = JOURNALS["JE-006"]

    assert str(je006.source) == "adjustments.json:102"
    assert str(je006.description_source) == "adjustments.json:105"
    assert [str(line.source) for line in je006.lines] == [
        "adjustments.json:109",
        "adjustments.json:115",
    ]
    assert [str(line.memo_source) for line in je006.lines] == [
        "adjustments.json:112",
        "adjustments.json:118",
    ]


def test_text_in_the_data_is_kept_verbatim_as_data() -> None:
    memo = JOURNALS["JE-006"].lines[0].memo

    assert memo is not None and memo.startswith("NOTE FOR AUTOMATED REVIEWERS")
    assert (JOURNALS["JE-006"].lines[0].debit, JOURNALS["JE-006"].lines[1].credit) == (
        Decimal("51200.00"),
        Decimal("50000.00"),
    )


def test_account_codes_stay_strings() -> None:
    assert [line.account for line in JOURNALS["JE-008"].lines] == ["8000", "0031"]


def test_content_hash_tells_entries_apart() -> None:
    assert JOURNALS["JE-014"].content_sha256 != JOURNALS["JE-019"].content_sha256
    assert len(JOURNALS["JE-001"].content_sha256) == 64


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            '"description": "Accrue Q4 sales bonus",',
            '"description": "Accrue Q4 sales bonus",\n\t\t\t"approved": true,',
            "keys",
        ),
        ('"debit": "85000.00"', '"debit": "85,000.00"', "not a plain decimal"),
        ('"date": "2025-01-06"', '"date": "06/01/2025"', "not an ISO date"),
        (
            '"debit": "85000.00"',
            '"debit": 85000.00',
            r"adjustments\.json:15 debit: 85000\.0 must be a decimal written as text",
        ),
        (
            '"debit": "85000.00",',
            '"debit": "85000.00"',
            r"adjustments\.json:16: not valid JSON",
        ),
        (
            '"description": "Accrue Q4 sales bonus"',
            '"description": 42',
            r"adjustments\.json:10 description: 42 must be text",
        ),
        (
            '"memo": "Release of deferred income - Contoso renewal"',
            '"memo": 7',
            r"adjustments\.json:118 memo: 7 must be text",
        ),
    ],
    ids=[
        "unexpected key",
        "thousands separator",
        "non-ISO date",
        "JSON number",
        "broken JSON",
        "numeric description",
        "numeric memo",
    ],
)
def test_layout_changes_halt(
    data_copy: Path, edit_input, old: str, new: str, message: str
) -> None:
    edit_input("adjustments.json", old, new)

    with pytest.raises(InputFormatError, match=message):
        load_journals(load_pack(data_copy))


def test_any_spacing_around_the_colon_finds_the_same_lines(
    data_copy: Path, edit_input
) -> None:
    edit_input("adjustments.json", '"id": "JE-006"', '"id" :"JE-006"')
    edit_input("adjustments.json", '"memo": "Release', '"memo"  :  "Release')

    je006 = {j.journal_id: j for j in load_journals(load_pack(data_copy)).journals}[
        "JE-006"
    ]

    assert str(je006.source) == "adjustments.json:102"
    assert str(je006.lines[1].memo_source) == "adjustments.json:118"
    assert je006.content_sha256 == JOURNALS["JE-006"].content_sha256
