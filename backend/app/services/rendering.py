from pathlib import Path

import numpy as np
from PIL import Image

from app.models.building_region import BuildingRegion
from app.models.material import Material
from app.schemas.render import RenderSettings
from app.services.mask_storage import MaskStorage


class RenderError(ValueError):
    pass


def _color(value: str | None, fallback: tuple[int, int, int]) -> np.ndarray:
    try:
        text = (value or "").lstrip("#")
        if len(text) == 6:
            return np.array([int(text[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)
    except ValueError:
        pass
    return np.array(fallback, dtype=np.float32)


def _texture(material: Material, height: int, width: int, settings: RenderSettings) -> np.ndarray:
    category = material.category
    render_type = getattr(material, "render_type", None) or {"exterior_paint": "paint", "stone_cladding": "stone", "wall_tiles": "tiles", "texture_finish": "texture", "decorative_panel": "panel", "other": "generic"}.get(category, "metal" if "metal" in material.name.lower() else "generic")
    fallback = (115, 190, 215) if render_type == "glass" else (190, 190, 190)
    base = _color(material.color, fallback)
    yy, xx = np.indices((height, width))
    scale = settings.texture_scale
    if render_type == "tiles":
        tile = max(12, int(64 * scale))
        grout = min(settings.grout_line_width, tile // 2)
        edge = ((xx % tile) < grout) | ((yy % tile) < grout)
        out = np.broadcast_to(base, (height, width, 3)).copy()
        out[edge] = np.array([55, 55, 55], dtype=np.float32)
        return out
    if render_type == "stone":
        block_w, block_h = max(12, int(48 * scale)), max(10, int(30 * scale))
        row = yy // block_h
        offset = (row % 2) * (block_w // 2)
        block = ((xx + offset) // block_w + row) % 4
        variation = block * 0.06
        return np.clip(base[None, None, :] * (1 - variation[..., None]), 0, 255)
    if render_type == "texture":
        noise = (np.sin(xx * 0.17 * scale) + np.cos(yy * 0.13 * scale)) * 0.5
        return np.clip(base[None, None, :] * (1 + noise[..., None] * settings.texture_intensity), 0, 255)
    if render_type == "panel":
        stripe = ((xx // max(4, int(18 * scale))) % 2 == 0)
        return np.where(stripe[..., None], base[None, None, :], np.clip(base[None, None, :] * 0.72, 0, 255))
    if render_type == "glass":
        sheen = 0.92 + np.sin((xx + yy) * 0.025 * scale) * 0.08
        return np.clip(base[None, None, :] * sheen[..., None], 0, 255)
    if render_type == "metal":
        metal = (np.sin(xx * 0.08 * scale) * 0.12 + 0.9)
        return np.clip(base[None, None, :] * metal[..., None], 0, 255)
    return np.broadcast_to(base, (height, width, 3)).copy()


def render_image(source_path: Path, output_path: Path, regions: list[BuildingRegion], mask_storage: MaskStorage, settings: RenderSettings) -> None:
    with Image.open(source_path) as source_image:
        source = np.array(source_image.convert("RGB"), dtype=np.float32)
    height, width = source.shape[:2]
    result = source.copy()
    ordered_regions = sorted(regions, key=lambda region: (region.created_at, region.id))
    for region in ordered_regions:
        mask_path = mask_storage.path_for(region.project_id, region.image_asset_id, region.id)
        if not mask_path.is_file():
            raise RenderError(f"Mask not found for region {region.id}")
        with Image.open(mask_path) as mask_image:
            mask = np.array(mask_image.convert("L"))
        if mask.shape != (height, width):
            raise RenderError(f"Mask dimensions do not match image for region {region.id}")
        assignments = sorted((item for item in region.material_assignments if item.material and item.material.active), key=lambda item: (item.created_at, item.id))
        for assignment in assignments:
            material = assignment.material
            texture = _texture(material, height, width, settings)
            opacity = settings.overlay_opacity
            if getattr(material, "render_type", None) == "glass":
                opacity *= 1 - settings.glass_transparency
            alpha = (mask.astype(np.float32) / 255.0 * opacity)[..., None]
            result = result * (1 - alpha) + texture * alpha
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(result, 0, 255).astype(np.uint8), "RGB").save(output_path, format="PNG")
