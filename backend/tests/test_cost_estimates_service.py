from decimal import Decimal

from app.services.cost_estimates import calculate_cost
from app.services.measurements import SQ_FT_TO_SQ_M


def test_reference_combined_cost_is_five_thousand():
    result = calculate_cost("10", "litre", Decimal("100") * SQ_FT_TO_SQ_M, "200", "area", "30")
    assert result["material_cost"] == Decimal("2000")
    assert result["labour_cost"] == Decimal("3000")
    assert result["total_cost"] == Decimal("5000")


def test_quantity_based_labour_uses_saved_quantity():
    result = calculate_cost("25", "running_foot", None, "720", "quantity", "20")
    assert result["material_cost"] == Decimal("18000")
    assert result["labour_cost"] == Decimal("500")
