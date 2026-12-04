"""Untyped CSV access for step 1, until the typed loaders of step 2 replace it."""

import csv
import io

from consolidation.model import SourceRef
from consolidation.pack import LoadedPack

LINE_KEY = "__line__"


def csv_rows(pack: LoadedPack, name: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(pack.text(name), newline=""))
    return [{**row, LINE_KEY: str(reader.line_num)} for row in reader]


def row_source(file: str, row: dict[str, str]) -> SourceRef:
    return SourceRef(file, int(row[LINE_KEY]))
