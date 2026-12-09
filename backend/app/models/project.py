from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("length(name) >= 1 AND length(name) <= 120", name="ck_projects_name_length"),
        CheckConstraint(
            "status IN ('draft', 'in_progress', 'completed')",
            name="ck_projects_status",
        ),
        Index("ix_projects_updated_at", "updated_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    property_location: Mapped[str | None] = mapped_column(String(250), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ProjectStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
    images: Mapped[list["ImageAsset"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    regions: Mapped[list["BuildingRegion"]] = relationship(back_populates="project", passive_deletes=True)
    renders: Mapped[list["Render"]] = relationship(back_populates="project", passive_deletes=True)


from app.models.image_asset import ImageAsset  # noqa: E402  # isort: skip
from app.models.building_region import BuildingRegion  # noqa: E402  # isort: skip
from app.models.render import Render  # noqa: E402  # isort: skip

