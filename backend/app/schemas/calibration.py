from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

ReferenceSourceType = Literal["site_measured", "architectural_drawing", "known_physical_reference", "assumed_standard"]
CalibrationProvenance = Literal["reference_based", "assumption_based", "manually_corrected"]


class Endpoint(BaseModel):
    x: float
    y: float


class CalibrationInput(BaseModel):
    image_id: str
    region_id: str
    endpoint_a: Endpoint
    endpoint_b: Endpoint
    actual_distance: Decimal | str
    distance_unit: str = "ft"
    reference_description: str | None = Field(default=None, max_length=240)
    reference_source_type: ReferenceSourceType = "site_measured"
    provenance: CalibrationProvenance = "reference_based"


class TargetLineInput(BaseModel):
    region_id: str
    endpoint_a: Endpoint
    endpoint_b: Endpoint

