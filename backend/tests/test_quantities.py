from decimal import Decimal

import pytest

from app.services.quantities import calculate_quantity
from app.services.measurements import SQ_FT_TO_SQ_M


def area(value: str) -> Decimal:
    return Decimal(value) * SQ_FT_TO_SQ_M


def test_paint_quantity():
    result = calculate_quantity("exterior_paint", "litre", area("200"), None, "100", "2", "10")
    assert result["final_quantity"] == Decimal("4.4")


def test_tiles_quantity_rounds_up():
    result = calculate_quantity("wall_tiles", "piece", area("100"), None, "4", "1", "10")
    assert result["final_quantity"] == Decimal("28")


def test_stone_quantity():
    result = calculate_quantity("stone_cladding", "square_foot", area("150"), None, "1", "1", "10")
    assert result["final_quantity"] == Decimal("165")


def test_railing_quantity():
    result = calculate_quantity("railing", "running_foot", None, Decimal("25") * Decimal("0.3048"), "1", "1", "0")
    assert result["final_quantity"] == Decimal("25")


@pytest.mark.parametrize("coverage,coats,wastage", [("0", "1", "10"), ("10", "0", "10"), ("10", "1", "101")])
def test_invalid_quantity_inputs_are_rejected(coverage: str, coats: str, wastage: str):
    with pytest.raises(ValueError):
        calculate_quantity("exterior_paint", "litre", area("10"), None, coverage, coats, wastage)
