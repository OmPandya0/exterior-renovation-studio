from datetime import datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RegionType(StrEnum):
    EXTERIOR_WALL = "exterior_wall"
    BALCONY_WALL = "balcony_wall"
    PILLAR = "pillar"
    PARAPET = "parapet"
    WINDOW = "window"
    DOOR = "door"
    RAILING = "railing"
    GATE = "gate"
    ROOF_EDGE = "roof_edge"
    DECORATIVE_PANEL = "decorative_panel"
    OTHER = "other"


class BuildingRegion(Base):
    __tablename__ = "building_regions"
    __table_args__ = (Index("ix_building_regions_image_asset_id", "image_asset_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    image_asset_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("image_assets.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    region_type: Mapped[str] = mapped_column(String(30), nullable=False)
    points: Mapped[list[dict[str, float]]] = mapped_column(JSON, nullable=False)
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#4F8A7D")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance: Mapped[str] = mapped_column(String(30), nullable=False, default="manual", server_default="manual")
    include_in_project_totals: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    project: Mapped["Project"] = relationship(back_populates="regions")
    image_asset: Mapped["ImageAsset"] = relationship(back_populates="regions")
    material_assignments: Mapped[list["RegionMaterialAssignment"]] = relationship(
        back_populates="region", cascade="all, delete-orphan", passive_deletes=True
    )


from app.models.image_asset import ImageAsset  # noqa: E402  # isort: skip
from app.models.project import Project  # noqa: E402  # isort: skip
from app.models.region_material_assignment import RegionMaterialAssignment  # noqa: E402  # isort: skip

