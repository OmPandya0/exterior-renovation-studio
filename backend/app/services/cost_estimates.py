from decimal import Decimal
from typing import Any

from app.services.measurements import SQ_FT_TO_SQ_M


def calculate_cost(quantity: Any, quantity_unit: str, area_m2: Any, material_rate: Any, labour_method: str, labour_rate: Any) -> dict[str, Decimal | None]:
    if quantity is None or Decimal(str(quantity)) < 0:
        raise ValueError("A valid saved material quantity is required")
    material_rate_value = Decimal(str(material_rate))
    labour_rate_value = None if labour_rate is None else Decimal(str(labour_rate))
    if material_rate_value < 0 or (labour_rate_value is not None and labour_rate_value < 0):
        raise ValueError("Rates cannot be negative")
    if labour_method not in {"area", "quantity"}:
        raise ValueError("Unsupported labour calculation method")
    material_cost = Decimal(str(quantity)) * material_rate_value
    if labour_rate_value is None:
        return {"material_cost": material_cost, "labour_cost": None, "total_cost": None}
    if labour_method == "area":
        if area_m2 is None or Decimal(str(area_m2)) <= 0:
            raise ValueError("A confirmed area is required for area-based labour")
        labour_basis = Decimal(str(area_m2)) / SQ_FT_TO_SQ_M
    else:
        labour_basis = Decimal(str(quantity))
    labour_cost = labour_basis * labour_rate_value
    return {"material_cost": material_cost, "labour_cost": labour_cost, "total_cost": material_cost + labour_cost}
