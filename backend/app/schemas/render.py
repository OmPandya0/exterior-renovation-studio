from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class RenderSettings(BaseModel):
    overlay_opacity: float = Field(default=0.6, ge=0, le=1)
    texture_scale: float = Field(default=1.0, ge=0.25, le=8)
    grout_line_width: int = Field(default=2, ge=0, le=20)
    texture_intensity: float = Field(default=0.15, ge=0, le=1)
    glass_transparency: float = Field(default=0.45, ge=0, le=1)


class RenderCreate(BaseModel):
    settings: RenderSettings = Field(default_factory=RenderSettings)


class RenderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    image_asset_id: str
    settings_snapshot: dict
    assignment_snapshot: list[dict]
    status: str
    error_message: str | None
    created_at: datetime
