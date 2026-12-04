from decimal import Decimal

import pytest

from consolidation.write import rounded


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("-5.5E-23", "0.00"),
        ("-0.004", "0.00"),
        ("0.005", "0.01"),
        ("-0.005", "-0.01"),
        ("18407219.51890655", "18407219.52"),
    ],
)
def test_rounds_half_up_to_cents_and_never_writes_minus_zero(
    value: str, expected: str
) -> None:
    assert str(rounded(Decimal(value))) == expected
