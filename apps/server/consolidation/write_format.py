"""Rounding and number formatting for the output files. Nothing upstream rounds.

Policy 7: translate at full precision and round each reported figure to 2 dp, half up.
Each figure is rounded on its own; where rounded parts do not add up to their rounded
total, a `rounding` line shows the gap instead of nudging a part.
"""

import json
import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from consolidation.model import SourceRef

CENT = Decimal("0.01")
NUMBER_MARK = re.compile(r'"__number__(-?\d+\.\d{2})"')


def rounded(amount: Decimal) -> Decimal:
    """A rounded zero is written 0.00, never -0.00."""
    result = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    return result.copy_abs() if result.is_zero() else result


def footing(parts: Iterable[Decimal], total: Decimal) -> Decimal:
    """What the rounded parts miss of the rounded total; zero when they foot."""
    return rounded(total) - sum((rounded(p) for p in parts), Decimal(0))


def with_rounding(
    payload: dict[str, Any], parts: list[Decimal], total: Decimal
) -> dict[str, Any]:
    gap = footing(parts, total)
    return {**payload, "rounding": gap} if gap else payload


def sources_text(sources: Iterable[SourceRef]) -> list[str]:
    return [str(source) for source in dict.fromkeys(sources)]


def json_text(payload: Any) -> str:
    """Decimals become JSON numbers with exactly 2 dp, never floats."""

    def encode(value: Any) -> str:
        if isinstance(value, Decimal):
            return f"__number__{rounded(value)}"
        raise TypeError(f"cannot write {type(value).__name__} to JSON")

    text = json.dumps(
        payload, indent=2, sort_keys=True, ensure_ascii=False, default=encode
    )
    return NUMBER_MARK.sub(r"\1", text) + "\n"
