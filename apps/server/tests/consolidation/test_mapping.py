import json
from pathlib import Path

from consolidation.accounts import AccountResolver, mapping_overrides
from consolidation.load.inputs import load_inputs
from consolidation.load.overrides import current_target, load_overrides
from consolidation.mapping import applied_mapping_overrides, map_trial_balances
from consolidation.pack import load_pack

INPUTS = load_inputs(load_pack())


def uk_2310_override(tmp_path: Path, decision: str) -> Path:
    entry = {
        "target": current_target(INPUTS, "mapping", ("UK", "2310")).to_json(),
        "decision": decision,
        "reviewer": "Test Reviewer",
        "reason": "test reason",
        "date": "2026-12-05",
    }
    path = tmp_path / "overrides.json"
    path.write_text(json.dumps({"overrides": [entry]}, indent=2))
    return path


def test_every_delivered_line_maps_and_only_2310_is_flagged() -> None:
    mapped = map_trial_balances(INPUTS, AccountResolver(INPUTS, {}))

    assert {e: len(lines) for e, lines in mapped.lines.items()} == {
        "US": 25,
        "UK": 23,
        "IN": 20,
    }
    assert [(i.rule, i.action, str(i.sources[0])) for i in mapped.issues] == [
        ("mapping.name_matches_other_group_account", "flagged", "map_uk.csv:12")
    ]
    assert mapped.issues[0].amount == -180000
    assert "group_revenue" in mapped.issues[0].affects


def test_mapped_lines_carry_tb_mapping_and_chart_rows() -> None:
    mapped = map_trial_balances(INPUTS, AccountResolver(INPUTS, {}))
    debtors = next(line for line in mapped.lines["UK"] if line.account == "1100")

    assert debtors.group_account == "1200"
    assert [str(s) for s in debtors.sources] == [
        "tb_uk.csv:4",
        "map_uk.csv:4",
        "group_coa.csv:3",
    ]


def test_group_code_entities_map_without_a_file() -> None:
    mapped = map_trial_balances(INPUTS, AccountResolver(INPUTS, {}))

    assert all(line.group_account == line.account for line in mapped.lines["US"])


def test_override_remaps_and_the_finding_stays_listed(tmp_path: Path) -> None:
    overrides = load_overrides(uk_2310_override(tmp_path, "2300")).overrides
    resolver = AccountResolver(INPUTS, mapping_overrides(overrides))

    mapped = map_trial_balances(INPUTS, resolver)
    applied = applied_mapping_overrides(INPUTS, resolver)

    deferred = next(line for line in mapped.lines["UK"] if line.account == "2310")
    assert deferred.group_account == "2300"
    [finding] = mapped.issues
    assert (finding.rule, finding.action, str(finding.sources[0])) == (
        "mapping.name_matches_other_group_account",
        "assumed",
        "map_uk.csv:12",
    )
    assert "corrected to 2300" in finding.detail
    assert [(i.rule, i.action) for i in applied] == [("override.applied", "assumed")]
    assert "resolves mapping.name_matches_other_group_account" in applied[0].detail


def test_unmapped_code_is_left_out_not_guessed(data_copy: Path, edit_input) -> None:
    edit_input("map_uk.csv", "7100,Rent,6200\r\n", "")

    inputs = load_inputs(load_pack(data_copy))
    mapped = map_trial_balances(inputs, AccountResolver(inputs, {}))

    assert "7100" not in {line.account for line in mapped.lines["UK"]}
    unmapped = [i for i in mapped.issues if i.rule == "mapping.unmapped"]
    assert [(str(i.sources[0]), i.action, i.amount) for i in unmapped] == [
        ("tb_uk.csv:20", "blocked", 310000)
    ]


def test_code_mapped_outside_the_chart_is_left_out(data_copy: Path, edit_input) -> None:
    edit_input("map_uk.csv", "7100,Rent,6200", "7100,Rent,6299")

    inputs = load_inputs(load_pack(data_copy))
    mapped = map_trial_balances(inputs, AccountResolver(inputs, {}))

    assert [i.rule for i in mapped.issues if i.rule.startswith("mapping.unknown")] == [
        "mapping.unknown_group_account"
    ]
