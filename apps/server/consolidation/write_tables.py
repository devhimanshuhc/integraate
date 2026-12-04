"""consolidated_tb.csv and eliminations.csv: every balance with its source rows.

Amounts are GBP, debit positive and credit negative, each rounded on its own.
"""

import csv
import io

from consolidation.consolidate import GroupTrialBalance
from consolidation.model import Entry
from consolidation.write_format import rounded, sources_text

TB_HEADER = (
    "account_code",
    "account_name",
    "account_type",
    "statement",
    "balance_gbp",
    "sources",
)
ELIMINATIONS_HEADER = (
    "entry",
    "kind",
    "description",
    "entity",
    "account_code",
    "amount_gbp",
    "line_sources",
    "eliminates",
)


def csv_text(header: tuple[str, ...], rows: list[list[str]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


def consolidated_tb_csv(tb: GroupTrialBalance) -> str:
    rows = [
        [
            b.account.code,
            b.account.name,
            b.account.account_type,
            b.account.statement,
            str(rounded(b.amount)),
            "; ".join(sources_text(b.sources)),
        ]
        for b in tb.balances
    ]
    return csv_text(TB_HEADER, rows)


def entry_rows(number: int, entry: Entry) -> list[list[str]]:
    eliminates = "; ".join(sources_text(entry.eliminates))
    return [
        [
            f"E{number:02d}",
            entry.kind,
            entry.description,
            line.entity,
            line.group_account or "",
            str(rounded(line.amount)),
            "; ".join(sources_text(line.sources)),
            eliminates,
        ]
        for line in entry.lines
    ]


def eliminations_csv(entries: tuple[Entry, ...]) -> str:
    rows = [row for n, entry in enumerate(entries, 1) for row in entry_rows(n, entry)]
    return csv_text(ELIMINATIONS_HEADER, rows)
