from decimal import Decimal

from pydantic import BaseModel, Field


class QuantityInput(BaseModel):
    material_id: str
    coverage_per_unit: Decimal = Field(gt=0, le=100_000_000)
    coats: Decimal = Field(gt=0, le=100)
    wastage_percentage: Decimal = Field(ge=0, le=100)
