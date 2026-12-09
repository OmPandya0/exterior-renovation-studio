from typing import Any

from pydantic import BaseModel, Field


class SamTextRequest(BaseModel):
    concept: str = Field(min_length=1, max_length=200)


class SamBoxRequest(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class SamCandidateAccept(BaseModel):
    mask_png_base64: str = Field(min_length=1)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    prompt_type: str = Field(min_length=1, max_length=20)
    prompt_value: Any
    name: str = Field(min_length=1, max_length=120)
    region_type: str
    color: str = Field(pattern=r"^#[0-9A-Fa-f]{6}$")
    confidence: float | None = None
