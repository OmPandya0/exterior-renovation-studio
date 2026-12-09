from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.project import Project, ProjectStatus
from app.repositories.projects import (
    create_project,
    delete_project,
    get_project,
    list_projects,
)
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.core.config import settings
from app.services.image_storage import ImageStorage
from app.models.building_region import BuildingRegion
from app.services.mask_storage import MaskStorage
from app.services.render_storage import RenderStorage
from app.models.render import Render

router = APIRouter(prefix="/projects", tags=["projects"])
storage = ImageStorage(settings.storage_root)
mask_storage = MaskStorage(settings.storage_root)
render_storage = RenderStorage(settings.storage_root)


def normalized_project_id(project_id: str) -> str:
    try:
        return str(UUID(project_id))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Project not found") from exc


def find_project(session: Session, project_id: str) -> Project:
    project = get_project(session, normalized_project_id(project_id))
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project_endpoint(payload: ProjectCreate, session: Session = Depends(get_db)) -> Project:
    project = Project(
        name=payload.name,
        description=payload.description,
        property_location=payload.property_location,
    )
    try:
        return create_project(session, project)
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to create project") from exc


@router.get("", response_model=list[ProjectRead])
def list_project_endpoint(session: Session = Depends(get_db)) -> list[Project]:
    return list_projects(session)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project_endpoint(project_id: str, session: Session = Depends(get_db)) -> Project:
    return find_project(session, project_id)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project_endpoint(
    project_id: str, payload: ProjectUpdate, session: Session = Depends(get_db)
) -> Project:
    project = find_project(session, project_id)
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] is not None:
        changes["status"] = ProjectStatus(changes["status"]).value
    for field, value in changes.items():
        setattr(project, field, value)
    try:
        session.commit()
        session.refresh(project)
        return project
    except SQLAlchemyError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to update project") from exc


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_endpoint(project_id: str, session: Session = Depends(get_db)) -> Response:
    project = find_project(session, project_id)
    deleted_files: list[tuple[object, bytes]] = []
    try:
        for image in list(project.images):
            path = storage.resolve_asset(image.storage_path)
            if path.is_file():
                deleted_files.append((path, path.read_bytes()))
                path.unlink()
            regions = list(session.scalars(select(BuildingRegion).where(BuildingRegion.image_asset_id == image.id)).all())
            for region in regions:
                mask_path = mask_storage.path_for(project.id, image.id, region.id)
                if mask_path.is_file():
                    deleted_files.append((mask_path, mask_path.read_bytes()))
                    mask_path.unlink()
            renders = list(session.scalars(select(Render).where(Render.image_asset_id == image.id)).all())
            for render in renders:
                render_path = render_storage.path_for(project.id, render.id)
                if render_path.is_file():
                    deleted_files.append((render_path, render_path.read_bytes()))
                    render_path.unlink()
        delete_project(session, project)
    except (OSError, SQLAlchemyError) as exc:
        session.rollback()
        for path, data in deleted_files:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.exists():
                    path.write_bytes(data)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail="Unable to delete project") from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


