from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, UnidentifiedImageError

MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_IMAGE_DIMENSION = 10_000
MAX_IMAGE_PIXELS = 40_000_000
ALLOWED_FORMATS = {
    ".jpg": ("JPEG", "image/jpeg", ".jpg"),
    ".jpeg": ("JPEG", "image/jpeg", ".jpg"),
    ".png": ("PNG", "image/png", ".png"),
    ".webp": ("WEBP", "image/webp", ".webp"),
}


class ImageValidationError(ValueError):
    """Raised when uploaded bytes do not satisfy image policy."""


@dataclass(frozen=True)
class ValidatedImage:
    data: bytes
    original_filename: str
    mime_type: str
    extension: str
    width: int
    height: int


class ImageStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def validate(self, filename: str | None, content_type: str | None, data: bytes) -> ValidatedImage:
        safe_name = Path(filename or "").name
        extension = Path(safe_name).suffix.lower()
        if not safe_name or extension not in ALLOWED_FORMATS:
            raise ImageValidationError("Only JPEG, PNG, and WebP images are supported")
        if not data:
            raise ImageValidationError("The uploaded image is empty")
        if len(data) > MAX_IMAGE_BYTES:
            raise ImageValidationError("Image files must be 15 MB or smaller")
        expected_format, expected_mime, safe_extension = ALLOWED_FORMATS[extension]
        if content_type != expected_mime:
            raise ImageValidationError(f"MIME type must be {expected_mime} for this file extension")
        try:
            with Image.open(BytesIO(data)) as image:
                image.verify()
            with Image.open(BytesIO(data)) as image:
                width, height = image.size
                actual_format = image.format
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise ImageValidationError("The uploaded file is not a valid image") from exc
        if actual_format != expected_format:
            raise ImageValidationError("The file extension, MIME type, and image format do not match")
        if width < 1 or height < 1 or width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
            raise ImageValidationError("Image dimensions exceed the allowed limit")
        if width * height > MAX_IMAGE_PIXELS:
            raise ImageValidationError("Image pixel count exceeds the allowed limit")
        return ValidatedImage(data, safe_name, expected_mime, safe_extension, width, height)

    def write(self, project_id: str, image: ValidatedImage) -> tuple[str, str]:
        stored_filename = f"{uuid4()}{image.extension}"
        relative_path = Path("data") / "projects" / project_id / "original" / stored_filename
        target = self._resolve_relative(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as output:
            output.write(image.data)
        return stored_filename, relative_path.as_posix()

    def resolve_asset(self, relative_path: str) -> Path:
        return self._resolve_relative(Path(relative_path))

    def delete_asset(self, relative_path: str) -> None:
        path = self.resolve_asset(relative_path)
        if path.exists():
            path.unlink()

    def _resolve_relative(self, relative_path: Path) -> Path:
        parts = relative_path.parts
        if len(parts) < 3 or parts[0] != "data" or parts[1] != "projects":
            raise ImageValidationError("Unsafe storage path")
        candidate = self.root.joinpath(*parts[2:]).resolve()
        if not candidate.is_relative_to(self.root):
            raise ImageValidationError("Unsafe storage path")
        return candidate

