from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ImageAssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    original_filename: str
    display_name: str
    stored_filename: str
    storage_path: str
    mime_type: str
    file_size_bytes: int
    width: int
    height: int
    created_at: datetime

