from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class MaterialQuantity(Base):
    __tablename__ = "material_quantities"
    __table_args__ = (
        UniqueConstraint("region_id", "material_id", name="uq_material_quantities_region_material"),
        Index("ix_material_quantities_project_id", "project_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    region_id: Mapped[str] = mapped_column(String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[str] = mapped_column(String(36), ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    coverage_per_unit: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    coats: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=Decimal("1"))
    wastage_percentage: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    base_quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    wastage_quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    final_quantity: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    quantity_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    measurement_status: Mapped[str] = mapped_column(String(20), nullable=False)
    measurement_provenance: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
