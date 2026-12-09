import base64
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import sam as sam_routes
from app.api.routes import images as image_routes
from app.db.session import Database, sqlite_url
from app.main import create_app
from app.services.image_storage import ImageStorage
from app.services.mask_storage import MaskStorage
from app.services.sam_client import SamServiceError


@pytest.fixture()
def sam_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Path]]:
    database = Database(sqlite_url(tmp_path / "sam.db"))
    root = tmp_path / "projects"
    monkeypatch.setattr(sam_routes, "storage", ImageStorage(root))
    monkeypatch.setattr(image_routes, "storage", sam_routes.storage)
    monkeypatch.setattr(sam_routes, "mask_storage", MaskStorage(root))
    with TestClient(create_app(database)) as client:
        yield client, root


def image_bytes(size=(20, 20), color=(100, 100, 100)) -> bytes:
    output = BytesIO()
    Image.new("RGB", size, color).save(output, format="PNG")
    return output.getvalue()


def mask_base64(mask: np.ndarray) -> str:
    output = BytesIO()
    Image.fromarray(mask.astype(np.uint8), mode="L").save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode("ascii")


def setup_image(client: TestClient) -> tuple[str, dict]:
    project = client.post("/api/projects", json={"name": "SAM Project"}).json()
    image = client.post(f"/api/projects/{project['id']}/images", files={"image": ("house.png", image_bytes(), "image/png")}).json()
    return project["id"], image


def sam_result(width=20, height=20, masks=None):
    return {"prompt_type": "text", "prompt_value": "house window", "image_dimensions": {"width": width, "height": height}, "mask_count": len(masks or []), "masks": masks or [], "inference_seconds": 0.1}


def candidate(mask: np.ndarray) -> dict:
    return {"png_base64": mask_base64(mask), "width": mask.shape[1], "height": mask.shape[0], "prompt_type": "text", "prompt_value": "house window", "confidence": 0.8, "bounding_box_xyxy": [2, 2, 10, 10]}


def test_sam_status_offline_does_not_break_app(sam_client, monkeypatch):
    def offline():
        raise SamServiceError("offline")

    monkeypatch.setattr(sam_routes, "health", offline)
    response = sam_client[0].get("/api/sam/status")
    assert response.status_code == 200
    assert response.json()["available"] is False


def test_text_proxy_retrieves_owned_image_and_supports_zero_masks(sam_client, monkeypatch):
    client, _ = sam_client
    project_id, image = setup_image(client)
    captured = {}

    def fake_text(data, filename, mime_type, concept):
        captured.update({"data": data, "filename": filename, "mime_type": mime_type, "concept": concept})
        return sam_result(image["width"], image["height"])

    monkeypatch.setattr(sam_routes, "segment_text", fake_text)
    response = client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/text", json={"concept": "house window"})
    assert response.status_code == 200
    assert response.json()["mask_count"] == 0
    assert captured["filename"] == "house.png" and captured["mime_type"] == "image/png" and captured["data"]


def test_box_proxy_validates_image_bounds_and_service_failure(sam_client, monkeypatch):
    client, _ = sam_client
    project_id, image = setup_image(client)
    monkeypatch.setattr(sam_routes, "segment_box", lambda *_args: sam_result(image["width"], image["height"]))
    valid = client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/box", json={"x1": 1, "y1": 1, "x2": 10, "y2": 10})
    invalid = client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/box", json={"x1": 10, "y1": 1, "x2": 1, "y2": 10})
    assert valid.status_code == 200
    assert invalid.status_code == 422

    def failed(*_args):
        raise SamServiceError("offline")

    monkeypatch.setattr(sam_routes, "segment_box", failed)
    assert client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/box", json={"x1": 1, "y1": 1, "x2": 10, "y2": 10}).status_code == 503


def test_accept_preserves_exact_mask_and_records_provenance(sam_client):
    client, root = sam_client
    project_id, image = setup_image(client)
    mask = np.zeros((20, 20), dtype=np.uint8)
    mask[2:12, 3:14] = 255
    response = client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/sam/accept", json={"mask_png_base64": mask_base64(mask), "width": 20, "height": 20, "prompt_type": "text", "prompt_value": "house window", "name": "AI window", "region_type": "window", "color": "#55AA77", "confidence": 0.8})
    assert response.status_code == 201
    region = response.json()
    assert region["provenance"] == "sam3.1"
    saved = np.array(Image.open(root / project_id / "masks" / image["id"] / f"{region['id']}.png"))
    assert np.array_equal(saved, mask)
    assert client.get(f"/api/projects/{project_id}/images/{image['id']}/regions").json()[0]["id"] == region["id"]


def test_rejected_candidate_creates_no_region(sam_client):
    client, _ = sam_client
    project_id, image = setup_image(client)
    response = client.post(f"/api/sam/projects/{project_id}/images/{image['id']}/sam/accept", json={"mask_png_base64": "not-base64", "width": 20, "height": 20, "prompt_type": "text", "prompt_value": "roof", "name": "Bad", "region_type": "roof_edge", "color": "#AA5533"})
    assert response.status_code == 422
    assert client.get(f"/api/projects/{project_id}/images/{image['id']}/regions").json() == []
