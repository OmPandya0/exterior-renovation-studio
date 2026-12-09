from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.db.session import Database, sqlite_url
from app.main import create_app


@pytest.fixture()
def project_client(tmp_path: Path) -> Iterator[tuple[TestClient, Path]]:
    database_path = tmp_path / "renovation-test.db"
    database = Database(sqlite_url(database_path))
    application = create_app(database)
    with TestClient(application) as client:
        yield client, database_path


def create_payload(name: str = "Oak Street Exterior") -> dict[str, str]:
    return {
        "name": name,
        "description": "Refresh the front elevation.",
        "property_location": "12 Oak Street",
    }


def test_database_initialization(project_client: tuple[TestClient, Path]) -> None:
    _client, database_path = project_client
    assert database_path.exists()


def test_project_creation(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    response = client.post("/api/projects", json=create_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Oak Street Exterior"
    assert body["status"] == "draft"
    assert len(body["id"]) == 36


def test_project_listing(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    client.post("/api/projects", json=create_payload("First Project"))
    client.post("/api/projects", json=create_payload("Second Project"))

    response = client.get("/api/projects")

    assert response.status_code == 200
    assert {project["name"] for project in response.json()} == {
        "First Project",
        "Second Project",
    }


def test_project_retrieval(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    created = client.post("/api/projects", json=create_payload()).json()

    response = client.get(f"/api/projects/{created['id']}")

    assert response.status_code == 200
    assert response.json()["id"] == created["id"]


def test_project_update(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    created = client.post("/api/projects", json=create_payload()).json()

    response = client.patch(
        f"/api/projects/{created['id']}",
        json={"name": "Updated Exterior", "status": "in_progress"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Updated Exterior"
    assert response.json()["status"] == "in_progress"


def test_project_deletion(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    created = client.post("/api/projects", json=create_payload()).json()

    response = client.delete(f"/api/projects/{created['id']}")

    assert response.status_code == 204
    assert client.get(f"/api/projects/{created['id']}").status_code == 404


def test_nonexistent_project_returns_404(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client

    assert client.get("/api/projects/00000000-0000-0000-0000-000000000000").status_code == 404
    assert client.get("/api/projects/not-a-uuid").status_code == 404


@pytest.mark.parametrize("name", ["", "   "])
def test_invalid_project_names(
    project_client: tuple[TestClient, Path], name: str
) -> None:
    client, _ = project_client

    response = client.post("/api/projects", json={"name": name})

    assert response.status_code == 422


def test_invalid_status(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    created = client.post("/api/projects", json=create_payload()).json()

    response = client.patch(
        f"/api/projects/{created['id']}", json={"status": "planned"}
    )

    assert response.status_code == 422


def test_dashboard_statistics(project_client: tuple[TestClient, Path]) -> None:
    client, _ = project_client
    draft = client.post("/api/projects", json=create_payload("Draft")).json()
    in_progress = client.post("/api/projects", json=create_payload("In Progress")).json()
    completed = client.post("/api/projects", json=create_payload("Completed")).json()
    client.patch(f"/api/projects/{in_progress['id']}", json={"status": "in_progress"})
    client.patch(f"/api/projects/{completed['id']}", json={"status": "completed"})

    response = client.get("/api/dashboard/stats")

    assert response.status_code == 200
    assert response.json() == {
        "total_projects": 3,
        "draft_projects": 1,
        "in_progress_projects": 1,
        "completed_projects": 1,
    }


def test_database_persistence_across_reinitialization(tmp_path: Path) -> None:
    database_path = tmp_path / "persistent.db"
    first_app = create_app(Database(sqlite_url(database_path)))
    with TestClient(first_app) as first_client:
        created = first_client.post("/api/projects", json=create_payload()).json()

    second_app = create_app(Database(sqlite_url(database_path)))
    with TestClient(second_app) as second_client:
        response = second_client.get(f"/api/projects/{created['id']}")

    assert response.status_code == 200
    assert response.json()["name"] == "Oak Street Exterior"
    assert "projects" in inspect(Database(sqlite_url(database_path)).engine).get_table_names()


def test_independent_projects_do_not_overwrite_one_another(
    project_client: tuple[TestClient, Path],
) -> None:
    client, _ = project_client
    first = client.post("/api/projects", json=create_payload("First")).json()
    second = client.post("/api/projects", json=create_payload("Second")).json()

    assert first["id"] != second["id"]
    assert client.get(f"/api/projects/{first['id']}").json()["name"] == "First"
    assert client.get(f"/api/projects/{second['id']}").json()["name"] == "Second"

