import json
import mimetypes
import os
import urllib.error
import urllib.request
import uuid
from typing import Any


SAM_SERVICE_URL = os.getenv("SAM_SERVICE_URL", "http://127.0.0.1:8001").rstrip("/")
SAM_HEALTH_TIMEOUT = 3
SAM_INFERENCE_TIMEOUT = 180


class SamServiceError(Exception):
    def __init__(self, message: str, status_code: int | None = None, timeout: bool = False) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.timeout = timeout


def _json_request(path: str, method: str = "GET", body: bytes | None = None, content_type: str | None = None, timeout: int = SAM_HEALTH_TIMEOUT) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(f"{SAM_SERVICE_URL}{path}", data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            detail = {"detail": "SAM service request failed"}
        raise SamServiceError(str(detail.get("detail", "SAM service request failed")), exc.code) from exc
    except TimeoutError as exc:
        raise SamServiceError("SAM service timed out", timeout=True) from exc
    except urllib.error.URLError as exc:
        raise SamServiceError("SAM service is unavailable") from exc


def health() -> dict[str, Any]:
    return _json_request("/health")


def _multipart(image_bytes: bytes, filename: str, mime_type: str, fields: dict[str, Any]) -> tuple[bytes, str]:
    boundary = f"----ExteriorRenovationStudio{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.extend([f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(), str(value).encode(), b"\r\n"])
    safe_name = filename.replace('"', "_")
    chunks.extend([f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="image"; filename="{safe_name}"\r\n'.encode(), f"Content-Type: {mime_type or mimetypes.guess_type(filename)[0] or 'application/octet-stream'}\r\n\r\n".encode(), image_bytes, b"\r\n", f"--{boundary}--\r\n".encode()])
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def segment_text(image_bytes: bytes, filename: str, mime_type: str, concept: str) -> dict[str, Any]:
    body, content_type = _multipart(image_bytes, filename, mime_type, {"concept": concept})
    return _json_request("/segment/text", "POST", body, content_type, SAM_INFERENCE_TIMEOUT)


def segment_box(image_bytes: bytes, filename: str, mime_type: str, box: tuple[float, float, float, float]) -> dict[str, Any]:
    body, content_type = _multipart(image_bytes, filename, mime_type, dict(zip(("x1", "y1", "x2", "y2"), box)))
    return _json_request("/segment/box", "POST", body, content_type, SAM_INFERENCE_TIMEOUT)
