from pathlib import Path

import cv2
import numpy as np

from app.services.image_storage import ImageValidationError


class MaskStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def relative_path(self, project_id: str, image_asset_id: str, region_id: str) -> str:
        return f"data/projects/{project_id}/masks/{image_asset_id}/{region_id}.png"

    def path_for(self, project_id: str, image_asset_id: str, region_id: str) -> Path:
        candidate = (self.root / project_id / "masks" / image_asset_id / f"{region_id}.png").resolve()
        if not candidate.is_relative_to(self.root):
            raise ImageValidationError("Unsafe mask path")
        return candidate

    def write(self, project_id: str, image_asset_id: str, region_id: str, points: list[dict[str, float]], width: int, height: int) -> Path:
        path = self.path_for(project_id, image_asset_id, region_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        mask = np.zeros((height, width), dtype=np.uint8)
        vertices = np.array([[round(point["x"]), round(point["y"])] for point in points], dtype=np.int32)
        cv2.fillPoly(mask, [vertices], 255)
        if not cv2.imwrite(str(path), mask):
            raise OSError("Unable to write region mask")
        return path

    def write_binary(self, project_id: str, image_asset_id: str, region_id: str, mask: np.ndarray, width: int, height: int) -> Path:
        if mask.shape != (height, width) or mask.dtype != np.uint8 or not set(np.unique(mask)).issubset({0, 255}):
            raise ImageValidationError("Mask must be a binary array matching the source image dimensions")
        path = self.path_for(project_id, image_asset_id, region_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not cv2.imwrite(str(path), mask):
            raise OSError("Unable to write region mask")
        return path

    def delete(self, project_id: str, image_asset_id: str, region_id: str) -> None:
        path = self.path_for(project_id, image_asset_id, region_id)
        if path.exists():
            path.unlink()

