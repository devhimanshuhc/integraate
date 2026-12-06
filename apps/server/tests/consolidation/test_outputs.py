import csv
import io
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from consolidation.__main__ import main
from consolidation.controls import CONTROL_FIGURE_KEYS

SGD_CLOSING = "GBP,SGD,closing,1.7300,2024-12-31,SGD per 1 GBP\r\n"


def run_into(output: Path, data: Path | None = None) -> Path:
    args = ["--output", str(output)] + (["--data", str(data)] if data else [])
    assert main(args) == 0
    return output


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run_into(tmp_path_factory.mktemp("out"))


def load(output: Path, name: str) -> Any:
    return json.loads((output / name).read_text(), parse_float=Decimal)


def rows(output: Path, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO((output / name).read_text())))


def test_control_figures_have_exactly_the_appendix_keys(output: Path) -> None:
    figures = load(output, "control_figures_hc.json")

    assert sorted(figures) == sorted(CONTROL_FIGURE_KEYS)
    # JE-019 is rejected by AD-003 in review/agent_decisions.json, approved by a person.
    assert figures["journals"] == {"posted": 12, "rejected": 3, "held": 5}


def test_control_figures_match_the_recomputed_values(output: Path) -> None:
    figures = load(output, "control_figures_hc.json")

    assert figures["group_profit"] == Decimal("2831865.53")
    assert figures["goodwill_closing"] == Decimal("1375815.07")
    assert figures["nci_closing"] == Decimal("1337784.41")
    assert figures["total_equity"] == Decimal("18407219.52")
    difference = figures["intercompany_difference"]
    assert difference["total"] == Decimal("20066.42")
    assert difference["income_expense_residual"]["total"] == Decimal("1966.21")
    assert "tb_us.csv:4" in difference["sources"]


def test_intercompany_rounding_shows_only_where_parts_do_not_foot(
    output: Path,
) -> None:
    difference = load(output, "control_figures_hc.json")["intercompany_difference"]

    assert "rounding" not in difference
    assert difference["income_expense_residual"]["rounding"] == Decimal("-0.01")


def test_sgd_bank_is_null_with_a_reason(output: Path) -> None:
    sgd = load(output, "control_figures_hc.json")["sgd_bank_gbp"]

    assert sgd["value"] is None
    assert "GBP/SGD closing" in sgd["reason"] and "tb_uk.csv:3" in sgd["reason"]


def test_numbers_are_written_with_exactly_two_decimals(output: Path) -> None:
    text = (output / "control_figures_hc.json").read_text()

    assert '"group_profit": 2831865.53' in text
    assert '"profit_nci": 73474.98' in text
    assert "-0.00" not in text


def test_every_group_balance_lists_its_source_rows(output: Path) -> None:
    balances = rows(output, "consolidated_tb.csv")
    accounts = [row for row in balances if row["account_code"]]

    assert all(row["sources"] for row in accounts)
    total = sum((Decimal(row["balance_gbp"]) for row in balances), Decimal(0))
    assert total == 0
    assert balances[-1]["account_name"].startswith("Rounding")


def test_group_balances_name_the_entries_that_posted_to_them(output: Path) -> None:
    by_code = {row["account_code"]: row for row in rows(output, "consolidated_tb.csv")}

    assert by_code["7300"]["eliminations"] == "E02: -1966.21"
    assert by_code["1250"]["eliminations"] == "E01: -510774.14"
    assert by_code["1100"]["eliminations"] == ""


def test_every_elimination_line_lists_what_it_eliminates(output: Path) -> None:
    lines = rows(output, "eliminations.csv")

    assert {row["kind"] for row in lines} == {
        "ic_balances",
        "ic_income_expense",
        "opening_equity",
        "acquisition",
        "nci_translation",
    }
    assert all(row["eliminates"] for row in lines)


def test_balance_sheet_balances_and_shows_its_rounding(output: Path) -> None:
    sheet = load(output, "balance_sheet.json")

    assert sheet["balances"] is True
    equity = sheet["equity"]
    parts = sum((line["amount"] for line in equity["lines"]), Decimal(0))
    assert parts + equity.get("rounding", 0) == equity["total"]


def test_adding_the_missing_sgd_rate_changes_what_was_predicted(
    output: Path, data_copy: Path, tmp_path: Path
) -> None:
    rates = data_copy / "fx_rates.csv"
    rates.write_bytes(rates.read_bytes() + SGD_CLOSING.encode())
    before = load(output, "control_figures_hc.json")

    after = load(run_into(tmp_path / "after", data_copy), "control_figures_hc.json")

    restated = Decimal("40000") / Decimal("1.7300")
    gain = restated - Decimal("23010.00")
    assert after["sgd_bank_gbp"] == restated.quantize(Decimal("0.01"))
    for key in ("total_assets", "group_profit", "profit_owners", "total_equity"):
        # Both figures are rounded on their own, so their difference can be a cent
        # off the rounded gain (here 111.3873 moves .7358 to .1231: 111.38).
        assert abs(after[key] - before[key] - gain) <= Decimal("0.01"), key
    for key in ("profit_nci", "nci_closing", "goodwill_closing"):
        assert after[key] == before[key], key
