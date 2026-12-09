from decimal import Decimal, ROUND_CEILING
from typing import Any

from app.services.measurements import FT_TO_M, SQ_FT_TO_SQ_M


def calculate_quantity(category: str, unit: str, area_m2: Any, linear_length_m: Any, coverage_per_unit: Any, coats: Any, wastage_percentage: Any) -> dict[str, Decimal | str]:
    coverage = Decimal(str(coverage_per_unit))
    coats_value = Decimal(str(coats))
    wastage = Decimal(str(wastage_percentage))
    if coverage <= 0 or coats_value <= 0 or wastage < 0 or wastage > 100:
        raise ValueError("Coverage and coats must be greater than zero; wastage must be between 0 and 100 percent")
    factor = Decimal("1") + wastage / Decimal("100")
    if category == "railing" or unit == "running_foot":
        if linear_length_m is None or Decimal(str(linear_length_m)) <= 0:
            raise ValueError("A confirmed running length is required for this material")
        base = Decimal(str(linear_length_m)) / FT_TO_M
        final = base * factor
        quantity_unit = "running_foot"
    else:
        if area_m2 is None or Decimal(str(area_m2)) <= 0:
            raise ValueError("A confirmed area measurement is required for this material")
        area_sq_ft = Decimal(str(area_m2)) / SQ_FT_TO_SQ_M
        if category == "exterior_paint" or unit == "litre":
            base = area_sq_ft * coats_value / coverage
            quantity_unit = "litre"
            final = base * factor
        elif category == "wall_tiles" or unit == "piece":
            base = area_sq_ft / coverage
            quantity_unit = "piece"
            final = (base * factor).to_integral_value(rounding=ROUND_CEILING)
        else:
            base = area_sq_ft
            quantity_unit = "square_foot"
            final = base * factor
    wastage_quantity = final - base if quantity_unit != "piece" else (base * factor) - base
    return {"base_quantity": base, "wastage_quantity": wastage_quantity, "final_quantity": final, "quantity_unit": quantity_unit}
