from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AiRefinementRequest(BaseModel):
    render_id: str = Field(min_length=1, max_length=36)
    additional_instructions: str = Field(default="", max_length=2000)


class AiRefinementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    image_asset_id: str
    source_render_id: str | None
    prompt: str
    model: str
    status: str
    image_url: str | None = None
    created_at: datetime
