from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.routes.projects import find_project
from app.core.config import settings
from app.db.session import get_db
from app.models.image_asset import ImageAsset
from app.models.building_region import BuildingRegion
from app.models.render import Render
from app.schemas.image_asset import ImageAssetRead
from app.services.image_storage import ImageStorage, ImageValidationError, MAX_IMAGE_BYTES
from app.services.mask_storage import MaskStorage
from app.services.render_storage import RenderStorage

router = APIRouter(prefix="/projects/{project_id}/images", tags=["images"])
storage = ImageStorage(settings.storage_root)
mask_storage = MaskStorage(settings.storage_root)
render_storage = RenderStorage(settings.storage_root)


def normalize_id(value: str, detail: str) -> str:
    try:
        return str(UUID(value))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=detail) from exc


def find_image(session: Session, project_id: str, image_id: str) -> ImageAsset:
    normalized_project_id = normalize_id(project_id, "Project not found")
    normalized_image_id = normalize_id(image_id, "Image not found")
    image = session.scalar(
        select(ImageAsset).where(
            ImageAsset.id == normalized_image_id,
            ImageAsset.project_id == normalized_project_id,
        )
    )
    if image is None:
        raise HTTPException(status_code=404, detail="Image not found")
    return image


@router.post("", response_model=ImageAssetRead, status_code=status.HTTP_201_CREATED)
async def upload_image(
    project_id: str,
    image: UploadFile = File(...),
    display_name: str | None = Form(default=None),
    session: Session = Depends(get_db),
) -> ImageAsset:
    project = find_project(session, project_id)
    if session.query(ImageAsset).filter(ImageAsset.project_id == project.id).count() >= 5:
        raise HTTPException(status_code=409, detail="A project can contain a maximum of five images")
    data = await image.read(MAX_IMAGE_BYTES + 1)
    try:
        validated = storage.validate(image.filename, image.content_type, data)
    except ImageValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    stored_filename, storage_path = storage.write(project.id, validated)
    asset = ImageAsset(
        project_id=project.id,
        original_filename=validated.original_filename,
        display_name=(display_name or Path(validated.original_filename).stem).strip()[:120] or Path(validated.original_filename).stem[:120],
        stored_filename=stored_filename,
        storage_path=storage_path,
        mime_type=validated.mime_type,
        file_size_bytes=len(validated.data),
        width=validated.width,
        height=validated.height,
        created_at=datetime.now(timezone.utc),
    )
    try:
        session.add(asset)
        session.commit()
        session.refresh(asset)
        return asset
    except SQLAlchemyError as exc:
        session.rollback()
        storage.delete_asset(storage_path)
        raise HTTPException(status_code=500, detail="Unable to save image metadata") from exc


@router.patch("/{image_id}", response_model=ImageAssetRead)
def rename_image(project_id: str, image_id: str, display_name: str = Form(...), session: Session = Depends(get_db)) -> ImageAsset:
    image = find_image(session, project_id, image_id)
    name = display_name.strip()
    if not name or len(name) > 120:
        raise HTTPException(status_code=422, detail="Image name must contain 1 to 120 characters")
    image.display_name = name
    session.commit()
    session.refresh(image)
    return image


@router.get("", response_model=list[ImageAssetRead])
def list_images(project_id: str, session: Session = Depends(get_db)) -> list[ImageAsset]:
    project = find_project(session, project_id)
    return list(
        session.scalars(
            select(ImageAsset)
            .where(ImageAsset.project_id == project.id)
            .order_by(ImageAsset.created_at.asc())
        ).all()
    )


@router.get("/{image_id}/file")
def retrieve_image(project_id: str, image_id: str, session: Session = Depends(get_db)) -> FileResponse:
    image = find_image(session, project_id, image_id)
    try:
        path = storage.resolve_asset(image.storage_path)
    except ImageValidationError as exc:
        raise HTTPException(status_code=404, detail="Image file not found") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Image file not found")
    return FileResponse(path, media_type=image.mime_type, filename=image.original_filename)


@router.delete("/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_image(project_id: str, image_id: str, session: Session = Depends(get_db)) -> None:
    image = find_image(session, project_id, image_id)
    path: Path | None = None
    original_bytes: bytes | None = None
    deleted_masks: list[tuple[Path, bytes]] = []
    deleted_renders: list[tuple[Path, bytes]] = []
    try:
        path = storage.resolve_asset(image.storage_path)
        original_bytes = path.read_bytes() if path.is_file() else None
        if path.is_file():
            path.unlink()
        regions = list(session.scalars(select(BuildingRegion).where(BuildingRegion.image_asset_id == image.id)).all())
        for region in regions:
            mask_path = mask_storage.path_for(image.project_id, image.id, region.id)
            if mask_path.is_file():
                deleted_masks.append((mask_path, mask_path.read_bytes()))
                mask_path.unlink()
        renders = list(session.scalars(select(Render).where(Render.image_asset_id == image.id)).all())
        for render in renders:
            render_path = render_storage.path_for(image.project_id, render.id)
            if render_path.is_file():
                deleted_renders.append((render_path, render_path.read_bytes()))
                render_path.unlink()
        session.delete(image)
        session.commit()
    except (OSError, SQLAlchemyError, ImageValidationError) as exc:
        session.rollback()
        try:
            if original_bytes is not None and path is not None and not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(original_bytes)
            for mask_path, mask_data in deleted_masks:
                if not mask_path.exists():
                    mask_path.parent.mkdir(parents=True, exist_ok=True)
                    mask_path.write_bytes(mask_data)
            for render_path, render_data in deleted_renders:
                if not render_path.exists():
                    render_path.parent.mkdir(parents=True, exist_ok=True)
                    render_path.write_bytes(render_data)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail="Unable to delete image") from exc

