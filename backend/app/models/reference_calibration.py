from datetime import datetime
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ReferenceCalibration(Base):
    __tablename__ = "reference_calibrations"
    __table_args__ = (Index("ix_reference_calibrations_project_id", "project_id"), Index("ix_reference_calibrations_region_id", "region_id"))

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    project_id: Mapped[str] = mapped_column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    image_asset_id: Mapped[str] = mapped_column(String(36), ForeignKey("image_assets.id", ondelete="CASCADE"), nullable=False)
    region_id: Mapped[str] = mapped_column(String(36), ForeignKey("building_regions.id", ondelete="CASCADE"), nullable=False)
    reference_endpoint_a_x_px: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    reference_endpoint_a_y_px: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    reference_endpoint_b_x_px: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    reference_endpoint_b_y_px: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    reference_pixel_distance: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    actual_distance_m: Mapped[float] = mapped_column(Numeric(24, 12), nullable=False)
    original_distance_value: Mapped[str] = mapped_column(String(50), nullable=False)
    original_distance_unit: Mapped[str] = mapped_column(String(20), nullable=False)
    scale_m_per_px: Mapped[float] = mapped_column(Numeric(24, 18), nullable=False)
    scale_ft_per_px: Mapped[float] = mapped_column(Numeric(24, 18), nullable=False)
    reference_description: Mapped[str | None] = mapped_column(String(240), nullable=True)
    reference_source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    provenance: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="confirmed")
    calibration_type: Mapped[str] = mapped_column(String(30), nullable=False, default="reference_line", server_default="reference_line")
    corner_points: Mapped[list[dict] | None] = mapped_column(Text, nullable=True)
    actual_width_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    actual_height_m: Mapped[float | None] = mapped_column(Numeric(24, 12), nullable=True)
    original_width_value: Mapped[str | None] = mapped_column(String(50), nullable=True)
    original_width_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    original_height_value: Mapped[str | None] = mapped_column(String(50), nullable=True)
    original_height_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    homography_matrix: Mapped[list[list[float]] | None] = mapped_column(Text, nullable=True)
    associated_region_ids: Mapped[list[str] | None] = mapped_column(Text, nullable=True)
    image_width_px: Mapped[int] = mapped_column(nullable=False)
    image_height_px: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
