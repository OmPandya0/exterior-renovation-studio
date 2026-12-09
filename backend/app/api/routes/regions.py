from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes.images import find_image
from app.api.routes.projects import find_project
from app.core.config import settings
from app.db.session import get_db
from app.models.building_region import BuildingRegion
from app.models.region_measurement import RegionMeasurement
from app.models.reference_calibration import ReferenceCalibration
from app.schemas.building_region import BuildingRegionCreate, BuildingRegionRead, BuildingRegionUpdate
from app.services.mask_storage import MaskStorage
from app.services.region_validation import validate_polygon

router = APIRouter(tags=["regions"])
mask_storage = MaskStorage(settings.storage_root)


def normalize_region_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Region not found") from exc


def find_region(session: Session, project_id: str, region_id: str) -> BuildingRegion:
    project = find_project(session, project_id)
    region = session.scalar(
        select(BuildingRegion).where(
            BuildingRegion.id == normalize_region_id(region_id),
            BuildingRegion.project_id == project.id,
        )
    )
    if region is None:
        raise HTTPException(status_code=404, detail="Region not found")
    return region


@router.post(
    "/projects/{project_id}/images/{image_id}/regions",
    response_model=BuildingRegionRead,
    status_code=status.HTTP_201_CREATED,
)
def create_region(
    project_id: str,
    image_id: str,
    payload: BuildingRegionCreate,
    session: Session = Depends(get_db),
) -> BuildingRegion:
    project = find_project(session, project_id)
    image = find_image(session, project.id, image_id)
    points = validate_polygon(payload.points, image.width, image.height)
    region = BuildingRegion(
        project_id=project.id,
        image_asset_id=image.id,
        name=payload.name,
        region_type=payload.region_type.value,
        points=points,
        color=payload.color,
        notes=payload.notes,
        include_in_project_totals=payload.include_in_project_totals,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    try:
        session.add(region)
        session.flush()
        mask_storage.write(project.id, image.id, region.id, points, image.width, image.height)
        session.commit()
        session.refresh(region)
        return region
    except (OSError, SQLAlchemyError) as exc:
        session.rollback()
        if region.id:
            mask_storage.delete(project.id, image.id, region.id)
        raise HTTPException(status_code=500, detail="Unable to create region") from exc


@router.get(
    "/projects/{project_id}/images/{image_id}/regions",
    response_model=list[BuildingRegionRead],
)
def list_regions(project_id: str, image_id: str, session: Session = Depends(get_db)) -> list[BuildingRegion]:
    project = find_project(session, project_id)
    image = find_image(session, project.id, image_id)
    return list(
        session.scalars(
            select(BuildingRegion)
            .where(BuildingRegion.project_id == project.id, BuildingRegion.image_asset_id == image.id)
            .order_by(BuildingRegion.created_at.asc())
        ).all()
    )


@router.get("/projects/{project_id}/regions/{region_id}", response_model=BuildingRegionRead)
def get_region(project_id: str, region_id: str, session: Session = Depends(get_db)) -> BuildingRegion:
    return find_region(session, project_id, region_id)


@router.patch("/projects/{project_id}/regions/{region_id}", response_model=BuildingRegionRead)
def update_region(
    project_id: str,
    region_id: str,
    payload: BuildingRegionUpdate,
    session: Session = Depends(get_db),
) -> BuildingRegion:
    region = find_region(session, project_id, region_id)
    image = find_image(session, region.project_id, region.image_asset_id)
    changes = payload.model_dump(exclude_unset=True)
    existing_measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == region.id))
    if "points" in changes:
        changes["points"] = validate_polygon(payload.points or [], image.width, image.height)
        changes["provenance"] = "manual_edit"
    if "region_type" in changes and changes["region_type"] is not None:
        changes["region_type"] = changes["region_type"].value
    for field, value in changes.items():
        setattr(region, field, value)
    region.updated_at = datetime.now(timezone.utc)
    try:
        if "points" in changes:
            session.flush()
            mask_storage.write(region.project_id, region.image_asset_id, region.id, changes["points"], image.width, image.height)
            if existing_measurement is not None and existing_measurement.measurement_status == "confirmed" and existing_measurement.measurement_method == "planar_area":
                existing_measurement.measurement_status = "stale"
            planar_ids = session.scalars(select(ReferenceCalibration.id).where(ReferenceCalibration.project_id == region.project_id, ReferenceCalibration.image_asset_id == region.image_asset_id, ReferenceCalibration.calibration_type == "planar_four_corner")).all()
            if planar_ids:
                for dependent in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == region.project_id, RegionMeasurement.calibration_id.in_(planar_ids), RegionMeasurement.measurement_status == "confirmed")).all():
                    dependent.measurement_status = "stale"
        session.commit()
        session.refresh(region)
        return region
    except (OSError, SQLAlchemyError) as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to update region") from exc


@router.delete("/projects/{project_id}/regions/{region_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_region(project_id: str, region_id: str, session: Session = Depends(get_db)) -> Response:
    region = find_region(session, project_id, region_id)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == region.id))
    try:
        mask_storage.delete(region.project_id, region.image_asset_id, region.id)
        if measurement and region.region_type in {"window", "door"} and measurement.parent_region_id:
            parent_measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == measurement.parent_region_id))
            if parent_measurement and parent_measurement.measurement_status == "confirmed":
                parent_measurement.measurement_status = "stale"
        session.delete(region)
        session.commit()
    except (OSError, SQLAlchemyError) as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to delete region") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/regions/{region_id}/mask")
def retrieve_mask(project_id: str, region_id: str, session: Session = Depends(get_db)) -> FileResponse:
    region = find_region(session, project_id, region_id)
    path = mask_storage.path_for(region.project_id, region.image_asset_id, region.id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Region mask not found")
    return FileResponse(path, media_type="image/png", filename=f"{region.id}.png")

