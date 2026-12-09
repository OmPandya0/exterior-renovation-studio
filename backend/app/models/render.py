from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RenderStatus(StrEnum):
    RENDERING = "rendering"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Render(Base):
    __tablename__ = "renders"
    __table_args__ = (Index("ix_renders_image_asset_id_created_at", "image_asset_id", "created_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    image_asset_id: Mapped[str] = mapped_column(String(36), ForeignKey("image_assets.id", ondelete="CASCADE"), nullable=False)
    output_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    settings_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    assignment_snapshot: Mapped[list[dict]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=RenderStatus.RENDERING.value)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    project: Mapped["Project"] = relationship(back_populates="renders")
    image_asset: Mapped["ImageAsset"] = relationship(back_populates="renders")


from app.models.image_asset import ImageAsset  # noqa: E402  # isort: skip
from app.models.project import Project  # noqa: E402  # isort: skip

