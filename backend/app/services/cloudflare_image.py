import io
import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image


class CloudflareImageError(RuntimeError):
    pass


DEFAULT_MODEL = "@cf/black-forest-labs/flux-2-klein-4b"


def _reference_copy(data: bytes, mime_type: str) -> tuple[bytes, str]:
    try:
        with Image.open(io.BytesIO(data)) as source:
            source.load()
            source.thumbnail((511, 511), Image.Resampling.LANCZOS)
            output = io.BytesIO()
            source.convert("RGB").save(output, format="JPEG", quality=90)
            return output.getvalue(), "image/jpeg"
    except (OSError, ValueError) as exc:
        raise CloudflareImageError("Reference image could not be prepared") from exc


def generate_refinement(
    account_id: str | None,
    api_token: str | None,
    model: str,
    original: bytes,
    original_mime: str,
    overlay: bytes,
    overlay_mime: str,
    prompt: str,
    timeout: int = 120,
) -> bytes:
    if not account_id or not api_token:
        raise CloudflareImageError("Cloudflare image generation is not configured. Set CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in .env and restart the backend.")
    original_copy, original_type = _reference_copy(original, original_mime)
    overlay_copy, overlay_type = _reference_copy(overlay, overlay_mime)
    boundary = f"----ExteriorRenovationStudio{uuid.uuid4().hex}"
    parts: list[bytes] = []

    def add_file(name: str, filename: str, content_type: str, content: bytes) -> None:
        parts.extend([
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{filename}\"\r\nContent-Type: {content_type}\r\n\r\n".encode(),
            content,
            b"\r\n",
        ])

    def add_text(name: str, value: str) -> None:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode())

    add_file("input_image_0", "original.jpg", original_type, original_copy)
    add_file("input_image_1", "overlay.jpg", overlay_type, overlay_copy)
    add_text("prompt", prompt)
    parts.append(f"--{boundary}--\r\n".encode())
    request = Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}",
        data=b"".join(parts),
        headers={"Authorization": f"Bearer {api_token}", "Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "")
            response_bytes = response.read()
    except HTTPError as exc:
        raise CloudflareImageError(f"Cloudflare image generation failed with HTTP {exc.code}") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise CloudflareImageError("Cloudflare image generation could not be reached") from exc
    if "image/" in content_type:
        return response_bytes
    try:
        payload = json.loads(response_bytes)
    except (ValueError, TypeError) as exc:
        raise CloudflareImageError("Cloudflare returned an invalid image response") from exc
    result = payload.get("result", payload)
    if isinstance(result, dict):
        for key in ("image", "image_base64", "png_base64"):
            value = result.get(key)
            if isinstance(value, str):
                import base64
                try:
                    return base64.b64decode(value, validate=True)
                except ValueError as exc:
                    raise CloudflareImageError("Cloudflare returned an invalid encoded image") from exc
    raise CloudflareImageError("Cloudflare returned no generated image")
