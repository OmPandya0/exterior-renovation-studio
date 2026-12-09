import base64
import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "sam3-test" / "service-tests"
IMAGE = ROOT / "artifacts" / "sam3-test" / "original_house_copy.jpg"
BASE = "http://127.0.0.1:8001"


def multipart(fields, file_field="image", file_path=IMAGE):
    boundary = "----SAM3Test" + uuid.uuid4().hex
    chunks = []
    for key, value in fields.items():
        chunks += [f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(), str(value).encode(), b"\r\n"]
    content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    chunks += [f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode(), f"Content-Type: {content_type}\r\n\r\n".encode(), file_path.read_bytes(), b"\r\n", f"--{boundary}--\r\n".encode()]
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def request(path, method="GET", fields=None, headers=None, file_path=IMAGE):
    body = None
    request_headers = dict(headers or {})
    if fields is not None:
        body, content_type = multipart(fields, file_path=file_path)
        request_headers["Content-Type"] = content_type
    req = urllib.request.Request(BASE + path, data=body, headers=request_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()


def decode_and_validate(response, prefix):
    width = response["image_dimensions"]["width"]
    height = response["image_dimensions"]["height"]
    if [width, height] != list(Image.open(IMAGE).size):
        raise AssertionError("response dimensions differ from source image")
    for index, mask in enumerate(response["masks"]):
        assert mask["width"] == width and mask["height"] == height
        assert mask["prompt_type"] == response["prompt_type"]
        if "bounding_box_xyxy" in mask:
            x1, y1, x2, y2 = mask["bounding_box_xyxy"]
            assert 0 <= x1 <= x2 <= width and 0 <= y1 <= y2 <= height
        data = base64.b64decode(mask["png_base64"])
        path = OUT / f"{prefix}_{index:02d}.png"
        path.write_bytes(data)
        if Image.open(path).size != (width, height):
            raise AssertionError(f"mask dimensions differ for {path.name}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = {"checks": [], "text": [], "box": [], "errors": []}

    status, headers, body = request("/health")
    health = json.loads(body)
    assert status == 200 and health["ready"] and health["device"] == "cuda"
    assert health["service_status"] == "ready" and health["model_version"] == "sam3.1" and health["checkpoint_loaded"] is True and health["model_load_count"] == 1
    assert "checkpoint" not in health
    results["health"] = health

    status, headers, _ = request("/health", "OPTIONS", headers={"Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST"})
    assert status == 200 and headers.get("access-control-allow-origin") == "http://127.0.0.1:5173"
    results["checks"].append("CORS preflight allowed only local Vite origin")
    status, headers, _ = request("/health", "OPTIONS", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"})
    assert status == 400 and "access-control-allow-origin" not in {key.lower(): value for key, value in headers.items()}
    results["checks"].append("CORS rejected localhost origin")

    for concept in ["building exterior", "house window", "house balcony"]:
        started = time.perf_counter()
        status, _, body = request("/segment/text", "POST", {"concept": concept})
        assert status == 200
        response = json.loads(body)
        decode_and_validate(response, f"text_{concept.replace(' ', '_')}")
        results["text"].append({"concept": concept, "status": status, "mask_count": response["mask_count"], "inference_seconds": response["inference_seconds"], "client_seconds": time.perf_counter() - started})

    status, _, body = request("/segment/text", "POST", {"concept": "roof"})
    assert status == 200
    no_result = json.loads(body)
    assert no_result["mask_count"] == 0 and no_result["masks"] == [] and no_result["prompt_type"] == "text"
    results["text"].append({"concept": "roof", "status": status, "mask_count": 0, "inference_seconds": no_result["inference_seconds"]})
    results["checks"].append("no-result text prompt returned a valid empty response")

    for name, box in {"roof": (250, 80, 490, 195), "window": (395, 112, 466, 210), "pillar": (470, 95, 535, 505)}.items():
        status, _, body = request("/segment/box", "POST", {"x1": box[0], "y1": box[1], "x2": box[2], "y2": box[3]})
        assert status == 200
        response = json.loads(body)
        decode_and_validate(response, f"box_{name}")
        results["box"].append({"name": name, "box": box, "status": status, "mask_count": response["mask_count"], "inference_seconds": response["inference_seconds"]})

    # Repeated request must use the same loaded model; load time remains fixed.
    before = json.loads(request("/health")[2])
    status, _, _ = request("/segment/text", "POST", {"concept": "building exterior"})
    after = json.loads(request("/health")[2])
    assert status == 200 and after["inference_count"] == before["inference_count"] + 1 and after["model_load_seconds"] == before["model_load_seconds"] and after["model_load_count"] == 1
    results["checks"].append("repeated request reused one loaded model")

    status, _, _ = request("/segment/text", "POST", {"concept": "   "})
    assert status == 422
    status, _, _ = request("/segment/box", "POST", {"x1": 400, "y1": 200, "x2": 20, "y2": 10})
    assert status == 422
    malformed = OUT / "malformed.jpg"
    malformed.write_bytes(b"not-an-image")
    status, _, _ = request("/segment/text", "POST", {"concept": "window"}, file_path=malformed)
    assert status == 400
    results["checks"].append("blank concept and invalid box rejected with HTTP 422; malformed image rejected with HTTP 400")

    results["status"] = "passed"
    (OUT / "service_test_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
