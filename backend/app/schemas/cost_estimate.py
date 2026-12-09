from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class CostEstimateLineInput(BaseModel):
    material_id: str
    material_rate: Decimal = Field(ge=0, le=1_000_000_000)
    labour_method: Literal["area", "quantity"] = "area"
    labour_rate: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
