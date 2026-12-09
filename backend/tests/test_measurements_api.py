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
def measurement_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    database = Database(sqlite_url(tmp_path / "measurements-api.db"))
    image_storage = ImageStorage(tmp_path / "projects")
    mask_storage = MaskStorage(tmp_path / "projects")
    monkeypatch.setattr(image_routes, "storage", image_storage)
    monkeypatch.setattr(project_routes, "storage", image_storage)
    monkeypatch.setattr(image_routes, "mask_storage", mask_storage)
    monkeypatch.setattr(project_routes, "mask_storage", mask_storage)
    monkeypatch.setattr(region_routes, "mask_storage", mask_storage)
    with TestClient(create_app(database)) as client:
        yield client


def _image() -> bytes:
    output = BytesIO()
    Image.new("RGB", (80, 60), color=(100, 140, 120)).save(output, "JPEG")
    return output.getvalue()


def _setup(client: TestClient) -> tuple[str, str, str]:
    project = client.post("/api/projects", json={"name": "Measurement project"}).json()
    image = client.post(
        f"/api/projects/{project['id']}/images",
        files={"image": ("facade.jpg", _image(), "image/jpeg")},
    ).json()
    region = client.post(
        f"/api/projects/{project['id']}/images/{image['id']}/regions",
        json={
            "name": "Front wall",
            "region_type": "exterior_wall",
            "points": [{"x": 5, "y": 5}, {"x": 70, "y": 5}, {"x": 70, "y": 50}, {"x": 5, "y": 50}],
            "color": "#4F8A7D",
        },
    ).json()
    return project["id"], image["id"], region["id"]


def test_empty_measurement_is_unmeasured_and_round_trips(measurement_client: TestClient) -> None:
    project_id, _image_id, region_id = _setup(measurement_client)

    listed = measurement_client.get(f"/api/projects/{project_id}/measurements")
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["region_id"] == region_id
    assert listed.json()[0]["measurement_status"] == "unmeasured"
    assert measurement_client.get(f"/api/projects/{project_id}/regions/{region_id}/measurement").json() is None

    payload = {
        "measurement_method": "direct_dimensions",
        "provenance": "user_measured",
        "length_unit": "ft",
        "width": "20",
        "height": "12",
    }
    preview = measurement_client.post(
        f"/api/projects/{project_id}/regions/{region_id}/measurement/preview", json=payload
    )
    assert preview.status_code == 200, preview.text
    assert float(preview.json()["gross_area_m2"]) == pytest.approx(240 * 0.09290304)

    saved = measurement_client.put(
        f"/api/projects/{project_id}/regions/{region_id}/measurement", json=payload
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["measurement_status"] == "confirmed"

    reloaded = measurement_client.get(f"/api/projects/{project_id}/measurements")
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()[0]["input_snapshot"]["width"] == "20"
    assert float(reloaded.json()[0]["gross_area_m2"]) == pytest.approx(240 * 0.09290304)


def test_component_geometry_openings_stale_parent_and_recalculate_once(measurement_client: TestClient) -> None:
    project_id, image_id, wall_id = _setup(measurement_client)
    window = measurement_client.post(f"/api/projects/{project_id}/images/{image_id}/regions", json={"name": "Window", "region_type": "window", "points": [{"x": 10, "y": 10}, {"x": 20, "y": 10}, {"x": 20, "y": 20}, {"x": 10, "y": 20}]}).json()
    door = measurement_client.post(f"/api/projects/{project_id}/images/{image_id}/regions", json={"name": "Door", "region_type": "door", "points": [{"x": 25, "y": 10}, {"x": 35, "y": 10}, {"x": 35, "y": 25}, {"x": 25, "y": 25}]}).json()
    wall_payload = {"measurement_method": "direct_dimensions", "provenance": "user_measured", "length_unit": "ft", "width": "20", "height": "10"}
    assert measurement_client.put(f"/api/projects/{project_id}/regions/{wall_id}/measurement", json=wall_payload).status_code == 200
    opening_payload = lambda width, height: {"measurement_method": "direct_dimensions", "provenance": "user_measured", "length_unit": "ft", "width": str(width), "height": str(height), "parent_region_id": wall_id}
    assert measurement_client.put(f"/api/projects/{project_id}/regions/{window['id']}/measurement", json=opening_payload(4, 5)).status_code == 200
    assert measurement_client.put(f"/api/projects/{project_id}/regions/{door['id']}/measurement", json=opening_payload(3, 7)).status_code == 200
    summary = measurement_client.get(f"/api/projects/{project_id}/component-summary").json()
    assert next(item for item in summary if item["region_id"] == wall_id)["status"] == "stale"
    recalculated = measurement_client.post(f"/api/projects/{project_id}/regions/{wall_id}/measurement/recalculate")
    assert recalculated.status_code == 200
    assert float(recalculated.json()["net_area_m2"]) == pytest.approx(159 * 0.09290304)
    assert measurement_client.put(f"/api/projects/{project_id}/regions/{window['id']}/measurement", json=opening_payload(4, 5)).status_code == 200
    recalculated = measurement_client.post(f"/api/projects/{project_id}/regions/{wall_id}/measurement/recalculate")
    assert float(recalculated.json()["net_area_m2"]) == pytest.approx(159 * 0.09290304)
    invalid = measurement_client.put(f"/api/projects/{project_id}/regions/{window['id']}/measurement", json={**opening_payload(4, 5), "parent_region_id": door["id"]})
    assert invalid.status_code == 422
