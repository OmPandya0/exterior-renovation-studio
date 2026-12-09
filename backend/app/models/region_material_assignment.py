from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class RegionMaterialAssignment(Base):
    __tablename__ = "region_material_assignments"
    __table_args__ = (
        UniqueConstraint("region_id", "material_id", name="uq_region_material_assignment"),
        Index("ix_region_material_assignments_region_id", "region_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    region_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), nullable=False
    )
    material_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    region: Mapped["BuildingRegion"] = relationship(back_populates="material_assignments")
    material: Mapped["Material"] = relationship(back_populates="assignments")


from app.models.building_region import BuildingRegion  # noqa: E402  # isort: skip
from app.models.material import Material  # noqa: E402  # isort: skip

