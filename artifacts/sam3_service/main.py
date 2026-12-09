import base64
import io
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
import torch
import sam3.model.vitdet as vitdet
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError

from sam3.model.sam3_image_processor import Sam3Processor
from sam3.model_builder import build_sam3_image_model


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHECKPOINT_ROOT = Path.home() / ".cache" / "huggingface" / "hub" / "models--facebook--sam3.1" / "snapshots"
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
LOCAL_FRONTEND_ORIGIN = "http://127.0.0.1:5173"

_runtime: dict[str, Any] = {
    "ready": False,
    "model": None,
    "processor": None,
    "checkpoint": None,
    "model_load_seconds": None,
    "model_load_count": 0,
    "inference_count": 0,
    "lock": threading.Lock(),
}


def fp32_addmm_act(activation, linear, mat1):
    """Windows/PyTorch-compatible equivalent of the official fused helper."""
    output = linear(mat1)
    if activation in (torch.nn.functional.relu, torch.nn.ReLU):
        return torch.relu(output)
    if activation in (torch.nn.functional.gelu, torch.nn.GELU):
        return torch.nn.functional.gelu(output)
    raise ValueError(f"Unsupported activation: {activation}")


def find_cached_checkpoint() -> Path:
    configured = os.environ.get("SAM3_CHECKPOINT_PATH")
    if configured:
        candidate = Path(configured)
        if candidate.is_file():
            return candidate
        raise RuntimeError(f"Configured SAM3_CHECKPOINT_PATH does not exist: {candidate}")
    candidates = sorted(DEFAULT_CHECKPOINT_ROOT.glob("*/sam3.1_multiplex.pt"))
    if not candidates:
        raise RuntimeError("Cached SAM 3.1 checkpoint not found; service refuses to download it")
    return candidates[-1]


def load_model() -> None:
    vitdet.addmm_act = fp32_addmm_act
    checkpoint = find_cached_checkpoint()
    started = time.perf_counter()
    model = build_sam3_image_model(
        checkpoint_path=str(checkpoint),
        load_from_HF=False,
        device="cuda",
        compile=False,
    )
    model.float()
    model.eval()
    _runtime.update(
        ready=True,
        model=model,
        processor=Sam3Processor(model, device="cuda"),
        checkpoint=str(checkpoint),
        model_load_seconds=time.perf_counter() - started,
        model_load_count=_runtime["model_load_count"] + 1,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_model()
    yield
    _runtime.update(ready=False, model=None, processor=None)


app = FastAPI(title="Isolated SAM 3.1 Inference Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[LOCAL_FRONTEND_ORIGIN],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


def parse_image(upload: UploadFile, data: bytes) -> Image.Image:
    if upload.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, and WebP images are accepted")
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Image is empty or exceeds the 20 MiB limit")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail="Uploaded bytes are not a valid image") from exc
    if image.width < 1 or image.height < 1 or image.width > 10000 or image.height > 10000:
        raise HTTPException(status_code=400, detail="Image dimensions are outside the supported range")
    return image


def as_mask(value: torch.Tensor, width: int, height: int) -> np.ndarray:
    array = value.detach().float().cpu().numpy()
    while array.ndim > 2:
        array = array[0]
    if array.shape != (height, width):
        mask_image = Image.fromarray((array > 0).astype(np.uint8) * 255)
        mask_image = mask_image.resize((width, height), Image.Resampling.NEAREST)
        array = np.asarray(mask_image) > 0
    return array.astype(bool)


def mask_png(mask: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(mask.astype(np.uint8) * 255, mode="L").save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def output_payload(output: dict[str, Any], image: Image.Image, started: float, operation: str, prompt_value: Any, **extra: Any) -> dict[str, Any]:
    width, height = image.size
    masks = output.get("masks")
    boxes = output.get("boxes")
    scores = output.get("scores")
    count = int(masks.shape[0]) if masks is not None else 0
    result_masks = []
    for index in range(count):
        binary = as_mask(masks[index], width, height)
        item: dict[str, Any] = {
            "png_base64": mask_png(binary),
            "width": width,
            "height": height,
            "pixels": int(binary.sum()),
            "prompt_type": operation,
            "prompt_value": prompt_value,
        }
        if boxes is not None:
            raw_box = [float(x) for x in boxes[index].detach().cpu().flatten()]
            item["bounding_box_xyxy"] = [
                max(0.0, min(float(width), raw_box[0])),
                max(0.0, min(float(height), raw_box[1])),
                max(0.0, min(float(width), raw_box[2])),
                max(0.0, min(float(height), raw_box[3])),
            ]
        if scores is not None:
            item["confidence"] = float(scores[index].detach().cpu().item())
        result_masks.append(item)
    _runtime["inference_count"] += 1
    return {
        "operation": operation,
        "prompt_type": operation,
        "prompt_value": prompt_value,
        "image_dimensions": {"width": width, "height": height},
        "mask_count": count,
        "masks": result_masks,
        "inference_seconds": time.perf_counter() - started,
        **extra,
    }


async def read_upload(upload: UploadFile) -> tuple[Image.Image, bytes]:
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    return parse_image(upload, data), data


@app.get("/health")
def health() -> dict[str, Any]:
    gpu = None
    if torch.cuda.is_available():
        gpu = {
            "name": torch.cuda.get_device_name(0),
            "allocated_mb": round(torch.cuda.memory_allocated() / 2**20, 1),
            "reserved_mb": round(torch.cuda.memory_reserved() / 2**20, 1),
        }
    return {
        "service_status": "ready" if _runtime["ready"] else "starting",
        "ready": bool(_runtime["ready"]),
        "model_version": "sam3.1",
        "device": "cuda" if torch.cuda.is_available() else "unavailable",
        "gpu": gpu,
        "checkpoint_loaded": _runtime["checkpoint"] is not None and _runtime["ready"],
        "model_load_seconds": _runtime["model_load_seconds"],
        "model_load_count": _runtime["model_load_count"],
        "inference_count": _runtime["inference_count"],
    }


@app.post("/segment/text")
async def segment_text(image: UploadFile = File(...), concept: str = Form(...)) -> dict[str, Any]:
    concept = concept.strip()
    if not concept or len(concept) > 200:
        raise HTTPException(status_code=422, detail="concept must be between 1 and 200 characters")
    parsed_image, _ = await read_upload(image)
    started = time.perf_counter()
    try:
        with _runtime["lock"]:
            state = _runtime["processor"].set_image(parsed_image)
            with torch.autocast(device_type="cuda", enabled=False):
                output = _runtime["processor"].set_text_prompt(prompt=concept, state=state)
            torch.cuda.synchronize()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="SAM text inference failed") from exc
    return output_payload(output, parsed_image, started, "text", concept, concept=concept)


@app.post("/segment/box")
async def segment_box(
    image: UploadFile = File(...),
    x1: float = Form(...),
    y1: float = Form(...),
    x2: float = Form(...),
    y2: float = Form(...),
) -> dict[str, Any]:
    parsed_image, _ = await read_upload(image)
    width, height = parsed_image.size
    box = (x1, y1, x2, y2)
    if not all(np.isfinite(value) for value in box) or not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise HTTPException(status_code=422, detail="Box must satisfy 0 <= x1 < x2 <= image width and 0 <= y1 < y2 <= image height")
    normalized = [((x1 + x2) / 2) / width, ((y1 + y2) / 2) / height, (x2 - x1) / width, (y2 - y1) / height]
    started = time.perf_counter()
    try:
        with _runtime["lock"]:
            state = _runtime["processor"].set_image(parsed_image)
            with torch.autocast(device_type="cuda", enabled=False):
                output = _runtime["processor"].add_geometric_prompt(box=normalized, label=True, state=state)
            torch.cuda.synchronize()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="SAM box inference failed") from exc
    return output_payload(output, parsed_image, started, "box", list(box), requested_box_xyxy=list(box))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8001)
