from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

MeasurementMethod = Literal["direct_dimensions", "manual_area", "direct_length"]
MeasurementProvenance = Literal["user_measured", "assumption_based", "manually_corrected"]


class MeasurementInput(BaseModel):
    measurement_method: MeasurementMethod
    provenance: MeasurementProvenance
    length_unit: str | None = "ft"
    area_unit: str | None = "sq_ft"
    width: Decimal | str | None = None
    height: Decimal | str | None = None
    depth: Decimal | str | None = None
    length: Decimal | str | None = None
    area: Decimal | str | None = None
    parent_region_id: str | None = None
    exposed_faces: list[str] | None = None
    user_note: str | None = Field(default=None, max_length=2000)


class MeasurementPreview(BaseModel):
    region_id: str | None = None
    measurement_method: str
    measurement_status: str = "confirmed"
    provenance: str
    width_m: Decimal | None = None
    height_m: Decimal | None = None
    depth_m: Decimal | None = None
    area_m2: Decimal | None = None
    gross_area_m2: Decimal | None = None
    opening_deduction_m2: Decimal | None = None
    net_area_m2: Decimal | None = None
    surface_area_m2: Decimal | None = None
    linear_length_m: Decimal | None = None
    exposed_faces: list[str] | None = None


class MeasurementRead(MeasurementPreview):
    id: str
    project_id: str
    parent_region_id: str | None = None
    input_snapshot: dict
    user_note: str | None = None
    created_at: str
    updated_at: str
    calibration_id: str | None = None


class MeasurementListItem(MeasurementRead):
    region_name: str
    region_type: str
