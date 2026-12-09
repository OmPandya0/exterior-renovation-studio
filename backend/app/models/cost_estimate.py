from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CostEstimateLine(Base):
    __tablename__ = "cost_estimate_lines"
    __table_args__ = (UniqueConstraint("project_id", "region_id", "material_id", name="uq_cost_estimate_project_region_material"), Index("ix_cost_estimate_lines_project_id", "project_id"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    region_id: Mapped[str] = mapped_column(String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), nullable=False)
    material_id: Mapped[str] = mapped_column(String(36), ForeignKey("materials.id", ondelete="RESTRICT"), nullable=False)
    material_rate: Mapped[Decimal] = mapped_column(Numeric(24, 8), nullable=False)
    labour_method: Mapped[str] = mapped_column(String(20), nullable=False, default="area")
    labour_rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    material_cost: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    labour_cost: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    quantity_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)
    quantity_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
