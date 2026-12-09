from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.api.routes.regions import find_region
from app.db.session import get_db
from app.models.material import Material
from app.models.region_material_assignment import RegionMaterialAssignment
from app.schemas.material import AssignmentCreate, AssignmentRead, AssignmentUpdate

router = APIRouter(tags=["region-materials"])


def assignment_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Material assignment not found") from exc


def find_assignment(session: Session, project_id: str, region_id: str, value: str) -> RegionMaterialAssignment:
    region = find_region(session, project_id, region_id)
    assignment = session.scalar(
        select(RegionMaterialAssignment)
        .options(joinedload(RegionMaterialAssignment.material))
        .where(RegionMaterialAssignment.id == assignment_id(value), RegionMaterialAssignment.region_id == region.id)
    )
    if assignment is None:
        raise HTTPException(status_code=404, detail="Material assignment not found")
    return assignment


@router.post("/projects/{project_id}/regions/{region_id}/materials", response_model=AssignmentRead, status_code=status.HTTP_201_CREATED)
def create_assignment(project_id: str, region_id: str, payload: AssignmentCreate, session: Session = Depends(get_db)) -> RegionMaterialAssignment:
    region = find_region(session, project_id, region_id)
    try:
        material = session.get(Material, str(UUID(payload.material_id)))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Material not found") from exc
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    if not material.active:
        raise HTTPException(status_code=409, detail="Inactive materials cannot be newly assigned")
    active_assignments = list(session.scalars(select(RegionMaterialAssignment).where(RegionMaterialAssignment.region_id == region.id).join(Material).where(Material.active.is_(True))).all())
    if active_assignments:
        raise HTTPException(status_code=409, detail="This region already has an active material. Replace it explicitly before assigning another.")
    assignment = RegionMaterialAssignment(
        region_id=region.id,
        material_id=material.id,
        notes=payload.notes,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    try:
        session.add(assignment)
        session.commit()
        session.refresh(assignment)
        return assignment
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="This material is already assigned to the region") from exc
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to assign material") from exc


@router.post("/projects/{project_id}/regions/{region_id}/materials/replace", response_model=AssignmentRead)
def replace_assignment(project_id: str, region_id: str, payload: AssignmentCreate, session: Session = Depends(get_db)) -> RegionMaterialAssignment:
    region = find_region(session, project_id, region_id)
    try:
        material = session.get(Material, str(UUID(payload.material_id)))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Material not found") from exc
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    if not material.active:
        raise HTTPException(status_code=409, detail="Inactive materials cannot be assigned")
    active_assignments = list(session.scalars(select(RegionMaterialAssignment).where(RegionMaterialAssignment.region_id == region.id).join(Material).where(Material.active.is_(True))).all())
    now = datetime.now(timezone.utc)
    try:
        for existing in active_assignments:
            session.delete(existing)
        replacement = RegionMaterialAssignment(region_id=region.id, material_id=material.id, notes=payload.notes, created_at=now, updated_at=now)
        session.add(replacement)
        session.commit()
        session.refresh(replacement)
        return replacement
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to replace material assignment") from exc


@router.get("/projects/{project_id}/regions/{region_id}/materials", response_model=list[AssignmentRead])
def list_assignments(project_id: str, region_id: str, session: Session = Depends(get_db)) -> list[RegionMaterialAssignment]:
    region = find_region(session, project_id, region_id)
    return list(session.scalars(select(RegionMaterialAssignment).options(joinedload(RegionMaterialAssignment.material)).where(RegionMaterialAssignment.region_id == region.id).order_by(RegionMaterialAssignment.created_at.asc())).unique().all())


@router.patch("/projects/{project_id}/regions/{region_id}/materials/{assignment_id}", response_model=AssignmentRead)
def update_assignment(project_id: str, region_id: str, assignment_id: str, payload: AssignmentUpdate, session: Session = Depends(get_db)) -> RegionMaterialAssignment:
    assignment = find_assignment(session, project_id, region_id, assignment_id)
    assignment.notes = payload.notes
    assignment.updated_at = datetime.now(timezone.utc)
    try:
        session.commit()
        session.refresh(assignment)
        return assignment
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to update assignment") from exc


@router.delete("/projects/{project_id}/regions/{region_id}/materials/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(project_id: str, region_id: str, assignment_id: str, session: Session = Depends(get_db)) -> Response:
    assignment = find_assignment(session, project_id, region_id, assignment_id)
    try:
        session.delete(assignment)
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to remove assignment") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)

