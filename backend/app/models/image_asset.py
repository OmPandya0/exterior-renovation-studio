from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ImageAsset(Base):
    __tablename__ = "image_assets"
    __table_args__ = (Index("ix_image_assets_project_id", "project_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Uploaded image")
    stored_filename: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    storage_path: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(50), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    project: Mapped["Project"] = relationship(back_populates="images")
    regions: Mapped[list["BuildingRegion"]] = relationship(back_populates="image_asset", passive_deletes=True)
    renders: Mapped[list["Render"]] = relationship(back_populates="image_asset", passive_deletes=True)


from app.models.project import Project  # noqa: E402  # isort: skip
from app.models.building_region import BuildingRegion  # noqa: E402  # isort: skip
from app.models.render import Render  # noqa: E402  # isort: skip
