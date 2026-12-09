from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.routes.projects import find_project
from app.api.routes.regions import find_region
from app.db.session import get_db
from app.models.building_region import BuildingRegion
from app.models.image_asset import ImageAsset
from app.models.cost_estimate import CostEstimateLine
from app.models.material import Material
from app.models.material_quantity import MaterialQuantity
from app.models.region_measurement import RegionMeasurement
from app.schemas.cost_estimate import CostEstimateLineInput
from app.services.cost_estimates import calculate_cost

router = APIRouter(tags=["cost-estimates"])


def d(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def estimate_lines(session: Session, project_id: str, image_id: str | None = None) -> list[dict[str, Any]]:
    project = find_project(session, project_id)
    quantities = list(session.scalars(select(MaterialQuantity).where(MaterialQuantity.project_id == project.id)).all())
    measurements = {item.region_id: item for item in session.scalars(select(RegionMeasurement).where(RegionMeasurement.project_id == project.id)).all()}
    regions = {item.id: item for item in session.scalars(select(BuildingRegion).where(BuildingRegion.project_id == project.id)).all()}
    materials = {item.id: item for item in session.scalars(select(Material).where(Material.id.in_([item.material_id for item in quantities]))).all()} if quantities else {}
    saved = {(item.region_id, item.material_id): item for item in session.scalars(select(CostEstimateLine).where(CostEstimateLine.project_id == project.id)).all()}
    lines: list[dict[str, Any]] = []
    for quantity in quantities:
        material = materials.get(quantity.material_id)
        region = regions.get(quantity.region_id)
        if material is None or region is None:
            continue
        if image_id and region.image_asset_id != image_id:
            continue
        image = session.get(ImageAsset, region.image_asset_id)
        estimate = saved.get((quantity.region_id, quantity.material_id))
        measurement = measurements.get(quantity.region_id)
        rate = d(estimate.material_rate) if estimate else d(material.unit_rate) or Decimal("0")
        labour_method = estimate.labour_method if estimate else "area"
        labour_rate = d(estimate.labour_rate) if estimate else None
        valid = quantity.status == "confirmed" and quantity.final_quantity is not None
        material_cost = labour_cost = total_cost = None
        error = None
        if valid:
            try:
                costs = calculate_cost(quantity.final_quantity, quantity.quantity_unit, None if quantity.quantity_unit == "running_foot" else (measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2) if measurement else None, rate, labour_method, labour_rate)
                material_cost, labour_cost, total_cost = costs["material_cost"], costs["labour_cost"], costs["total_cost"]
            except ValueError as exc:
                error = str(exc)
        line_status = "confirmed" if material_cost is not None and not error else ("invalid" if error else "missing_quantity")
        lines.append({"id": estimate.id if estimate else None, "region_id": region.id, "image_id": image.id, "image_name": image.display_name, "include_in_project_totals": region.include_in_project_totals, "region_name": region.name, "region_type": region.region_type, "material_id": material.id, "material_name": material.name, "material_category": material.category, "quantity": d(quantity.final_quantity), "quantity_unit": quantity.quantity_unit, "quantity_status": quantity.status, "measurement_area_m2": d((measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2)) if measurement else None, "material_rate": rate, "material_rate_unit": material.unit, "material_cost": material_cost, "labour_method": labour_method, "labour_rate": labour_rate, "labour_cost": labour_cost, "total_cost": total_cost, "status": line_status, "error": error})
    return lines


def response(session: Session, project_id: str, image_id: str | None = None) -> dict[str, Any]:
    lines = estimate_lines(session, project_id, image_id)
    included = [line for line in lines if line["include_in_project_totals"]]
    material_total = sum((line["material_cost"] or Decimal("0") for line in included), Decimal("0"))
    labour_total = sum((line["labour_cost"] or Decimal("0") for line in included), Decimal("0"))
    categories: dict[str, dict[str, Decimal]] = {}
    for line in included:
        category = line["material_category"]
        categories.setdefault(category, {"material_cost": Decimal("0"), "labour_cost": Decimal("0"), "total_cost": Decimal("0")})
        categories[category]["material_cost"] += line["material_cost"] or Decimal("0")
        categories[category]["labour_cost"] += line["labour_cost"] or Decimal("0")
        categories[category]["total_cost"] += line["total_cost"] or Decimal("0")
    return {"project_id": project_id, "lines": lines, "category_totals": categories, "material_total": material_total, "labour_total": labour_total, "grand_total": material_total + labour_total}


@router.get("/projects/{project_id}/cost-estimate")
def get_cost_estimate(project_id: str, image_id: str | None = None, session: Session = Depends(get_db)) -> dict[str, Any]:
    return response(session, project_id, image_id)


@router.put("/projects/{project_id}/regions/{region_id}/cost-estimate")
def save_cost_estimate_line(project_id: str, region_id: str, payload: CostEstimateLineInput, session: Session = Depends(get_db)) -> dict[str, Any]:
    region = find_region(session, project_id, region_id)
    quantity = session.scalar(select(MaterialQuantity).where(MaterialQuantity.project_id == project_id, MaterialQuantity.region_id == region.id, MaterialQuantity.material_id == payload.material_id))
    if quantity is None or quantity.status != "confirmed" or quantity.final_quantity is None:
        raise HTTPException(status_code=409, detail="A confirmed material quantity is required before estimating cost")
    material = session.get(Material, payload.material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    measurement = session.scalar(select(RegionMeasurement).where(RegionMeasurement.project_id == project_id, RegionMeasurement.region_id == region.id))
    try:
        costs = calculate_cost(quantity.final_quantity, quantity.quantity_unit, None if quantity.quantity_unit == "running_foot" else (measurement.net_area_m2 or measurement.area_m2 or measurement.surface_area_m2) if measurement else None, payload.material_rate, payload.labour_method, payload.labour_rate)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    now = datetime.now(timezone.utc)
    record = session.scalar(select(CostEstimateLine).where(CostEstimateLine.project_id == project_id, CostEstimateLine.region_id == region.id, CostEstimateLine.material_id == material.id))
    if record is None:
        record = CostEstimateLine(project_id=project_id, region_id=region.id, material_id=material.id, calculated_at=now, quantity_unit=quantity.quantity_unit)
        session.add(record)
    record.material_rate, record.labour_method, record.labour_rate = payload.material_rate, payload.labour_method, payload.labour_rate
    record.material_cost, record.labour_cost, record.total_cost = costs["material_cost"], costs["labour_cost"], costs["total_cost"]
    record.quantity_snapshot, record.status, record.calculated_at = quantity.final_quantity, "confirmed", now
    session.commit()
    return next(line for line in response(session, project_id)["lines"] if line["region_id"] == region.id and line["material_id"] == material.id)
