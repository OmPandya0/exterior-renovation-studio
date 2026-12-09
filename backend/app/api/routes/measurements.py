from datetime import datetime, timezone
from decimal import Decimal
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.regions import find_region
from app.api.routes.projects import find_project
from app.db.session import get_db
from app.models.building_region import BuildingRegion
from app.models.image_asset import ImageAsset
from app.models.region_measurement import RegionMeasurement
from app.models.reference_calibration import ReferenceCalibration
from app.schemas.calibration import CalibrationInput, TargetLineInput
from app.schemas.measurement import MeasurementInput
from app.schemas.planar_calibration import PlanarCalibrationInput, PlanarRegionsInput
from app.services.measurements import calculate, planar_calibration, rectified_preview_base64, reference_scale, target_length, transform_planar_polygon

router = APIRouter(prefix="/projects/{project_id}", tags=["measurements"])


def d(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def region(session: Session, project_id: str, region_id: str) -> BuildingRegion:
    return find_region(session, project_id, region_id)


def serialize(measurement: RegionMeasurement, item: BuildingRegion) -> dict[str, Any]:
    return {"id": measurement.id, "project_id": measurement.project_id, "region_id": measurement.region_id, "image_id": item.image_asset_id, "image_name": item.image_asset.display_name, "region_name": item.name, "region_type": item.region_type, "include_in_project_totals": item.include_in_project_totals, "parent_region_id": measurement.parent_region_id, "calibration_id": measurement.calibration_id, "measurement_method": measurement.measurement_method, "measurement_status": measurement.measurement_status, "provenance": measurement.provenance, "width_m": d(measurement.width_m), "height_m": d(measurement.height_m), "depth_m": d(measurement.depth_m), "area_m2": d(measurement.area_m2), "gross_area_m2": d(measurement.gross_area_m2), "opening_deduction_m2": d(measurement.opening_deduction_m2), "net_area_m2": d(measurement.net_area_m2), "surface_area_m2": d(measurement.surface_area_m2), "linear_length_m": d(measurement.linear_length_m), "exposed_faces": measurement.exposed_faces, "input_snapshot": measurement.input_snapshot, "user_note": measurement.user_note, "created_at": measurement.created_at.isoformat(), "updated_at": measurement.updated_at.isoformat()}


def serialize_calibration(calibration: ReferenceCalibration) -> dict[str, Any]:
    result = {"id": calibration.id, "project_id": calibration.project_id, "image_id": calibration.image_asset_id, "region_id": calibration.region_id, "endpoint_a": {"x": d(calibration.reference_endpoint_a_x_px), "y": d(calibration.reference_endpoint_a_y_px)}, "endpoint_b": {"x": d(calibration.reference_endpoint_b_x_px), "y": d(calibration.reference_endpoint_b_y_px)}, "reference_pixel_distance": d(calibration.reference_pixel_distance), "actual_distance_m": d(calibration.actual_distance_m), "original_distance_value": calibration.original_distance_value, "original_distance_unit": calibration.original_distance_unit, "scale_m_per_px": d(calibration.scale_m_per_px), "scale_ft_per_px": d(calibration.scale_ft_per_px), "reference_description": calibration.reference_description, "reference_source_type": calibration.reference_source_type, "provenance": calibration.provenance, "status": calibration.status, "calibration_type": calibration.calibration_type, "image_width_px": calibration.image_width_px, "image_height_px": calibration.image_height_px, "created_at": calibration.created_at.isoformat(), "updated_at": calibration.updated_at.isoformat()}
    if calibration.calibration_type == "planar_four_corner":
        result.update({"corners": json.loads(calibration.corner_points or "[]"), "actual_width_m": d(calibration.actual_width_m), "actual_height_m": d(calibration.actual_height_m), "original_width_value": calibration.original_width_value, "original_width_unit": calibration.original_width_unit, "original_height_value": calibration.original_height_value, "original_height_unit": calibration.original_height_unit, "homography_matrix": json.loads(calibration.homography_matrix or "[]"), "associated_region_ids": json.loads(calibration.associated_region_ids or "[]")})
    return result


def calibration(session: Session, project_id: str, calibration_id: str) -> ReferenceCalibration:
    value = session.scalar(select(ReferenceCalibration).where(ReferenceCalibration.id == calibration_id, ReferenceCalibration.project_id == project_id))
    if value is None:
        raise HTTPException(status_code=404, detail="Calibration not found")
    return value


def validate_calibration_input(session: Session, project_id: str, payload: CalibrationInput) -> tuple[BuildingRegion, Any, dict[str, Decimal]]:
    item = region(session, project_id, payload.region_id)
    from app.api.routes.images import find_image

    image = find_image(session, project_id, payload.image_id)
    if item.image_asset_id != image.id:
        raise HTTPException(status_code=422, detail="The calibration region must belong to the selected image")
    if payload.reference_source_type == "assumed_standard" and payload.provenance != "assumption_based":
        raise HTTPException(status_code=422, detail="Assumed standard references must use assumption_based provenance")
    if payload.reference_source_type != "assumed_standard" and payload.provenance == "assumption_based":
        raise HTTPException(status_code=422, detail="Assumption-based provenance requires an assumed standard reference")
    try:
        values = reference_scale(payload.endpoint_a.model_dump(), payload.endpoint_b.model_dump(), payload.actual_distance, payload.distance_unit, image.width, image.height)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return item, image, values


def deduction(session: Session, project_id: str, wall_id: str) -> Decimal:
    query = select(RegionMeasurement, BuildingRegion).join(BuildingRegion, BuildingRegion.id == RegionMeasurement.region_id).where(RegionMeasurement.project_id == project_id, RegionMeasurement.parent_region_id == wall_id, RegionMeasurement.measurement_status == "confirmed")
    return sum((d(measurement.area_m2) or Decimal("0") for measurement, item in session.execute(query) if item.region_type in {"window", "door"}), Decimal("0"))


def mark_parent_walls_stale(session: Session, project_id: str, parent_ids: set[str], now: datetime | None = None) -> None:
    if not parent_ids:
        return
    changed_at = now or datetime.now(timezone.utc)
    for measurement, wall in session.execute(select(RegionMeasurement, BuildingRegion).join(BuildingRegion, BuildingRegion.id == RegionMeasurement.region_id).where(RegionMeasurement.project_id == project_id, RegionMeasurement.region_id.in_(parent_ids))).all():
        if wall.region_type in {"exterior_wall", "balcony_wall", "parapet"} and measurement.measurement_status == "confirmed":
            measurement.measurement_status = "stale"
            measurement.updated_at = changed_at


def calculate_for(session: Session, project_id: str, item: BuildingRegion, payload: MeasurementInput, current_id: str | None = None) -> dict[str, Any]:
    if payload.parent_region_id:
        parent = region(session, project_id, payload.parent_region_id)
        if item.region_type not in {"window", "door"} or parent.region_type not in {"exterior_wall", "balcony_wall", "parapet"} or parent.id == item.id or parent.image_asset_id != item.image_asset_id:
            raise HTTPException(status_code=422, detail="Windows and doors may only use a different wall region as parent")
    try:
        opening_total = deduction(session, project_id, item.id) if item.region_type not in {"window", "door"} else Decimal("0")
        return calculate(item.region_type, payload.measurement_method, payload.model_dump(), opening_total)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/measurements")
def list_measurements(project_id: str, image_id: str | None = None, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    project = find_project(session, project_id)
    query = select(BuildingRegion).where(BuildingRegion.project_id == project.id)
    if image_id:
        from app.api.routes.images import find_image
        image = find_image(session, project.id, image_id)
        query = query.where(BuildingRegion.image_asset_id == image.id)
    regions = session.scalars(query.order_by(BuildingRegion.created_at)).all()
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project_id)).all()}
    result = []
    for item in regions:
        result.append(serialize(measurements[item.id], item) if item.id in measurements else {"region_id": item.id, "image_id": item.image_asset_id, "image_name": item.image_asset.display_name, "region_name": item.name, "region_type": item.region_type, "include_in_project_totals": item.include_in_project_totals, "measurement_method": "unmeasured", "measurement_status": "unmeasured", "provenance": "", "input_snapshot": {}, "created_at": "", "updated_at": ""})
    return result


@router.get("/regions/{region_id}/measurement")
def get_measurement(project_id: str, region_id: str, session: Session = Depends(get_db)) -> dict[str, Any] | None:
    item = region(session, project_id, region_id)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    return serialize(measurement, item) if measurement else None


@router.post("/regions/{region_id}/measurement/preview")
def preview(project_id: str, region_id: str, payload: MeasurementInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    item = region(session, project_id, region_id)
    return {"region_id": item.id, "measurement_method": payload.measurement_method, "measurement_status": "confirmed", "provenance": payload.provenance, **calculate_for(session, project_id, item, payload)}


@router.put("/regions/{region_id}/measurement")
def save(project_id: str, region_id: str, payload: MeasurementInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    item = region(session, project_id, region_id)
    result = calculate_for(session, project_id, item, payload)
    now = datetime.now(timezone.utc)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    old_parent_id = measurement.parent_region_id if measurement is not None else None
    if measurement is None:
        measurement = RegionMeasurement(project_id=project_id, region_id=item.id, created_at=now, updated_at=now, input_snapshot={})
        session.add(measurement)
    measurement.parent_region_id = payload.parent_region_id
    measurement.calibration_id = None
    measurement.measurement_method = payload.measurement_method
    measurement.measurement_status = "confirmed"
    measurement.provenance = payload.provenance
    measurement.input_snapshot = payload.model_dump(mode="json")
    measurement.user_note = payload.user_note
    measurement.exposed_faces = payload.exposed_faces
    measurement.updated_at = now
    for field in ("width_m", "height_m", "depth_m", "area_m2", "gross_area_m2", "opening_deduction_m2", "net_area_m2", "surface_area_m2", "linear_length_m"):
        setattr(measurement, field, result.get(field))
    if item.region_type in {"window", "door"}:
        mark_parent_walls_stale(session, project_id, {parent for parent in (old_parent_id, payload.parent_region_id) if parent}, now)
    session.commit()
    session.refresh(measurement)
    return serialize(measurement, item)


@router.delete("/regions/{region_id}/measurement", status_code=204)
def clear(project_id: str, region_id: str, session: Session = Depends(get_db)) -> None:
    item = region(session, project_id, region_id)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    if measurement:
        if item.region_type in {"window", "door"}:
            mark_parent_walls_stale(session, project_id, {measurement.parent_region_id} if measurement.parent_region_id else set())
        session.delete(measurement)
        session.commit()


@router.post("/regions/{region_id}/measurement/recalculate")
def recalculate_measurement(project_id: str, region_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    item = region(session, project_id, region_id)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    if measurement is None:
        raise HTTPException(status_code=404, detail="No saved measurement exists for this region")
    if measurement.measurement_method in {"reference_line", "planar_area"}:
        raise HTTPException(status_code=409, detail="Recalculate this result through its calibration workflow")
    try:
        payload = MeasurementInput.model_validate(measurement.input_snapshot)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Saved measurement inputs are no longer valid") from exc
    result = calculate_for(session, project_id, item, payload)
    now = datetime.now(timezone.utc)
    for field in ("width_m", "height_m", "depth_m", "area_m2", "gross_area_m2", "opening_deduction_m2", "net_area_m2", "surface_area_m2", "linear_length_m"):
        setattr(measurement, field, result.get(field))
    measurement.measurement_status = "confirmed"
    measurement.updated_at = now
    if item.region_type in {"window", "door"}:
        mark_parent_walls_stale(session, project_id, {payload.parent_region_id} if payload.parent_region_id else set(), now)
    session.commit()
    session.refresh(measurement)
    return serialize(measurement, item)


@router.get("/component-summary")
def component_summary(project_id: str, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    project = find_project(session, project_id)
    regions = session.scalars(select(BuildingRegion).where(BuildingRegion.project_id == project_id).order_by(BuildingRegion.created_at)).all()
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project_id)).all()}
    result: list[dict[str, Any]] = []
    for item in regions:
        measurement = measurements.get(item.id)
        if measurement is None:
            result.append({"region_id": item.id, "region_name": item.name, "region_type": item.region_type, "status": "unmeasured", "measurement_method": None, "provenance": None, "area_m2": None, "linear_length_m": None, "gross_area_m2": None, "opening_deduction_m2": None, "net_area_m2": None, "parent_region_id": None})
            continue
        opening_total = deduction(session, project_id, item.id) if item.region_type in {"exterior_wall", "balcony_wall", "parapet"} else d(measurement.opening_deduction_m2)
        result.append({"region_id": item.id, "region_name": item.name, "region_type": item.region_type, "status": measurement.measurement_status, "measurement_method": measurement.measurement_method, "provenance": measurement.provenance, "area_m2": d(measurement.area_m2), "linear_length_m": d(measurement.linear_length_m), "gross_area_m2": d(measurement.gross_area_m2), "opening_deduction_m2": opening_total, "net_area_m2": d(measurement.net_area_m2), "parent_region_id": measurement.parent_region_id, "is_confirmed": measurement.measurement_status == "confirmed"})
    return result


@router.post("/calibrations/preview")
def preview_calibration(project_id: str, payload: CalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    _item, image, values = validate_calibration_input(session, project_id, payload)
    return {"image_id": image.id, "region_id": payload.region_id, **values, "original_distance_value": str(payload.actual_distance), "original_distance_unit": payload.distance_unit, "provenance": payload.provenance}


@router.post("/calibrations")
def save_calibration(project_id: str, payload: CalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    _item, image, values = validate_calibration_input(session, project_id, payload)
    now = datetime.now(timezone.utc)
    record = ReferenceCalibration(project_id=project_id, image_asset_id=image.id, region_id=payload.region_id, reference_endpoint_a_x_px=payload.endpoint_a.x, reference_endpoint_a_y_px=payload.endpoint_a.y, reference_endpoint_b_x_px=payload.endpoint_b.x, reference_endpoint_b_y_px=payload.endpoint_b.y, reference_pixel_distance=values["reference_pixel_distance"], actual_distance_m=values["actual_distance_m"], original_distance_value=str(payload.actual_distance), original_distance_unit=payload.distance_unit, scale_m_per_px=values["scale_m_per_px"], scale_ft_per_px=values["scale_ft_per_px"], reference_description=payload.reference_description, reference_source_type=payload.reference_source_type, provenance=payload.provenance, status="confirmed", image_width_px=image.width, image_height_px=image.height, created_at=now, updated_at=now)
    session.add(record)
    session.commit()
    session.refresh(record)
    return serialize_calibration(record)


@router.get("/calibrations")
def list_calibrations(project_id: str, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [serialize_calibration(item) for item in session.scalars(select(ReferenceCalibration).where(ReferenceCalibration.project_id == project_id).order_by(ReferenceCalibration.created_at)).all()]


@router.get("/regions/{region_id}/calibrations")
def list_region_calibrations(project_id: str, region_id: str, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    region(session, project_id, region_id)
    return [serialize_calibration(item) for item in session.scalars(select(ReferenceCalibration).where(ReferenceCalibration.project_id == project_id, ReferenceCalibration.region_id == region_id).order_by(ReferenceCalibration.created_at)).all()]


@router.patch("/calibrations/{calibration_id}")
def update_calibration(project_id: str, calibration_id: str, payload: CalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record = calibration(session, project_id, calibration_id)
    _item, image, values = validate_calibration_input(session, project_id, payload)
    if record.image_asset_id != image.id:
        raise HTTPException(status_code=422, detail="A calibration cannot be moved to another image")
    record.region_id = payload.region_id
    record.reference_endpoint_a_x_px = payload.endpoint_a.x
    record.reference_endpoint_a_y_px = payload.endpoint_a.y
    record.reference_endpoint_b_x_px = payload.endpoint_b.x
    record.reference_endpoint_b_y_px = payload.endpoint_b.y
    record.reference_pixel_distance = values["reference_pixel_distance"]
    record.actual_distance_m = values["actual_distance_m"]
    record.original_distance_value = str(payload.actual_distance)
    record.original_distance_unit = payload.distance_unit
    record.scale_m_per_px = values["scale_m_per_px"]
    record.scale_ft_per_px = values["scale_ft_per_px"]
    record.reference_description = payload.reference_description
    record.reference_source_type = payload.reference_source_type
    record.provenance = payload.provenance
    record.status = "confirmed"
    record.updated_at = datetime.now(timezone.utc)
    for measurement in session.scalars(select(RegionMeasurement).where(RegionMeasurement.calibration_id == record.id)).all():
        measurement.measurement_status = "stale"
        measurement.updated_at = record.updated_at
    session.commit()
    session.refresh(record)
    return serialize_calibration(record)


@router.delete("/calibrations/{calibration_id}", status_code=204)
def delete_calibration(project_id: str, calibration_id: str, session: Session = Depends(get_db)) -> None:
    record = calibration(session, project_id, calibration_id)
    for measurement in session.scalars(select(RegionMeasurement).where(RegionMeasurement.calibration_id == record.id)).all():
        measurement.measurement_status = "stale"
        measurement.calibration_id = None
        measurement.updated_at = datetime.now(timezone.utc)
    session.delete(record)
    session.commit()


def validate_target(session: Session, project_id: str, calibration_id: str, payload: TargetLineInput) -> tuple[ReferenceCalibration, BuildingRegion, Any, dict[str, Decimal]]:
    record = calibration(session, project_id, calibration_id)
    if record.status != "confirmed":
        raise HTTPException(status_code=409, detail="Calibration is stale and must be updated before use")
    item = region(session, project_id, payload.region_id)
    from app.api.routes.images import find_image

    image = find_image(session, project_id, record.image_asset_id)
    if item.image_asset_id != record.image_asset_id or item.id != record.region_id:
        raise HTTPException(status_code=422, detail="Target line must use the same region and image as its calibration")
    try:
        values = target_length(payload.endpoint_a.model_dump(), payload.endpoint_b.model_dump(), record.scale_m_per_px, image.width, image.height)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return record, item, image, values


@router.post("/calibrations/{calibration_id}/target/preview")
def preview_target(project_id: str, calibration_id: str, payload: TargetLineInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record, _item, _image, values = validate_target(session, project_id, calibration_id, payload)
    return {"calibration_id": record.id, "region_id": payload.region_id, "measurement_method": "reference_line", "measurement_status": "confirmed", "provenance": record.provenance, **values}


@router.put("/calibrations/{calibration_id}/target")
def save_target(project_id: str, calibration_id: str, payload: TargetLineInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record, item, _image, values = validate_target(session, project_id, calibration_id, payload)
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    if measurement is not None and measurement.measurement_method != "reference_line":
        raise HTTPException(status_code=409, detail="A direct measurement already exists for this region; it was not overwritten")
    now = datetime.now(timezone.utc)
    if measurement is None:
        measurement = RegionMeasurement(project_id=project_id, region_id=item.id, created_at=now, updated_at=now, input_snapshot={})
        session.add(measurement)
    measurement.calibration_id = record.id
    measurement.measurement_method = "reference_line"
    measurement.measurement_status = "confirmed"
    measurement.provenance = record.provenance
    measurement.input_snapshot = {"calibration_id": record.id, "endpoint_a": payload.endpoint_a.model_dump(), "endpoint_b": payload.endpoint_b.model_dump(), "target_pixel_distance": str(values["target_pixel_distance"]), "target_length_m": str(values["target_length_m"])}
    measurement.user_note = "Reference-line calibrated measurement"
    measurement.linear_length_m = values["target_length_m"]
    measurement.width_m = measurement.height_m = measurement.depth_m = measurement.area_m2 = measurement.gross_area_m2 = measurement.opening_deduction_m2 = measurement.net_area_m2 = measurement.surface_area_m2 = None
    measurement.updated_at = now
    session.commit()
    session.refresh(measurement)
    return serialize(measurement, item)


def validate_planar_input(session: Session, project_id: str, payload: PlanarCalibrationInput) -> tuple[BuildingRegion, Any, dict[str, Any]]:
    item = region(session, project_id, payload.region_id)
    from app.api.routes.images import find_image
    image = find_image(session, project_id, payload.image_id)
    if item.image_asset_id != image.id:
        raise HTTPException(status_code=422, detail="The planar region must belong to the selected image")
    if payload.reference_source_type == "assumed_standard" and payload.provenance != "assumption_based":
        raise HTTPException(status_code=422, detail="Assumed standard dimensions must use assumption_based provenance")
    if payload.reference_source_type != "assumed_standard" and payload.provenance == "assumption_based":
        raise HTTPException(status_code=422, detail="Assumption-based provenance requires assumed standard dimensions")
    try:
        values = planar_calibration([corner.model_dump() for corner in payload.corners], payload.actual_width, payload.width_unit, payload.actual_height, payload.height_unit, image.width, image.height)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return item, image, values


def planar_measurements(session: Session, project_id: str, calibration: ReferenceCalibration, region_ids: list[str], image: Any) -> list[tuple[BuildingRegion, Decimal]]:
    if not region_ids or calibration.region_id not in region_ids:
        raise HTTPException(status_code=422, detail="The calibrated region must be included in the associated region list")
    width_m, height_m = d(calibration.actual_width_m), d(calibration.actual_height_m)
    homography = json.loads(calibration.homography_matrix or "[]")
    results = []
    for region_id in dict.fromkeys(region_ids):
        item = region(session, project_id, region_id)
        if item.image_asset_id != image.id:
            raise HTTPException(status_code=422, detail="All associated regions must belong to the calibration image")
        try:
            _points, area = transform_planar_polygon(item.points, homography, width_m, height_m)
        except (KeyError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Region {item.name} cannot be associated with this plane: {exc}") from exc
        results.append((item, area))
    return results


@router.post("/planar-calibrations/preview")
def preview_planar_calibration(project_id: str, payload: PlanarCalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    _item, image, values = validate_planar_input(session, project_id, payload)
    from app.api.routes.images import storage
    try:
        preview_png = rectified_preview_base64(storage.resolve_asset(image.storage_path), values["homography"], values["actual_width_m"], values["actual_height_m"])
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"calibration_type": "planar_four_corner", "image_id": image.id, "region_id": payload.region_id, "actual_width_m": values["actual_width_m"], "actual_height_m": values["actual_height_m"], "plane_area_m2": values["plane_area_m2"], "homography_matrix": values["homography"], "rectified_preview_png_base64": preview_png}


@router.post("/planar-calibrations")
def save_planar_calibration(project_id: str, payload: PlanarCalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    _item, image, values = validate_planar_input(session, project_id, payload)
    now = datetime.now(timezone.utc)
    record = ReferenceCalibration(project_id=project_id, image_asset_id=image.id, region_id=payload.region_id, reference_endpoint_a_x_px=payload.corners[0].x, reference_endpoint_a_y_px=payload.corners[0].y, reference_endpoint_b_x_px=payload.corners[1].x, reference_endpoint_b_y_px=payload.corners[1].y, reference_pixel_distance=0, actual_distance_m=values["actual_width_m"], original_distance_value=str(payload.actual_width), original_distance_unit=payload.width_unit, scale_m_per_px=0, scale_ft_per_px=0, reference_description=payload.description, reference_source_type=payload.reference_source_type, provenance=payload.provenance, status="confirmed", calibration_type="planar_four_corner", corner_points=json.dumps([{"x": point[0], "y": point[1]} for point in values["corners"]]), actual_width_m=values["actual_width_m"], actual_height_m=values["actual_height_m"], original_width_value=str(payload.actual_width), original_width_unit=payload.width_unit, original_height_value=str(payload.actual_height), original_height_unit=payload.height_unit, homography_matrix=json.dumps(values["homography"]), associated_region_ids=json.dumps(list(dict.fromkeys([payload.region_id, *payload.associated_region_ids]))), image_width_px=image.width, image_height_px=image.height, created_at=now, updated_at=now)
    session.add(record)
    session.commit()
    session.refresh(record)
    return serialize_calibration(record)


@router.get("/planar-calibrations")
def list_planar_calibrations(project_id: str, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return [serialize_calibration(item) for item in session.scalars(select(ReferenceCalibration).where(ReferenceCalibration.project_id == project_id, ReferenceCalibration.calibration_type == "planar_four_corner").order_by(ReferenceCalibration.created_at)).all()]


@router.patch("/planar-calibrations/{calibration_id}")
def update_planar_calibration(project_id: str, calibration_id: str, payload: PlanarCalibrationInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record = calibration(session, project_id, calibration_id)
    if record.calibration_type != "planar_four_corner":
        raise HTTPException(status_code=422, detail="Calibration is not a four-corner calibration")
    _item, image, values = validate_planar_input(session, project_id, payload)
    if record.image_asset_id != image.id:
        raise HTTPException(status_code=422, detail="A planar calibration cannot move to another image")
    record.region_id = payload.region_id
    record.reference_endpoint_a_x_px, record.reference_endpoint_a_y_px = payload.corners[0].x, payload.corners[0].y
    record.reference_endpoint_b_x_px, record.reference_endpoint_b_y_px = payload.corners[1].x, payload.corners[1].y
    record.actual_distance_m = record.actual_width_m = values["actual_width_m"]
    record.actual_height_m = values["actual_height_m"]
    record.original_distance_value, record.original_distance_unit = str(payload.actual_width), payload.width_unit
    record.original_width_value, record.original_width_unit = str(payload.actual_width), payload.width_unit
    record.original_height_value, record.original_height_unit = str(payload.actual_height), payload.height_unit
    record.corner_points = json.dumps([{"x": point[0], "y": point[1]} for point in values["corners"]])
    record.homography_matrix = json.dumps(values["homography"])
    record.associated_region_ids = json.dumps(list(dict.fromkeys([payload.region_id, *payload.associated_region_ids])))
    record.reference_description, record.reference_source_type, record.provenance = payload.description, payload.reference_source_type, payload.provenance
    record.status, record.updated_at = "confirmed", datetime.now(timezone.utc)
    for measurement in session.scalars(select(RegionMeasurement).where(RegionMeasurement.calibration_id == record.id)).all():
        measurement.measurement_status, measurement.updated_at = "stale", record.updated_at
    session.commit()
    session.refresh(record)
    return serialize_calibration(record)


@router.delete("/planar-calibrations/{calibration_id}", status_code=204)
def delete_planar_calibration(project_id: str, calibration_id: str, session: Session = Depends(get_db)) -> None:
    record = calibration(session, project_id, calibration_id)
    if record.calibration_type != "planar_four_corner":
        raise HTTPException(status_code=422, detail="Calibration is not a four-corner calibration")
    for measurement in session.scalars(select(RegionMeasurement).where(RegionMeasurement.calibration_id == record.id)).all():
        measurement.measurement_status, measurement.calibration_id = "stale", None
    session.delete(record)
    session.commit()


def validate_planar_record(session: Session, project_id: str, calibration_id: str) -> tuple[ReferenceCalibration, Any]:
    record = calibration(session, project_id, calibration_id)
    if record.calibration_type != "planar_four_corner" or record.status != "confirmed":
        raise HTTPException(status_code=409, detail="Planar calibration is stale or invalid")
    from app.api.routes.images import find_image
    return record, find_image(session, project_id, record.image_asset_id)


@router.post("/planar-calibrations/{calibration_id}/regions/preview")
def preview_planar_regions(project_id: str, calibration_id: str, payload: PlanarRegionsInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record, image = validate_planar_record(session, project_id, calibration_id)
    results = planar_measurements(session, project_id, record, payload.region_ids, image)
    return {"calibration_id": record.id, "areas": [{"region_id": item.id, "region_name": item.name, "area_m2": area, "area_sq_ft": area / Decimal("0.09290304")} for item, area in results]}


@router.put("/planar-calibrations/{calibration_id}/regions")
def save_planar_regions(project_id: str, calibration_id: str, payload: PlanarRegionsInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    record, image = validate_planar_record(session, project_id, calibration_id)
    results = planar_measurements(session, project_id, record, payload.region_ids, image)
    now = datetime.now(timezone.utc)
    previous_region_ids = set(json.loads(record.associated_region_ids or "[]"))
    for removed_id in previous_region_ids - set(payload.region_ids):
        removed_measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == removed_id, RegionMeasurement.calibration_id == record.id))
        if removed_measurement:
            removed_measurement.measurement_status = "stale"
            removed_measurement.updated_at = now
    for item, area in results:
        measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
        if measurement is not None and measurement.measurement_method not in {"planar_area"}:
            raise HTTPException(status_code=409, detail=f"Region {item.name} already has a different measurement and was not overwritten")
        if measurement is None:
            measurement = RegionMeasurement(project_id=project_id, region_id=item.id, created_at=now, updated_at=now, input_snapshot={})
            session.add(measurement)
        measurement.calibration_id, measurement.measurement_method, measurement.measurement_status, measurement.provenance = record.id, "planar_area", "confirmed", record.provenance
        measurement.area_m2 = measurement.gross_area_m2 = measurement.net_area_m2 = measurement.surface_area_m2 = area
        measurement.width_m = measurement.height_m = measurement.depth_m = measurement.opening_deduction_m2 = measurement.linear_length_m = None
        measurement.input_snapshot = {"calibration_id": record.id, "calibration_type": "planar_four_corner", "area_m2": str(area)}
        measurement.updated_at = now
    record.associated_region_ids = json.dumps(list(dict.fromkeys(payload.region_ids)))
    record.updated_at = now
    session.commit()
    return {"calibration_id": record.id, "areas": [{"region_id": item.id, "region_name": item.name, "area_m2": area, "area_sq_ft": area / Decimal("0.09290304")} for item, area in results]}
