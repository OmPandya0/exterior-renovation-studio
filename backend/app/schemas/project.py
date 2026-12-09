from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.project import ProjectStatus


def trim_optional(value: str | None) -> str | None:
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    property_location: str | None = Field(default=None, max_length=250)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Project name cannot be empty")
        return trimmed

    @field_validator("description", "property_location")
    @classmethod
    def trim_fields(cls, value: str | None) -> str | None:
        return trim_optional(value)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    property_location: str | None = Field(default=None, max_length=250)
    status: ProjectStatus | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Project name cannot be empty")
        return trimmed

    @field_validator("description", "property_location")
    @classmethod
    def trim_fields(cls, value: str | None) -> str | None:
        return trim_optional(value)

    @model_validator(mode="after")
    def require_update_field(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one project field is required")
        return self


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    property_location: str | None
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime


class DashboardStats(BaseModel):
    total_projects: int
    draft_projects: int
    in_progress_projects: int
    completed_projects: int

