"""The 12 control figures the PDF appendix requires, under its exact key names."""

from collections.abc import Mapping

CONTROL_FIGURE_KEYS = (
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


class ControlFiguresError(Exception):
    pass


def require_exact_keys(figures: Mapping[str, object]) -> None:
    missing = [key for key in CONTROL_FIGURE_KEYS if key not in figures]
    extra = sorted(set(figures) - set(CONTROL_FIGURE_KEYS))
    if missing or extra:
        raise ControlFiguresError(
            f"control figures need exactly the {len(CONTROL_FIGURE_KEYS)} appendix "
            f"keys; missing {missing}, extra {extra}"
        )
