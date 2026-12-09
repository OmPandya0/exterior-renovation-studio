from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import images as image_routes
from app.api.routes import projects as project_routes
from app.api.routes import regions as region_routes
from app.api.routes import renders as render_routes
from app.db.session import Database, sqlite_url
from app.main import create_app
from app.services.image_storage import ImageStorage
from app.services.mask_storage import MaskStorage
from app.services.render_storage import RenderStorage


@pytest.fixture()
def render_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Path]]:
    database = Database(sqlite_url(tmp_path / "renders.db"))
    root = tmp_path / "projects"
    monkeypatch.setattr(image_routes, "storage", ImageStorage(root))
    monkeypatch.setattr(project_routes, "storage", ImageStorage(root))
    monkeypatch.setattr(region_routes, "mask_storage", MaskStorage(root))
    monkeypatch.setattr(image_routes, "mask_storage", MaskStorage(root))
    monkeypatch.setattr(render_routes, "mask_storage", MaskStorage(root))
    monkeypatch.setattr(render_routes, "render_storage", RenderStorage(root))
    monkeypatch.setattr(render_routes, "image_storage", ImageStorage(root))
    monkeypatch.setattr(image_routes, "render_storage", RenderStorage(root))
    monkeypatch.setattr(project_routes, "render_storage", RenderStorage(root))
    with TestClient(create_app(database)) as client:
        yield client, root


def image_bytes() -> bytes:
    output = BytesIO()
    Image.new("RGB", (20, 20), (100, 100, 100)).save(output, format="PNG")
    return output.getvalue()


def setup_render(client: TestClient):
    project = client.post("/api/projects", json={"name": "Render QA"}).json()
    image = client.post(f"/api/projects/{project['id']}/images", files={"image": ("front.png", image_bytes(), "image/png")}).json()
    region = client.post(f"/api/projects/{project['id']}/images/{image['id']}/regions", json={"name": "Wall", "region_type": "exterior_wall", "points": [{"x": 1, "y": 1}, {"x": 10, "y": 1}, {"x": 10, "y": 10}]}).json()
    material = client.get("/api/materials", params={"active": True}).json()[0]
    assignment = client.post(f"/api/projects/{project['id']}/regions/{region['id']}/materials", json={"material_id": material["id"]}).json()
    return project, image, region, material, assignment


def test_render_persists_lists_gets_deletes_and_protects_ownership(render_client):
    client, root = render_client
    project, image, _region, _material, _assignment = setup_render(client)
    url = f"/api/projects/{project['id']}/images/{image['id']}/renders"
    created = client.post(url, json={"settings": {}})
    assert created.status_code == 201
    render = created.json()
    assert render["status"] == "succeeded"
    assert client.get(url).json()[0]["id"] == render["id"]
    assert client.get(f"{url}/{render['id']}").status_code == 200
    assert client.get(f"{url}/{render['id']}/file").status_code == 200
    other = client.post("/api/projects", json={"name": "Other"}).json()
    assert client.get(f"/api/projects/{other['id']}/images/{image['id']}/renders/{render['id']}").status_code == 404
    output = root / project["id"] / "renders" / f"{render['id']}.png"
    assert output.exists()
    assert client.delete(f"{url}/{render['id']}").status_code == 204
    assert not output.exists()


def test_image_and_project_delete_clean_render_files(render_client):
    client, root = render_client
    project, image, _region, _material, _assignment = setup_render(client)
    url = f"/api/projects/{project['id']}/images/{image['id']}/renders"
    render = client.post(url, json={"settings": {}}).json()
    output = root / project["id"] / "renders" / f"{render['id']}.png"
    assert output.exists()
    assert client.delete(f"/api/projects/{project['id']}/images/{image['id']}").status_code == 204
    assert not output.exists()

    project2, image2, _region2, _material2, _assignment2 = setup_render(client)
    url2 = f"/api/projects/{project2['id']}/images/{image2['id']}/renders"
    render2 = client.post(url2, json={"settings": {}}).json()
    output2 = root / project2["id"] / "renders" / f"{render2['id']}.png"
    assert client.delete(f"/api/projects/{project2['id']}").status_code == 204
    assert not output2.exists()


def test_render_rejects_no_active_assignment(render_client):
    client, _root = render_client
    project = client.post("/api/projects", json={"name": "No Assignment"}).json()
    image = client.post(f"/api/projects/{project['id']}/images", files={"image": ("front.png", image_bytes(), "image/png")}).json()
    client.post(f"/api/projects/{project['id']}/images/{image['id']}/regions", json={"name": "Wall", "region_type": "exterior_wall", "points": [{"x": 1, "y": 1}, {"x": 10, "y": 1}, {"x": 10, "y": 10}]}).json()
    response = client.post(f"/api/projects/{project['id']}/images/{image['id']}/renders", json={"settings": {}})
    assert response.status_code == 422
    assert "active material" in response.json()["detail"]


def test_region_allows_one_active_material_and_explicit_replacement(render_client):
    client, _root = render_client
    project, image, region, first, _assignment = setup_render(client)
    second = client.post("/api/materials", json={"name": "QA Replacement", "category": "exterior_paint", "unit": "litre", "unit_rate": 1, "color": "#00FF00", "render_type": "paint"}).json()
    rejected = client.post(f"/api/projects/{project['id']}/regions/{region['id']}/materials", json={"material_id": second["id"]})
    assert rejected.status_code == 409
    replaced = client.post(f"/api/projects/{project['id']}/regions/{region['id']}/materials/replace", json={"material_id": second["id"]})
    assert replaced.status_code == 200
    assignments = client.get(f"/api/projects/{project['id']}/regions/{region['id']}/materials").json()
    assert len([item for item in assignments if item["material"]["active"]]) == 1
    assert assignments[0]["material_id"] == second["id"]
