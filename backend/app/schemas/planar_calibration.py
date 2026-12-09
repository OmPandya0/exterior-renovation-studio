from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.calibration import Endpoint

PlanarSourceType = Literal["site_measured", "architectural_drawing", "known_physical_reference", "assumed_standard"]
PlanarProvenance = Literal["reference_based", "assumption_based", "manually_corrected"]


class PlanarCalibrationInput(BaseModel):
    image_id: str
    region_id: str
    corners: list[Endpoint] = Field(min_length=4, max_length=4)
    actual_width: Decimal | str
    width_unit: str = "ft"
    actual_height: Decimal | str
    height_unit: str = "ft"
    description: str | None = Field(default=None, max_length=240)
    reference_source_type: PlanarSourceType = "site_measured"
    provenance: PlanarProvenance = "reference_based"
    associated_region_ids: list[str] = Field(default_factory=list)


class PlanarRegionsInput(BaseModel):
    region_ids: list[str] = Field(min_length=1)
