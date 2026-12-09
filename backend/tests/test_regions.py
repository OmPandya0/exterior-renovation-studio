from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import images as image_routes
from app.api.routes import projects as project_routes
from app.api.routes import regions as region_routes
from app.db.session import Database, sqlite_url
from app.main import create_app
from app.services.image_storage import ImageStorage
from app.services.mask_storage import MaskStorage


@pytest.fixture()
def region_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Path]]:
    database = Database(sqlite_url(tmp_path / "regions-test.db"))
    image_storage = ImageStorage(tmp_path / "projects")
    mask_storage = MaskStorage(tmp_path / "projects")
    monkeypatch.setattr(image_routes, "storage", image_storage)
    monkeypatch.setattr(project_routes, "storage", image_storage)
    monkeypatch.setattr(image_routes, "mask_storage", mask_storage)
    monkeypatch.setattr(project_routes, "mask_storage", mask_storage)
    monkeypatch.setattr(region_routes, "mask_storage", mask_storage)
    with TestClient(create_app(database)) as client:
        yield client, tmp_path


def image_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (80, 60), color=(100, 140, 120)).save(output, "JPEG")
    return output.getvalue()


def setup_image(client: TestClient, name: str = "Region Project") -> tuple[str, str]:
    project = client.post("/api/projects", json={"name": name}).json()
    image = client.post(
        f"/api/projects/{project['id']}/images",
        files={"image": ("facade.jpg", image_bytes(), "image/jpeg")},
    ).json()
    return project["id"], image["id"]


def region_payload(points: list[dict[str, float]] | None = None) -> dict:
    return {
        "name": "Front wall",
        "region_type": "exterior_wall",
        "points": points or [{"x": 5, "y": 5}, {"x": 70, "y": 5}, {"x": 70, "y": 50}, {"x": 5, "y": 50}],
        "color": "#4F8A7D",
        "notes": "Manual annotation",
    }


def create_region(client: TestClient, project_id: str, image_id: str, payload: dict | None = None) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/images/{image_id}/regions",
        json=payload or region_payload(),
    )
    assert response.status_code == 201
    return response.json()


def test_region_creation_listing_retrieval(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    region = create_region(client, project_id, image_id)

    assert client.get(f"/api/projects/{project_id}/images/{image_id}/regions").json()[0]["id"] == region["id"]
    assert client.get(f"/api/projects/{project_id}/regions/{region['id']}").json()["name"] == "Front wall"


def test_region_update_and_delete(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    region = create_region(client, project_id, image_id)
    updated = client.patch(
        f"/api/projects/{project_id}/regions/{region['id']}",
        json={"name": "Updated wall", "region_type": "window", "color": "#AA5500"},
    )
    deleted = client.delete(f"/api/projects/{project_id}/regions/{region['id']}")
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated wall"
    assert deleted.status_code == 204
    assert client.get(f"/api/projects/{project_id}/regions/{region['id']}").status_code == 404


def test_invalid_region_type_and_vertex_count(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    invalid_type = client.post(
        f"/api/projects/{project_id}/images/{image_id}/regions",
        json={**region_payload(), "region_type": "foundation"},
    )
    too_many = client.post(
        f"/api/projects/{project_id}/images/{image_id}/regions",
        json={**region_payload(), "points": [{"x": 1, "y": 1}] * 501},
    )
    assert invalid_type.status_code == 422
    assert too_many.status_code == 422


@pytest.mark.parametrize(
    "points",
    [
        [{"x": 1, "y": 1}, {"x": 2, "y": 2}],
        [{"x": -1, "y": 1}, {"x": 20, "y": 2}, {"x": 2, "y": 20}],
        [{"x": 1, "y": 1}, {"x": 1, "y": 1}, {"x": 1, "y": 1}],
        [{"x": 0, "y": 0}, {"x": 10, "y": 10}, {"x": 20, "y": 20}],
    ],
)
def test_invalid_polygons(region_client: tuple[TestClient, Path], points: list[dict[str, float]]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    response = client.post(
        f"/api/projects/{project_id}/images/{image_id}/regions",
        json={**region_payload(), "points": points},
    )
    assert response.status_code == 422


def test_nan_coordinate_is_rejected(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    response = client.post(
        f"/api/projects/{project_id}/images/{image_id}/regions",
        content='{"name":"bad","region_type":"other","points":[{"x":NaN,"y":1},{"x":2,"y":2},{"x":3,"y":1}]}',
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422


def test_image_project_ownership_and_missing_resources(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    first_project, image_id = setup_image(client, "First")
    second_project, _ = setup_image(client, "Second")
    mismatch = client.post(
        f"/api/projects/{second_project}/images/{image_id}/regions", json=region_payload()
    )
    missing_image = client.get(f"/api/projects/{first_project}/images/00000000-0000-0000-0000-000000000000/regions")
    missing_region = client.get(f"/api/projects/{first_project}/regions/00000000-0000-0000-0000-000000000000")
    assert mismatch.status_code == 404
    assert missing_image.status_code == 404
    assert missing_region.status_code == 404


def test_mask_dimensions_and_pixel_values(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    region = create_region(client, project_id, image_id)
    response = client.get(f"/api/projects/{project_id}/regions/{region['id']}/mask")
    mask = Image.open(BytesIO(response.content))
    assert response.status_code == 200
    assert mask.size == (80, 60)
    assert mask.mode == "L"
    assert set(mask.getdata()).issubset({0, 255})
    assert mask.getpixel((20, 20)) == 255
    assert mask.getpixel((0, 0)) == 0


def test_mask_regenerates_after_polygon_update(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    region = create_region(client, project_id, image_id)
    first = client.get(f"/api/projects/{project_id}/regions/{region['id']}/mask").content
    client.patch(
        f"/api/projects/{project_id}/regions/{region['id']}",
        json={"points": [{"x": 40, "y": 5}, {"x": 75, "y": 5}, {"x": 75, "y": 55}, {"x": 40, "y": 55}]},
    )
    second = client.get(f"/api/projects/{project_id}/regions/{region['id']}/mask").content
    assert first != second


def test_region_cleanup_after_image_and_project_delete(region_client: tuple[TestClient, Path]) -> None:
    client, _ = region_client
    project_id, image_id = setup_image(client)
    region = create_region(client, project_id, image_id)
    mask_url = f"/api/projects/{project_id}/regions/{region['id']}/mask"
    assert client.delete(f"/api/projects/{project_id}/images/{image_id}").status_code == 204
    assert client.get(mask_url).status_code == 404

    project_id, image_id = setup_image(client, "Project cleanup")
    region = create_region(client, project_id, image_id)
    assert client.delete(f"/api/projects/{project_id}").status_code == 204
    assert client.get(f"/api/projects/{project_id}/regions/{region['id']}").status_code == 404

