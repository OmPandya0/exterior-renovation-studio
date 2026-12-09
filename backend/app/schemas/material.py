import re
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.material import MaterialCategory, MaterialUnit


class MaterialRenderType(StrEnum):
    PAINT = "paint"
    STONE = "stone"
    TILES = "tiles"
    TEXTURE = "texture"
    GLASS = "glass"
    METAL = "metal"
    PANEL = "panel"
    GENERIC = "generic"


def trim_text(value: str | None) -> str | None:
    return value.strip() if value and value.strip() else None


class MaterialCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: MaterialCategory
    description: str | None = Field(default=None, max_length=2000)
    unit: MaterialUnit
    coverage_per_unit: Decimal | None = Field(default=None, gt=0, le=100_000_000)
    unit_rate: Decimal = Field(ge=0, le=1_000_000_000)
    wastage_percentage: Decimal = Field(default=Decimal("5.00"), ge=0, le=100)
    color: str | None = None
    texture_reference: str | None = Field(default=None, max_length=500)
    render_type: MaterialRenderType | None = None
    active: bool = True
    is_demo: bool = False

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Material name cannot be blank")
        return value

    @field_validator("description", "texture_reference")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        return trim_text(value)

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("Color must be a six-digit hexadecimal value")
        return value.upper() if value else value


class MaterialUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: MaterialCategory | None = None
    description: str | None = Field(default=None, max_length=2000)
    unit: MaterialUnit | None = None
    coverage_per_unit: Decimal | None = Field(default=None, gt=0, le=100_000_000)
    unit_rate: Decimal | None = Field(default=None, ge=0, le=1_000_000_000)
    wastage_percentage: Decimal | None = Field(default=None, ge=0, le=100)
    color: str | None = None
    texture_reference: str | None = Field(default=None, max_length=500)
    render_type: MaterialRenderType | None = None
    active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Material name cannot be blank")
        return value

    @field_validator("description", "texture_reference")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        return trim_text(value)

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
            raise ValueError("Color must be a six-digit hexadecimal value")
        return value.upper() if value else value


class MaterialRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: MaterialCategory
    description: str | None
    unit: MaterialUnit
    coverage_per_unit: Decimal | None
    unit_rate: Decimal
    wastage_percentage: Decimal
    color: str | None
    texture_reference: str | None
    render_type: MaterialRenderType | None
    active: bool
    is_demo: bool
    created_at: datetime
    updated_at: datetime


class AssignmentCreate(BaseModel):
    material_id: str
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        return trim_text(value)


class AssignmentUpdate(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("notes")
    @classmethod
    def trim_notes(cls, value: str | None) -> str | None:
        return trim_text(value)


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    region_id: str
    material_id: str
    notes: str | None
    created_at: datetime
    updated_at: datetime
    material: MaterialRead

