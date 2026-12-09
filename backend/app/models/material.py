from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class MaterialCategory(StrEnum):
    EXTERIOR_PAINT = "exterior_paint"
    STONE_CLADDING = "stone_cladding"
    WALL_TILES = "wall_tiles"
    TEXTURE_FINISH = "texture_finish"
    RAILING = "railing"
    DECORATIVE_PANEL = "decorative_panel"
    OTHER = "other"


class MaterialUnit(StrEnum):
    LITRE = "litre"
    SQUARE_FOOT = "square_foot"
    RUNNING_FOOT = "running_foot"
    PIECE = "piece"
    KILOGRAM = "kilogram"
    OTHER = "other"


class Material(Base):
    __tablename__ = "materials"
    __table_args__ = (Index("ix_materials_category_active", "category", "active"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    coverage_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    unit_rate: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    wastage_percentage: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("5.00"))
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    texture_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    render_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    assignments: Mapped[list["RegionMaterialAssignment"]] = relationship(back_populates="material")


from app.models.region_material_assignment import RegionMaterialAssignment  # noqa: E402  # isort: skip

