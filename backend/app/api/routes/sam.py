import base64
import binascii
import io
from datetime import datetime, timezone
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.api.routes.images import find_image, storage
from app.core.config import settings
from app.db.session import get_db
from app.models.building_region import BuildingRegion, RegionType
from app.schemas.building_region import BuildingRegionRead, RegionPoint
from app.schemas.sam import SamBoxRequest, SamCandidateAccept, SamTextRequest
from app.services.mask_storage import MaskStorage
from app.services.region_validation import validate_polygon
from app.services.sam_client import SamServiceError, health, segment_box, segment_text


router = APIRouter(prefix="/sam", tags=["sam"])
mask_storage = MaskStorage(settings.storage_root)


def sam_error(exc: SamServiceError) -> HTTPException:
    if exc.timeout:
        return HTTPException(status_code=504, detail="SAM service timed out")
    if exc.status_code is not None:
        return HTTPException(status_code=502, detail="SAM service rejected the request")
    return HTTPException(status_code=503, detail="SAM service is unavailable")


def source_bytes(project_id: str, image_id: str, session: Session) -> tuple[Any, bytes]:
    image = find_image(session, project_id, image_id)
    try:
        path = storage.resolve_asset(image.storage_path)
        return image, path.read_bytes()
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=404, detail="Image file not found") from exc


def validate_service_result(result: dict[str, Any], image: Any, project_id: str, image_id: str) -> dict[str, Any]:
    dimensions = result.get("image_dimensions")
    if dimensions != {"width": image.width, "height": image.height}:
        raise HTTPException(status_code=502, detail="SAM returned mask dimensions that do not match the source image")
    masks = result.get("masks")
    if not isinstance(masks, list) or result.get("mask_count") != len(masks):
        raise HTTPException(status_code=502, detail="SAM returned an invalid candidate list")
    for candidate in masks:
        try:
            raw = base64.b64decode(candidate["png_base64"], validate=True)
            decoded = Image.open(io.BytesIO(raw)).convert("L")
            decoded.load()
        except (KeyError, binascii.Error, UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=502, detail="SAM returned an invalid mask") from exc
        if decoded.size != (image.width, image.height) or not set(decoded.getdata()).issubset({0, 255}):
            raise HTTPException(status_code=502, detail="SAM returned a non-binary or misaligned mask")
    return {**result, "project_id": project_id, "image_id": image_id, "source_image_dimensions": dimensions}


@router.get("/status")
def sam_status() -> dict[str, Any]:
    try:
        result = health()
        return {"available": True, **result}
    except SamServiceError as exc:
        return {"available": False, "ready": False, "model_version": "sam3.1", "error": str(exc)}


@router.post("/projects/{project_id}/images/{image_id}/text")
def sam_text(project_id: str, image_id: str, payload: SamTextRequest, session: Session = Depends(get_db)) -> dict[str, Any]:
    image, data = source_bytes(project_id, image_id, session)
    try:
        result = segment_text(data, image.original_filename, image.mime_type, payload.concept.strip())
        return validate_service_result(result, image, project_id, image_id)
    except SamServiceError as exc:
        raise sam_error(exc) from exc


@router.post("/projects/{project_id}/images/{image_id}/box")
def sam_box(project_id: str, image_id: str, payload: SamBoxRequest, session: Session = Depends(get_db)) -> dict[str, Any]:
    image, data = source_bytes(project_id, image_id, session)
    box = (payload.x1, payload.y1, payload.x2, payload.y2)
    if not all(np.isfinite(value) for value in box) or not (0 <= payload.x1 < payload.x2 <= image.width and 0 <= payload.y1 < payload.y2 <= image.height):
        raise HTTPException(status_code=422, detail="Box must be inside the original image bounds")
    try:
        result = segment_box(data, image.original_filename, image.mime_type, box)
        return validate_service_result(result, image, project_id, image_id)
    except SamServiceError as exc:
        raise sam_error(exc) from exc


def mask_and_points(payload: SamCandidateAccept, image: Any) -> tuple[np.ndarray, list[dict[str, float]]]:
    if payload.width != image.width or payload.height != image.height:
        raise HTTPException(status_code=422, detail="Candidate dimensions do not match the source image")
    try:
        raw = base64.b64decode(payload.mask_png_base64, validate=True)
        decoded = Image.open(io.BytesIO(raw)).convert("L")
        decoded.load()
    except (binascii.Error, UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=422, detail="Candidate mask is not a valid PNG") from exc
    if decoded.size != (image.width, image.height):
        raise HTTPException(status_code=422, detail="Candidate mask dimensions do not match the source image")
    mask = np.asarray(decoded, dtype=np.uint8)
    if not set(np.unique(mask)).issubset({0, 255}) or not np.any(mask):
        raise HTTPException(status_code=422, detail="Candidate mask must be non-empty and binary")
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    significant = [contour for contour in contours if cv2.contourArea(contour) >= max(4.0, image.width * image.height * 0.0005)]
    if len(significant) != 1:
        raise HTTPException(status_code=422, detail="Candidate has multiple disconnected components; review components separately")
    contour = significant[0]
    epsilon = max(1.0, cv2.arcLength(contour, True) * 0.002)
    polygon = cv2.approxPolyDP(contour, epsilon, True).reshape(-1, 2)
    points = [{"x": float(x), "y": float(y)} for x, y in polygon]
    if len(points) < 3:
        raise HTTPException(status_code=422, detail="Candidate mask has no editable polygon boundary")
    validate_polygon([RegionPoint(**point) for point in points], image.width, image.height)
    return mask, points


def automatic_sam_name(session: Session, project_id: str, region_type: str, requested: str) -> str:
    # Preserve an explicitly edited name; replace only the editor's generic defaults.
    if requested.strip() and requested.strip().lower() not in {"new region", "sam suggestion"}:
        return requested.strip()
    labels = {"exterior_wall": "Exterior-Wall", "balcony_wall": "Balcony", "pillar": "Pillar", "parapet": "Parapet", "window": "Window", "door": "Door", "railing": "Railing", "gate": "Gate", "roof_edge": "Roof-Edge", "decorative_panel": "Decorative-Panel"}
    label = labels.get(region_type, region_type.replace("_", "-").title())
    existing = session.scalars(select(BuildingRegion.name).where(BuildingRegion.project_id == project_id)).all()
    number = 1
    while f"{label}-{number}-SAM" in existing:
        number += 1
    return f"{label}-{number}-SAM"


@router.post("/projects/{project_id}/images/{image_id}/accept", response_model=BuildingRegionRead, status_code=201)
@router.post("/projects/{project_id}/images/{image_id}/sam/accept", response_model=BuildingRegionRead, status_code=201, include_in_schema=False)
def accept_sam_candidate(project_id: str, image_id: str, payload: SamCandidateAccept, session: Session = Depends(get_db)) -> BuildingRegion:
    image, _ = source_bytes(project_id, image_id, session)
    try:
        region_type = RegionType(payload.region_type)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid region type") from exc
    mask, points = mask_and_points(payload, image)
    region = BuildingRegion(
        project_id=image.project_id,
        image_asset_id=image.id,
        name=automatic_sam_name(session, image.project_id, region_type.value, payload.name),
        region_type=region_type.value,
        points=points,
        color=payload.color.upper(),
        notes=f"SAM 3.1 suggestion: {payload.prompt_value}",
        provenance="sam3.1",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    try:
        session.add(region)
        session.flush()
        mask_storage.write_binary(image.project_id, image.id, region.id, mask, image.width, image.height)
        session.commit()
        session.refresh(region)
        return region
    except Exception as exc:
        session.rollback()
        if region.id:
            mask_storage.delete(image.project_id, image.id, region.id)
        raise HTTPException(status_code=500, detail="Unable to save accepted SAM region") from exc
