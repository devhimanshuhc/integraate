"""Which control figures a group account feeds, for an issue's `affects`."""

from consolidation.controls import CONTROL_FIGURE_KEYS
from consolidation.load.reference import Entity, GroupAccount

MONETARY_FIGURES = tuple(key for key in CONTROL_FIGURE_KEYS if key != "journals")
PROFIT_FIGURES = ("group_profit", "profit_owners", "total_equity")


def figures_touched(account: GroupAccount, entity: Entity) -> set[str]:
    touched: set[str] = set()
    if account.account_type == "Revenue":
        touched.add("group_revenue")
    if account.statement == "PL":
        touched.update(PROFIT_FIGURES)
        if entity.ownership is not None and entity.ownership < 1:
            touched.update(("profit_nci", "nci_closing"))
    if account.account_type == "Asset":
        touched.add("total_assets")
    if account.account_type == "Equity":
        touched.add("total_equity")
    return touched


def ordered(figures: set[str]) -> tuple[str, ...]:
    return tuple(key for key in CONTROL_FIGURE_KEYS if key in figures)
