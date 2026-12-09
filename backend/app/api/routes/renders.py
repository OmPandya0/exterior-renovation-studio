from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.routes.images import find_image
from app.api.routes.projects import find_project
from app.core.config import settings
from app.db.session import get_db
from app.models.building_region import BuildingRegion
from app.models.render import Render, RenderStatus
from app.models.region_material_assignment import RegionMaterialAssignment
from app.schemas.render import RenderCreate, RenderRead
from app.services.mask_storage import MaskStorage
from app.services.render_storage import RenderStorage
from app.services.image_storage import ImageStorage
from app.services.rendering import RenderError, render_image

router = APIRouter(prefix="/projects/{project_id}/images/{image_id}/renders", tags=["renders"])
render_storage = RenderStorage(settings.storage_root)
mask_storage = MaskStorage(settings.storage_root)
image_storage = ImageStorage(settings.storage_root)


def find_render(session: Session, project_id: str, image_id: str, render_id: str) -> Render:
    find_image(session, project_id, image_id)
    render = session.scalar(select(Render).where(Render.id == render_id, Render.project_id == project_id, Render.image_asset_id == image_id))
    if render is None:
        raise HTTPException(status_code=404, detail="Render not found")
    return render


@router.post("", response_model=RenderRead, status_code=status.HTTP_201_CREATED)
def create_render(project_id: str, image_id: str, payload: RenderCreate, session: Session = Depends(get_db)) -> Render:
    project = find_project(session, project_id)
    image = find_image(session, project.id, image_id)
    regions = list(session.scalars(select(BuildingRegion).options(selectinload(BuildingRegion.material_assignments).selectinload(RegionMaterialAssignment.material)).where(BuildingRegion.project_id == project.id, BuildingRegion.image_asset_id == image.id)).all())
    if not regions:
        raise HTTPException(status_code=422, detail="No saved building regions exist for this image")
    conflicts = [region.name for region in regions if sum(1 for assignment in region.material_assignments if assignment.material and assignment.material.active) > 1]
    if conflicts:
        raise HTTPException(status_code=409, detail=f"Resolve multiple active materials for: {', '.join(conflicts)}")
    active_assignments = [assignment for region in regions for assignment in region.material_assignments if assignment.material and assignment.material.active]
    if not active_assignments:
        raise HTTPException(status_code=422, detail="Assign an active material to at least one saved building region before generating a preview")
    if payload.settings.overlay_opacity <= 0:
        raise HTTPException(status_code=422, detail="Overlay opacity must be greater than zero for a visible preview")
    render = Render(project_id=project.id, image_asset_id=image.id, settings_snapshot=payload.settings.model_dump(), assignment_snapshot=[], status=RenderStatus.RENDERING.value, created_at=datetime.now(timezone.utc))
    render.assignment_snapshot = [
        {"region_id": region.id, "assignment_id": assignment.id, "material_id": assignment.material.id, "material_name": assignment.material.name, "category": assignment.material.category, "color": assignment.material.color, "render_type": assignment.material.render_type, "texture_reference": assignment.material.texture_reference, "mask_path": mask_storage.relative_path(region.project_id, region.image_asset_id, region.id)}
        for region in sorted(regions, key=lambda item: (item.created_at, item.id))
        for assignment in sorted(region.material_assignments, key=lambda item: (item.created_at, item.id))
        if assignment.material and assignment.material.active
    ]
    session.add(render)
    session.flush()
    output_path = render_storage.path_for(project.id, render.id)
    try:
        source_path = image_storage.resolve_asset(image.storage_path)
        render_image(source_path, output_path, regions, mask_storage, payload.settings)
        render.output_path = render_storage.relative_path(project.id, render.id)
        render.status = RenderStatus.SUCCEEDED.value
        session.commit()
        session.refresh(render)
        return render
    except (OSError, RenderError, ValueError) as exc:
        if output_path.exists():
            output_path.unlink()
        render.status = RenderStatus.FAILED.value
        render.error_message = str(exc)
        render.output_path = None
        session.commit()
        raise HTTPException(status_code=422, detail=f"Render failed: {exc}") from exc


@router.get("", response_model=list[RenderRead])
def list_renders(project_id: str, image_id: str, session: Session = Depends(get_db)) -> list[Render]:
    image = find_image(session, project_id, image_id)
    return list(session.scalars(select(Render).where(Render.project_id == image.project_id, Render.image_asset_id == image.id).order_by(Render.created_at.desc(), Render.id.desc())).all())


@router.get("/{render_id}", response_model=RenderRead)
def get_render(project_id: str, image_id: str, render_id: str, session: Session = Depends(get_db)) -> Render:
    return find_render(session, project_id, image_id, render_id)


@router.get("/{render_id}/file")
def get_render_file(project_id: str, image_id: str, render_id: str, session: Session = Depends(get_db)) -> FileResponse:
    render = find_render(session, project_id, image_id, render_id)
    if render.status != RenderStatus.SUCCEEDED.value or not render.output_path:
        raise HTTPException(status_code=404, detail="Render file not found")
    path = render_storage.path_for(project_id, render.id)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Render file not found")
    return FileResponse(path, media_type="image/png", filename=f"render-{render.id}.png")


@router.delete("/{render_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_render(project_id: str, image_id: str, render_id: str, session: Session = Depends(get_db)) -> Response:
    render = find_render(session, project_id, image_id, render_id)
    path = render_storage.path_for(project_id, render.id)
    try:
        if path.is_file():
            path.unlink()
        session.delete(render)
        session.commit()
    except (OSError, ValueError):
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to delete render")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
