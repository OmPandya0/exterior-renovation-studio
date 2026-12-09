from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.material import Material
from app.models.region_material_assignment import RegionMaterialAssignment
from app.schemas.material import MaterialCreate, MaterialRead, MaterialUpdate

router = APIRouter(prefix="/materials", tags=["materials"])


def material_id(value: str) -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Material not found") from exc


def find_material(session: Session, value: str) -> Material:
    material = session.get(Material, material_id(value))
    if material is None:
        raise HTTPException(status_code=404, detail="Material not found")
    return material


@router.post("", response_model=MaterialRead, status_code=status.HTTP_201_CREATED)
def create_material(payload: MaterialCreate, session: Session = Depends(get_db)) -> Material:
    material = Material(**payload.model_dump(), created_at=datetime.now(timezone.utc), updated_at=datetime.now(timezone.utc))
    material.category = payload.category.value
    material.unit = payload.unit.value
    material.render_type = payload.render_type.value if payload.render_type else None
    try:
        session.add(material)
        session.commit()
        session.refresh(material)
        return material
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="A material with this name already exists") from exc
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to create material") from exc


@router.get("", response_model=list[MaterialRead])
def list_materials(
    category: str | None = Query(default=None),
    active: bool | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    session: Session = Depends(get_db),
) -> list[Material]:
    query = select(Material).order_by(Material.name.asc())
    if category:
        query = query.where(Material.category == category)
    if active is not None:
        query = query.where(Material.active == active)
    if search and search.strip():
        query = query.where(Material.name.ilike(f"%{search.strip()}%"))
    return list(session.scalars(query).all())


@router.get("/{material_id}", response_model=MaterialRead)
def get_material(material_id: str, session: Session = Depends(get_db)) -> Material:
    return find_material(session, material_id)


@router.patch("/{material_id}", response_model=MaterialRead)
def update_material(material_id: str, payload: MaterialUpdate, session: Session = Depends(get_db)) -> Material:
    material = find_material(session, material_id)
    changes = payload.model_dump(exclude_unset=True)
    if "category" in changes and changes["category"] is not None:
        changes["category"] = changes["category"].value
    if "unit" in changes and changes["unit"] is not None:
        changes["unit"] = changes["unit"].value
    if "render_type" in changes and changes["render_type"] is not None:
        changes["render_type"] = changes["render_type"].value
    for field, value in changes.items():
        setattr(material, field, value)
    material.updated_at = datetime.now(timezone.utc)
    try:
        session.commit()
        session.refresh(material)
        return material
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="A material with this name already exists") from exc
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to update material") from exc


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_material(material_id: str, session: Session = Depends(get_db)) -> Response:
    material = find_material(session, material_id)
    if session.scalar(select(RegionMaterialAssignment.id).where(RegionMaterialAssignment.material_id == material.id)):
        raise HTTPException(status_code=409, detail="Assigned materials cannot be deleted; deactivate them instead")
    try:
        session.delete(material)
        session.commit()
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to delete material") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)

