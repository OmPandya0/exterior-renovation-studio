import math
import re
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.building_region import RegionType


class RegionPoint(BaseModel):
    x: float
    y: float

    @field_validator("x", "y")
    @classmethod
    def validate_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Coordinates must be finite numbers")
        return value


class BuildingRegionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    region_type: RegionType
    points: list[RegionPoint] = Field(min_length=3, max_length=500)
    color: str = Field(default="#4F8A7D")
    notes: str | None = Field(default=None, max_length=2000)
    include_in_project_totals: bool = True

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Region name cannot be empty")
        return value

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("Color must be a six-digit hexadecimal value")
        return value.upper()

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class BuildingRegionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    region_type: RegionType | None = None
    points: list[RegionPoint] | None = Field(default=None, min_length=3, max_length=500)
    color: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    include_in_project_totals: bool | None = None

    @field_validator("name")
    @classmethod
    def trim_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Region name cannot be empty")
        return value

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("Color must be a six-digit hexadecimal value")
        return value.upper() if value else value

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        return value.strip() if value and value.strip() else None


class BuildingRegionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    image_asset_id: str
    name: str
    region_type: RegionType
    points: list[RegionPoint]
    color: str
    notes: str | None
    provenance: str
    include_in_project_totals: bool
    created_at: datetime
    updated_at: datetime

