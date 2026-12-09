from collections.abc import Iterator
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import images as image_routes
from app.api.routes import projects as project_routes
from app.db.session import Database, sqlite_url
from app.main import create_app
from app.services.image_storage import ImageStorage, MAX_IMAGE_BYTES


@pytest.fixture()
def image_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    database = Database(sqlite_url(tmp_path / "images-test.db"))
    test_storage = ImageStorage(tmp_path / "projects")
    monkeypatch.setattr(image_routes, "storage", test_storage)
    monkeypatch.setattr(project_routes, "storage", test_storage)
    with TestClient(create_app(database)) as client:
        yield client


def image_bytes(format_name: str = "JPEG", size: tuple[int, int] = (40, 30)) -> bytes:
    output = BytesIO()
    image = Image.new("RGB", size, color=(80, 130, 115))
    image.save(output, format=format_name)
    return output.getvalue()


def create_project(client: TestClient, name: str = "Image Test Project") -> str:
    response = client.post("/api/projects", json={"name": name})
    assert response.status_code == 201
    return response.json()["id"]


def upload(client: TestClient, project_id: str, filename: str, data: bytes, mime: str, form: dict[str, str] | None = None):
    return client.post(
        f"/api/projects/{project_id}/images",
        files={"image": (filename, data, mime)},
        data=form,
    )


def test_valid_jpeg_upload(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    response = upload(image_client, project_id, "front.jpg", image_bytes(), "image/jpeg")
    assert response.status_code == 201
    assert response.json()["mime_type"] == "image/jpeg"


def test_custom_name_and_rename(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    response = upload(image_client, project_id, "front.jpg", image_bytes(), "image/jpeg", {"display_name": "Front of House"})
    assert response.status_code == 201
    image = response.json()
    assert image["display_name"] == "Front of House"

    renamed = image_client.patch(
        f"/api/projects/{project_id}/images/{image['id']}",
        data={"display_name": "Main Front"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["display_name"] == "Main Front"


def test_project_rejects_sixth_image(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    for index in range(5):
        response = upload(image_client, project_id, f"photo-{index}.jpg", image_bytes(), "image/jpeg")
        assert response.status_code == 201
    response = upload(image_client, project_id, "photo-5.jpg", image_bytes(), "image/jpeg")
    assert response.status_code == 409


def test_valid_png_upload(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    response = upload(image_client, project_id, "front.png", image_bytes("PNG"), "image/png")
    assert response.status_code == 201
    assert response.json()["width"] == 40


def test_valid_webp_upload(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    response = upload(image_client, project_id, "front.webp", image_bytes("WEBP"), "image/webp")
    assert response.status_code == 201
    assert response.json()["mime_type"] == "image/webp"


def test_invalid_extension(image_client: TestClient) -> None:
    response = upload(image_client, create_project(image_client), "front.gif", image_bytes(), "image/jpeg")
    assert response.status_code == 400


def test_incorrect_mime_type(image_client: TestClient) -> None:
    response = upload(image_client, create_project(image_client), "front.jpg", image_bytes(), "image/png")
    assert response.status_code == 400


def test_corrupted_image(image_client: TestClient) -> None:
    response = upload(image_client, create_project(image_client), "front.jpg", b"not an image", "image/jpeg")
    assert response.status_code == 400


def test_empty_file(image_client: TestClient) -> None:
    response = upload(image_client, create_project(image_client), "front.jpg", b"", "image/jpeg")
    assert response.status_code == 400


def test_file_exceeding_maximum_size(image_client: TestClient) -> None:
    response = upload(
        image_client,
        create_project(image_client),
        "front.jpg",
        b"0" * (MAX_IMAGE_BYTES + 1),
        "image/jpeg",
    )
    assert response.status_code == 400


def test_excessive_image_dimensions(image_client: TestClient) -> None:
    response = upload(
        image_client,
        create_project(image_client),
        "wide.jpg",
        image_bytes(size=(10_001, 1)),
        "image/jpeg",
    )
    assert response.status_code == 400


def test_excessive_pixel_count(image_client: TestClient) -> None:
    response = upload(
        image_client,
        create_project(image_client),
        "large-pixel-count.jpg",
        image_bytes(size=(7_000, 6_000)),
        "image/jpeg",
    )
    assert response.status_code == 400


def test_upload_to_nonexistent_project(image_client: TestClient) -> None:
    response = upload(image_client, "00000000-0000-0000-0000-000000000000", "x.jpg", image_bytes(), "image/jpeg")
    assert response.status_code == 404


def test_listing_retrieval_and_original_bytes(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    original = image_bytes()
    uploaded = upload(image_client, project_id, "front.jpg", original, "image/jpeg").json()
    listing = image_client.get(f"/api/projects/{project_id}/images")
    retrieved = image_client.get(f"/api/projects/{project_id}/images/{uploaded['id']}/file")
    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert retrieved.status_code == 200
    assert retrieved.content == original


def test_delete_image(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    uploaded = upload(image_client, project_id, "front.jpg", image_bytes(), "image/jpeg").json()
    response = image_client.delete(f"/api/projects/{project_id}/images/{uploaded['id']}")
    assert response.status_code == 204
    assert image_client.get(f"/api/projects/{project_id}/images").json() == []
    assert image_client.get(f"/api/projects/{project_id}/images/{uploaded['id']}/file").status_code == 404


def test_wrong_project_cannot_access_image(image_client: TestClient) -> None:
    first = create_project(image_client, "First")
    second = create_project(image_client, "Second")
    uploaded = upload(image_client, first, "front.jpg", image_bytes(), "image/jpeg").json()
    assert image_client.get(f"/api/projects/{second}/images/{uploaded['id']}/file").status_code == 404
    assert image_client.delete(f"/api/projects/{second}/images/{uploaded['id']}").status_code == 404


def test_duplicate_original_filenames_are_safe(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    first = upload(image_client, project_id, "same.jpg", image_bytes(), "image/jpeg").json()
    second = upload(image_client, project_id, "same.jpg", image_bytes(), "image/jpeg").json()
    assert first["original_filename"] == second["original_filename"] == "same.jpg"
    assert first["stored_filename"] != second["stored_filename"]


def test_multiple_images_in_one_project(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    upload(image_client, project_id, "one.jpg", image_bytes(), "image/jpeg")
    upload(image_client, project_id, "two.png", image_bytes("PNG"), "image/png")
    assert len(image_client.get(f"/api/projects/{project_id}/images").json()) == 2


def test_storage_path_traversal_is_rejected(image_client: TestClient) -> None:
    project_id = create_project(image_client)
    response = upload(image_client, project_id, "..\\..\\outside.jpg", image_bytes(), "image/jpeg")
    assert response.status_code == 201
    storage_path = response.json()["storage_path"]
    assert storage_path.startswith("data/projects/")
    assert ".." not in Path(storage_path).parts


def test_project_delete_cleans_image_records_and_files(image_client: TestClient, tmp_path: Path) -> None:
    project_id = create_project(image_client)
    uploaded = upload(image_client, project_id, "front.jpg", image_bytes(), "image/jpeg").json()
    storage_path = tmp_path / "projects" / project_id / "original" / uploaded["stored_filename"]
    assert storage_path.exists()
    assert image_client.delete(f"/api/projects/{project_id}").status_code == 204
    assert not storage_path.exists()
    assert image_client.get(f"/api/projects/{project_id}/images").status_code == 404

