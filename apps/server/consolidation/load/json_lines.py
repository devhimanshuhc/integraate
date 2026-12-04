"""Source lines for JSON inputs.

json.loads keeps no line numbers, so callers find a key's line in the raw text and
require exactly one match per parsed element; anything else halts the run.
"""

import re
from typing import Any

from consolidation.model import InputFormatError


def key_lines(lines: list[str], key: str, start: int, end: int) -> list[int]:
    pattern = re.compile(rf'\s*"{re.escape(key)}"\s*:.*')
    return [n for n in range(start, end) if pattern.fullmatch(lines[n - 1])]


def one_line(lines: list[str], key: str, start: int, end: int, file: str) -> int:
    found = key_lines(lines, key, start, end)
    if len(found) != 1:
        raise InputFormatError(
            f"{file}: expected one {key!r} line in lines {start}-{end - 1}, "
            f"found {len(found)}"
        )
    return found[0]


def require_keys(
    item: Any, required: set[str], optional: set[str], where: str
) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise InputFormatError(f"{where}: expected a JSON object")
    keys = set(item)
    if not required <= keys or not keys <= required | optional:
        raise InputFormatError(
            f"{where}: keys {sorted(keys)}, expected {sorted(required)}"
        )
    return item
