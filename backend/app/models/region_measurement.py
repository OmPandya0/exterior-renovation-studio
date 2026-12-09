from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RegionMeasurement(Base):
    __tablename__ = "region_measurements"
    __table_args__ = (UniqueConstraint("region_id", name="uq_region_measurements_region_id"), Index("ix_region_measurements_project_id", "project_id"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    region_id: Mapped[str] = mapped_column(String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), nullable=False)
    calibration_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("reference_calibrations.id", ondelete="SET NULL"), nullable=True)
    parent_region_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("building_regions.id", ondelete="SET NULL"), nullable=True)
    measurement_method: Mapped[str] = mapped_column(String(30), nullable=False)
    measurement_status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    provenance: Mapped[str] = mapped_column(String(30), nullable=False)
    width_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    height_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    depth_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    length_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    area_m2: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    gross_area_m2: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    opening_deduction_m2: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    net_area_m2: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    surface_area_m2: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    linear_length_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    exposed_faces: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    input_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    user_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
