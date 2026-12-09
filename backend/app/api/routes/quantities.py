from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.projects import find_project
from app.api.routes.regions import find_region
from app.db.session import get_db
from app.models.material import Material
from app.models.building_region import BuildingRegion
from app.models.image_asset import ImageAsset
from app.models.material_quantity import MaterialQuantity
from app.models.region_material_assignment import RegionMaterialAssignment
from app.models.region_measurement import RegionMeasurement
from app.schemas.quantity import QuantityInput
from app.services.quantities import calculate_quantity

router = APIRouter(tags=["quantities"])


def dec(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def line(assignment: RegionMaterialAssignment, measurement: RegionMeasurement | None, saved: MaterialQuantity | None, region: BuildingRegion, image: ImageAsset) -> dict[str, Any]:
    material = assignment.material
    inputs = saved or None
    coverage = dec(inputs.coverage_per_unit) if inputs else dec(material.coverage_per_unit)
    coats = dec(inputs.coats) if inputs else Decimal("1")
    wastage = dec(inputs.wastage_percentage) if inputs else dec(material.wastage_percentage) or Decimal("0")
    status = "unmeasured" if measurement is None else measurement.measurement_status
    result: dict[str, Any] = {"id": inputs.id if inputs else None, "region_id": assignment.region_id, "image_id": image.id, "image_name": image.display_name, "include_in_project_totals": region.include_in_project_totals, "region_name": region.name, "region_type": region.region_type, "material_id": material.id, "material_name": material.name, "material_category": material.category, "material_unit": material.unit, "measurement_status": status, "measurement_provenance": measurement.provenance if measurement else None, "area_m2": dec(measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2) if measurement else None, "linear_length_m": dec(measurement.linear_length_m) if measurement else None, "coverage_per_unit": coverage, "coats": coats, "wastage_percentage": wastage, "base_quantity": None, "wastage_quantity": None, "final_quantity": None, "quantity_unit": material.unit, "status": "needs_measurement" if measurement is None else ("stale" if measurement.measurement_status != "confirmed" else "confirmed")}
    if measurement is not None and measurement.measurement_status == "confirmed" and coverage is not None:
        result.update(calculate_quantity(material.category, material.unit, result["area_m2"], result["linear_length_m"], coverage, coats, wastage))
    return result


def project_lines(session: Session, project_id: str, image_id: str | None = None) -> list[dict[str, Any]]:
    project = find_project(session, project_id)
    if image_id:
        from app.api.routes.images import find_image
        find_image(session, project.id, image_id)
    assignments = list(session.scalars(select(RegionMaterialAssignment).options(joinedload(RegionMaterialAssignment.material)).join(RegionMaterialAssignment.region).where(RegionMaterialAssignment.region.has(project_id=project_id), Material.active.is_(True)).order_by(RegionMaterialAssignment.created_at)).unique().all())
    regions = {item.id: item for item in session.scalars(select(BuildingRegion).where(BuildingRegion.project_id == project_id)).all()}
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project_id)).all()}
    saved = {(item.region_id, item.material_id): item for item in session.scalars(select(MaterialQuantity).where(MaterialQuantity.project_id == project_id)).all()}
    results = []
    for assignment in assignments:
        region = regions[assignment.region_id]
        if image_id and region.image_asset_id != image_id:
            continue
        image = session.get(ImageAsset, region.image_asset_id)
        results.append(line(assignment, measurements.get(assignment.region_id), saved.get((assignment.region_id, assignment.material_id)), region, image))
    return results


@router.get("/projects/{project_id}/quantities")
def list_quantities(project_id: str, image_id: str | None = None, session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    return project_lines(session, project_id, image_id)


@router.put("/projects/{project_id}/regions/{region_id}/quantity")
def save_quantity(project_id: str, region_id: str, payload: QuantityInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    item = find_region(session, project_id, region_id)
    assignment = session.scalar(select(RegionMaterialAssignment).options(joinedload(RegionMaterialAssignment.material)).where(RegionMaterialAssignment.region_id == item.id, RegionMaterialAssignment.material_id == payload.material_id))
    if assignment is None or not assignment.material.active:
        raise HTTPException(status_code=404, detail="Active material assignment not found")
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.region_id == item.id))
    if measurement is None or measurement.measurement_status != "confirmed":
        raise HTTPException(status_code=409, detail="A confirmed measurement is required before calculating quantity")
    try:
        result = calculate_quantity(assignment.material.category, assignment.material.unit, measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2, measurement.linear_length_m, payload.coverage_per_unit, payload.coats, payload.wastage_percentage)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = datetime.now(timezone.utc)
    record = session.scalar(select(MaterialQuantity).where(MaterialQuantity.region_id == item.id, MaterialQuantity.material_id == assignment.material_id))
    if record is None:
        record = MaterialQuantity(project_id=project_id, region_id=item.id, material_id=assignment.material_id, created_at=now)
        session.add(record)
    record.coverage_per_unit, record.coats, record.wastage_percentage = payload.coverage_per_unit, payload.coats, payload.wastage_percentage
    record.base_quantity, record.wastage_quantity, record.final_quantity = result["base_quantity"], result["wastage_quantity"], result["final_quantity"]
    record.quantity_unit, record.status = str(result["quantity_unit"]), "confirmed"
    record.measurement_status, record.measurement_provenance, record.updated_at = measurement.measurement_status, measurement.provenance, now
    session.commit()
    return next(entry for entry in project_lines(session, project_id) if entry["region_id"] == item.id and entry["material_id"] == assignment.material_id)
