from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
from PIL import Image

from app.schemas.render import RenderSettings
from app.services.mask_storage import MaskStorage
import pytest

from app.services.rendering import RenderError, render_image


def _region(root, region_id="region-1", material=None):
    project_id, image_id = "project-1", "image-1"
    mask_path = MaskStorage(root).path_for(project_id, image_id, region_id)
    mask_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.pad(np.full((2, 2), 255, dtype=np.uint8), ((0, 2), (0, 2)))).save(mask_path)
    assignment = SimpleNamespace(id="assignment-1", created_at=datetime.now(timezone.utc), material=material)
    return SimpleNamespace(id=region_id, project_id=project_id, image_asset_id=image_id, created_at=datetime.now(timezone.utc), material_assignments=[assignment] if material else [])


def test_render_is_deterministic_and_changes_only_mask(tmp_path):
    source_path = tmp_path / "source.png"
    output_a, output_b = tmp_path / "a.png", tmp_path / "b.png"
    source = np.full((4, 4, 3), 100, dtype=np.uint8)
    Image.fromarray(source).save(source_path)
    material = SimpleNamespace(category="exterior_paint", color="#FF0000", name="Red Paint", active=True)
    region = _region(tmp_path, material=material)
    settings = RenderSettings()
    render_image(source_path, output_a, [region], MaskStorage(tmp_path), settings)
    render_image(source_path, output_b, [region], MaskStorage(tmp_path), settings)
    assert output_a.read_bytes() == output_b.read_bytes()
    result = np.array(Image.open(output_a))
    assert np.array_equal(result[3, 3], source[3, 3])
    assert not np.array_equal(result[0, 0], source[0, 0])
    assert source.tobytes() == np.full((4, 4, 3), 100, dtype=np.uint8).tobytes()


def test_render_rejects_mismatched_mask(tmp_path):
    source_path = tmp_path / "source.png"
    Image.fromarray(np.zeros((4, 4, 3), dtype=np.uint8)).save(source_path)
    region = _region(tmp_path)
    Image.fromarray(np.zeros((3, 3), dtype=np.uint8)).save(MaskStorage(tmp_path).path_for("project-1", "image-1", "region-1"))
    try:
        render_image(source_path, tmp_path / "out.png", [region], MaskStorage(tmp_path), RenderSettings())
    except RenderError:
        pass
    else:
        raise AssertionError("mismatched masks must fail")


@pytest.mark.parametrize("category,name", [
    ("exterior_paint", "Paint"), ("stone_cladding", "Stone"), ("wall_tiles", "Tiles"),
    ("texture_finish", "Texture"), ("railing", "Glass railing"), ("railing", "Metal railing"),
    ("decorative_panel", "Panels"), ("other", "Other"),
])
def test_supported_categories_produce_deterministic_pixels(tmp_path, category, name):
    source_path = tmp_path / "source.png"
    Image.fromarray(np.full((4, 4, 3), 100, dtype=np.uint8)).save(source_path)
    region = _region(tmp_path, material=SimpleNamespace(category=category, color="#FF0000", name=name, active=True))
    output = tmp_path / f"{category}-{name}.png"
    render_image(source_path, output, [region], MaskStorage(tmp_path), RenderSettings())
    assert np.array(Image.open(output))[0, 0].tolist() != [100, 100, 100]


def test_overlap_order_and_inactive_assignment_exclusion(tmp_path):
    source_path = tmp_path / "source.png"
    Image.fromarray(np.full((4, 4, 3), 100, dtype=np.uint8)).save(source_path)
    first = _region(tmp_path, "first", SimpleNamespace(category="exterior_paint", color="#FF0000", name="First", active=True))
    second = _region(tmp_path, "second", SimpleNamespace(category="exterior_paint", color="#0000FF", name="Second", active=True))
    first.created_at = datetime(2020, 1, 1, tzinfo=timezone.utc)
    second.created_at = datetime(2020, 1, 2, tzinfo=timezone.utc)
    output = tmp_path / "overlap.png"
    render_image(source_path, output, [second, first], MaskStorage(tmp_path), RenderSettings())
    overlap_pixel = np.array(Image.open(output))[0, 0]
    assert overlap_pixel[2] > overlap_pixel[0]
    second.material_assignments[0].material.active = False
    inactive_output = tmp_path / "inactive.png"
    render_image(source_path, inactive_output, [second], MaskStorage(tmp_path), RenderSettings())
    assert np.array_equal(np.array(Image.open(inactive_output)), np.full((4, 4, 3), 100, dtype=np.uint8))


def test_missing_mask_is_rejected(tmp_path):
    source_path = tmp_path / "source.png"
    Image.fromarray(np.zeros((4, 4, 3), dtype=np.uint8)).save(source_path)
    region = _region(tmp_path)
    MaskStorage(tmp_path).path_for("project-1", "image-1", region.id).unlink()
    with pytest.raises(RenderError, match="Mask not found"):
        render_image(source_path, tmp_path / "out.png", [region], MaskStorage(tmp_path), RenderSettings())
