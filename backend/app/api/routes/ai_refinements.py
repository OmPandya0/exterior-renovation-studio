from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.routes.images import find_image
from app.api.routes.projects import find_project
from app.core.config import settings
from app.db.session import get_db
from app.models.ai_refinement import AiRefinement
from app.models.building_region import BuildingRegion
from app.models.render import Render, RenderStatus
from app.models.region_material_assignment import RegionMaterialAssignment
from app.schemas.ai_refinement import AiRefinementRead, AiRefinementRequest
from app.services.ai_prompt import build_refinement_prompt
from app.services.cloudflare_image import CloudflareImageError, generate_refinement
from app.services.image_storage import ImageStorage, ImageValidationError
from app.services.render_storage import RenderStorage

router = APIRouter(prefix="/projects/{project_id}/images/{image_id}/ai-refinements", tags=["ai-refinements"])
image_storage = ImageStorage(settings.storage_root)
render_storage = RenderStorage(settings.storage_root)


def find_source_render(session: Session, project_id: str, image_id: str, render_id: str) -> Render:
    render = session.scalar(select(Render).where(
        Render.id == render_id,
        Render.project_id == project_id,
        Render.image_asset_id == image_id,
    ))
    if render is None:
        raise HTTPException(status_code=404, detail="Source render not found for this image")
    if render.status != RenderStatus.SUCCEEDED.value or not render.output_path:
        raise HTTPException(status_code=422, detail="The source render must be completed before refinement")
    render_path = render_storage.path_for(project_id, render.id)
    if not render_path.is_file():
        raise HTTPException(status_code=404, detail="Source render file not found")
    return render


def prompt_for(session: Session, project_id: str, image_id: str, payload: AiRefinementRequest) -> tuple[object, Render, str]:
    project = find_project(session, project_id)
    image = find_image(session, project.id, image_id)
    render = find_source_render(session, project.id, image.id, payload.render_id)
    regions = list(session.scalars(
        select(BuildingRegion)
        .options(selectinload(BuildingRegion.material_assignments).selectinload(RegionMaterialAssignment.material))
        .where(BuildingRegion.project_id == project.id, BuildingRegion.image_asset_id == image.id)
    ).all())
    return image, render, build_refinement_prompt(regions, payload.additional_instructions)


@router.post("/prompt")
def preview_prompt(project_id: str, image_id: str, payload: AiRefinementRequest, session: Session = Depends(get_db)) -> dict[str, str]:
    _image, render, prompt = prompt_for(session, project_id, image_id, payload)
    return {"render_id": render.id, "prompt": prompt, "model": settings.cloudflare_image_model}


@router.get("", response_model=list[AiRefinementRead])
def list_refinements(project_id: str, image_id: str, session: Session = Depends(get_db)) -> list[dict]:
    image = find_image(session, project_id, image_id)
    rows = list(session.scalars(select(AiRefinement).where(
        AiRefinement.project_id == image.project_id,
        AiRefinement.image_asset_id == image.id,
        AiRefinement.status == "succeeded",
    ).order_by(AiRefinement.created_at.desc(), AiRefinement.id.desc())).all())
    return [
        {"id": row.id, "project_id": row.project_id, "image_asset_id": row.image_asset_id,
         "source_render_id": row.source_render_id, "prompt": row.prompt, "model": row.model,
         "status": row.status, "image_url": f"/api/projects/{row.project_id}/images/{row.image_asset_id}/ai-refinements/{row.id}/file",
         "created_at": row.created_at}
        for row in rows
    ]


@router.post("", response_model=AiRefinementRead, status_code=201)
def create_refinement(project_id: str, image_id: str, payload: AiRefinementRequest, session: Session = Depends(get_db)) -> dict:
    image, render, prompt = prompt_for(session, project_id, image_id, payload)
    try:
        original_path = image_storage.resolve_asset(image.storage_path)
        original_bytes = original_path.read_bytes()
        overlay_bytes = render_storage.path_for(image.project_id, render.id).read_bytes()
    except (OSError, ImageValidationError) as exc:
        raise HTTPException(status_code=404, detail="Source image or render file not found") from exc
    try:
        output_bytes = generate_refinement(
            settings.cloudflare_account_id, settings.cloudflare_api_token, settings.cloudflare_image_model,
            original_bytes, image.mime_type, overlay_bytes, "image/png", prompt,
        )
    except CloudflareImageError as exc:
        status_code = 503 if "not configured" in str(exc) or "could not be reached" in str(exc) else 502
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    refinement = AiRefinement(
        project_id=image.project_id, image_asset_id=image.id, source_render_id=render.id,
        prompt=prompt, model=settings.cloudflare_image_model, status="succeeded",
        created_at=datetime.now(timezone.utc),
    )
    session.add(refinement)
    session.flush()
    output_path = (settings.storage_root / image.project_id / "ai-refinements" / f"{refinement.id}.png").resolve()
    if settings.storage_root.resolve() not in output_path.parents:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to save refinement")
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(output_bytes)
        refinement.output_path = str(output_path.relative_to(settings.storage_root.resolve())).replace("\\", "/")
        session.commit()
        session.refresh(refinement)
    except OSError as exc:
        session.rollback()
        raise HTTPException(status_code=500, detail="Unable to save refinement image") from exc
    return {"id": refinement.id, "project_id": refinement.project_id, "image_asset_id": refinement.image_asset_id,
            "source_render_id": refinement.source_render_id, "prompt": refinement.prompt, "model": refinement.model,
            "status": refinement.status, "image_url": f"/api/projects/{refinement.project_id}/images/{refinement.image_asset_id}/ai-refinements/{refinement.id}/file",
            "created_at": refinement.created_at}


@router.get("/{refinement_id}/file")
def get_refinement_file(project_id: str, image_id: str, refinement_id: str, session: Session = Depends(get_db)) -> FileResponse:
    image = find_image(session, project_id, image_id)
    refinement = session.scalar(select(AiRefinement).where(
        AiRefinement.id == refinement_id, AiRefinement.project_id == image.project_id,
        AiRefinement.image_asset_id == image.id, AiRefinement.status == "succeeded",
    ))
    if refinement is None or not refinement.output_path:
        raise HTTPException(status_code=404, detail="AI refinement not found")
    path = (settings.storage_root / refinement.output_path).resolve()
    if settings.storage_root.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="AI refinement file not found")
    return FileResponse(path, media_type="image/png", filename=f"ai-refinement-{refinement.id}.png")
