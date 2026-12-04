"""Strict CSV access: the exact expected header, every row with its source line."""

import csv
import io
from dataclasses import dataclass

from consolidation.model import InputFormatError, SourceRef
from consolidation.pack import LoadedPack


@dataclass(frozen=True)
class CsvRow:
    values: dict[str, str]
    source: SourceRef

    def __getitem__(self, column: str) -> str:
        return self.values[column]

    def where(self, column: str) -> str:
        return f"{self.source} {column}"


def read_table(pack: LoadedPack, name: str, header: tuple[str, ...]) -> list[CsvRow]:
    reader = csv.reader(io.StringIO(pack.text(name), newline=""))
    found = next(reader, None)
    if found is None or tuple(found) != header:
        raise InputFormatError(
            f"{name}: expected header {','.join(header)}, found {found}"
        )
    rows = []
    for fields in reader:
        source = SourceRef(name, reader.line_num)
        if len(fields) != len(header):
            raise InputFormatError(
                f"{source}: expected {len(header)} fields, found {len(fields)}"
            )
        rows.append(CsvRow(dict(zip(header, fields, strict=True)), source))
    return rows
