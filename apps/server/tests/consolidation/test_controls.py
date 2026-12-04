import pytest

from consolidation.controls import (
    CONTROL_FIGURE_KEYS,
    ControlFiguresError,
    require_exact_keys,
)
from consolidation.write import OUTPUT_FILES

# Copied by hand from the appendix table on page 6 of
# AI_Agentic_Engineer_TakeHome_v2.pdf, so the engine's list is checked against the spec.
APPENDIX_KEYS = (
    "group_revenue",
    "group_profit",
    "profit_owners",
    "profit_nci",
    "nci_closing",
    "goodwill_closing",
    "translation_reserve_movement",
    "total_assets",
    "total_equity",
    "intercompany_difference",
    "sgd_bank_gbp",
    "journals",
)


def test_engine_keys_are_exactly_the_appendix_keys() -> None:
    assert CONTROL_FIGURE_KEYS == APPENDIX_KEYS
    assert len(set(CONTROL_FIGURE_KEYS)) == 12


def test_control_figures_file_is_named_with_initials() -> None:
    assert "control_figures_hc.json" in OUTPUT_FILES


def test_exact_keys_are_accepted() -> None:
    require_exact_keys(dict.fromkeys(APPENDIX_KEYS))


@pytest.mark.parametrize(
    "figures",
    [
        {key: None for key in APPENDIX_KEYS if key != "journals"},
        {**dict.fromkeys(APPENDIX_KEYS), "reasons": None},
        {
            **{k: None for k in APPENDIX_KEYS if k != "sgd_bank_gbp"},
            "sgd_bank": None,
        },
    ],
    ids=["missing key", "extra key", "renamed key"],
)
def test_anything_but_the_exact_keys_is_refused(figures: dict[str, None]) -> None:
    with pytest.raises(ControlFiguresError):
        require_exact_keys(figures)
