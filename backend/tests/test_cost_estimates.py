from decimal import Decimal

import pytest

from app.services.cost_estimates import calculate_cost
from app.services.measurements import SQ_FT_TO_SQ_M


def test_material_and_area_labour_cost():
    result = calculate_cost("10", "litre", Decimal("100") * SQ_FT_TO_SQ_M, "200", "area", "30")
    assert result == {"material_cost": Decimal("2000"), "labour_cost": Decimal("3000"), "total_cost": Decimal("5000")}


def test_quantity_labour_cost():
    result = calculate_cost("25", "running_foot", None, "200", "quantity", "20")
    assert result["material_cost"] == Decimal("5000")
    assert result["labour_cost"] == Decimal("500")


@pytest.mark.parametrize("method", ["invalid", "area"])
def test_invalid_cost_inputs(method: str):
    with pytest.raises(ValueError):
        calculate_cost(None, "litre", None, "200", method, "20")
