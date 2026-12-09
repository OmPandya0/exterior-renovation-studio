from collections.abc import Iterator
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db.session import Database, sqlite_url
from app.main import create_app
from app.services.material_seed import seed_demo_materials


@pytest.fixture()
def material_client(tmp_path: Path) -> Iterator[tuple[TestClient, Database]]:
    database = Database(sqlite_url(tmp_path / "materials-test.db"))
    with TestClient(create_app(database)) as client:
        yield client, database


def material_payload(name: str = "Custom Render") -> dict:
    return {"name": name, "category": "texture_finish", "description": "Local test material", "unit": "square_foot", "coverage_per_unit": "1", "unit_rate": "275.50", "wastage_percentage": "7.5", "color": "#AABBCC", "active": True}


def create_material(client: TestClient, name: str = "Custom Render") -> dict:
    response = client.post("/api/materials", json=material_payload(name))
    assert response.status_code == 201
    return response.json()


def setup_region(client: TestClient, project_name: str = "Material Project") -> tuple[str, str]:
    project = client.post("/api/projects", json={"name": project_name}).json()
    image = Image.new("RGB", (80, 60), color=(80, 120, 100))
    buffer = BytesIO()
    image.save(buffer, "JPEG")
    asset = client.post(f"/api/projects/{project['id']}/images", files={"image": ("facade.jpg", buffer.getvalue(), "image/jpeg")}).json()
    region = client.post(f"/api/projects/{project['id']}/images/{asset['id']}/regions", json={"name": "Wall", "region_type": "exterior_wall", "points": [{"x": 1, "y": 1}, {"x": 70, "y": 1}, {"x": 70, "y": 50}], "color": "#4F8A7D"}).json()
    return project["id"], region["id"]


def test_demo_seed_and_idempotency(material_client: tuple[TestClient, Database]) -> None:
    client, database = material_client
    first = client.get("/api/materials?active=true")
    seed_demo_materials(database)
    second = client.get("/api/materials?active=true")
    assert first.status_code == second.status_code == 200
    assert len(first.json()) == 6
    assert len(second.json()) == 6
    assert all(item["is_demo"] for item in second.json())


def test_material_crud_and_soft_deactivation(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    material = create_material(client)
    fetched = client.get(f"/api/materials/{material['id']}")
    updated = client.patch(f"/api/materials/{material['id']}", json={"unit_rate": "300.25", "active": False})
    assert fetched.status_code == 200
    assert Decimal(str(updated.json()["unit_rate"])) == Decimal("300.25")
    assert updated.json()["active"] is False
    assert client.delete(f"/api/materials/{material['id']}").status_code == 204


@pytest.mark.parametrize("payload", [{"name": "   "}, {"name": "Bad", "unit_rate": "-1"}, {"name": "Bad", "wastage_percentage": "101"}, {"name": "Bad", "category": "invalid"}, {"name": "Bad", "unit": "invalid"}])
def test_material_validation(material_client: tuple[TestClient, Database], payload: dict) -> None:
    client, _ = material_client
    body = material_payload("Bad Material")
    body.update(payload)
    assert client.post("/api/materials", json=body).status_code == 422


def test_material_filtering_and_search(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    response = client.get("/api/materials?category=railing&search=glass&active=true")
    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Glass Railing"]


def test_assignment_crud_and_duplicate_protection(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    project_id, region_id = setup_region(client)
    material = create_material(client)
    url = f"/api/projects/{project_id}/regions/{region_id}/materials"
    created = client.post(url, json={"material_id": material["id"], "notes": "Apply two coats"})
    duplicate = client.post(url, json={"material_id": material["id"]})
    listed = client.get(url)
    updated = client.patch(f"{url}/{created.json()['id']}", json={"notes": "Updated application note"})
    deleted = client.delete(f"{url}/{created.json()['id']}")
    assert created.status_code == 201
    assert duplicate.status_code == 409
    assert len(listed.json()) == 1
    assert updated.status_code == 200
    assert deleted.status_code == 204


def test_inactive_assignment_rejected_and_history_preserved(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    project_id, region_id = setup_region(client)
    material = create_material(client, "Historic Finish")
    url = f"/api/projects/{project_id}/regions/{region_id}/materials"
    assignment = client.post(url, json={"material_id": material["id"]}).json()
    client.patch(f"/api/materials/{material['id']}", json={"active": False})
    rejected = client.post(url, json={"material_id": material["id"]})
    history = client.get(url).json()
    assert rejected.status_code == 409
    assert history[0]["id"] == assignment["id"]
    assert history[0]["material"]["active"] is False


def test_assigned_material_cannot_be_deleted(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    project_id, region_id = setup_region(client)
    material = create_material(client, "Protected Finish")
    client.post(f"/api/projects/{project_id}/regions/{region_id}/materials", json={"material_id": material["id"]})
    assert client.delete(f"/api/materials/{material['id']}").status_code == 409


def test_assignment_project_region_ownership(material_client: tuple[TestClient, Database]) -> None:
    client, _ = material_client
    first_project, first_region = setup_region(client, "First Project")
    second_project, second_region = setup_region(client, "Second Project")
    material = create_material(client, "Ownership Material")
    wrong_project = client.post(f"/api/projects/{second_project}/regions/{first_region}/materials", json={"material_id": material["id"]})
    missing_assignment = client.get(f"/api/projects/{first_project}/regions/{second_region}/materials")
    assert wrong_project.status_code == 404
    assert missing_assignment.status_code == 404

