from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.resolve().as_posix()}"


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        connect_args: dict[str, Any] = {}
        if url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        self.engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            self._enable_sqlite_foreign_keys(self.engine)
        self.session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    @staticmethod
    def _enable_sqlite_foreign_keys(engine: Engine) -> None:
        @event.listens_for(engine, "connect")
        def set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    def initialize(self) -> None:
        Path(self.engine.url.database or "").parent.mkdir(parents=True, exist_ok=True)
        from app.models import AiRefinement, BuildingRegion, CostEstimateLine, ImageAsset, Material, MaterialQuantity, Project, RegionMaterialAssignment, ReferenceCalibration, Render, RegionMeasurement  # noqa: F401

        Base.metadata.create_all(bind=self.engine)
        if self.engine.dialect.name == "sqlite":
            columns = {column["name"] for column in inspect(self.engine).get_columns("materials")}
            if "render_type" not in columns:
                with self.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE materials ADD COLUMN render_type VARCHAR(30)"))
            image_columns = {column["name"] for column in inspect(self.engine).get_columns("image_assets")}
            if "display_name" not in image_columns:
                with self.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE image_assets ADD COLUMN display_name VARCHAR(120) NOT NULL DEFAULT 'Uploaded image'"))
                    connection.execute(text("UPDATE image_assets SET display_name = substr(original_filename, 1, 120) WHERE display_name = 'Uploaded image'"))
            region_columns = {column["name"] for column in inspect(self.engine).get_columns("building_regions")}
            if "include_in_project_totals" not in region_columns:
                with self.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE building_regions ADD COLUMN include_in_project_totals BOOLEAN NOT NULL DEFAULT 1"))
            if "provenance" not in region_columns:
                with self.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE building_regions ADD COLUMN provenance VARCHAR(30) NOT NULL DEFAULT 'manual'"))
            measurement_columns = {column["name"] for column in inspect(self.engine).get_columns("region_measurements")}
            if "calibration_id" not in measurement_columns:
                with self.engine.begin() as connection:
                    connection.execute(text("ALTER TABLE region_measurements ADD COLUMN calibration_id VARCHAR(36) REFERENCES reference_calibrations(id) ON DELETE SET NULL"))
            calibration_columns = {column["name"] for column in inspect(self.engine).get_columns("reference_calibrations")}
            additions = {
                "calibration_type": "VARCHAR(30) NOT NULL DEFAULT 'reference_line'",
                "corner_points": "TEXT",
                "actual_width_m": "NUMERIC(24, 12)",
                "actual_height_m": "NUMERIC(24, 12)",
                "original_width_value": "VARCHAR(50)",
                "original_width_unit": "VARCHAR(20)",
                "original_height_value": "VARCHAR(50)",
                "original_height_unit": "VARCHAR(20)",
                "homography_matrix": "TEXT",
                "associated_region_ids": "TEXT",
            }
            for name, definition in additions.items():
                if name not in calibration_columns:
                    with self.engine.begin() as connection:
                        connection.execute(text(f"ALTER TABLE reference_calibrations ADD COLUMN {name} {definition}"))

    def get_session(self) -> Generator[Session, None, None]:
        session = self.session_factory()
        try:
            yield session
        finally:
            session.close()


default_database = Database(settings.database_url)


def get_db() -> Generator[Session, None, None]:
    yield from default_database.get_session()

