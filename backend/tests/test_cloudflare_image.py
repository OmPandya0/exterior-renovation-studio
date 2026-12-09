import io
from types import SimpleNamespace

import pytest
from PIL import Image

from app.services import cloudflare_image
from app.services.cloudflare_image import CloudflareImageError, generate_refinement


def image_bytes() -> bytes:
    output = io.BytesIO()
    Image.new("RGB", (700, 400), "white").save(output, format="PNG")
    return output.getvalue()


def test_cloudflare_requires_credentials_without_network() -> None:
    with pytest.raises(CloudflareImageError, match="not configured"):
        generate_refinement(None, None, cloudflare_image.DEFAULT_MODEL, image_bytes(), "image/png", image_bytes(), "image/png", "test")


def test_cloudflare_sends_two_resized_multipart_images(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    class FakeResponse:
        headers = {"Content-Type": "image/png"}
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def read(self): return b"generated-image"

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(cloudflare_image, "urlopen", fake_urlopen)
    result = generate_refinement("account", "token", cloudflare_image.DEFAULT_MODEL, image_bytes(), "image/png", image_bytes(), "image/png", "renovate")
    body = captured["request"].data
    assert result == b"generated-image"
    assert b'name="input_image_0"' in body
    assert b'name="input_image_1"' in body
    assert b'name="prompt"' in body
    assert b"renovate" in body
    assert captured["request"].headers["Authorization"] == "Bearer token"
    assert b"700" not in body
