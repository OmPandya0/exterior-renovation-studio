import math
import base64
from pathlib import Path
import cv2
import numpy as np
from decimal import Decimal, InvalidOperation
from typing import Any

FT_TO_M = Decimal("0.3048")
IN_TO_M = Decimal("0.0254")
CM_TO_M = Decimal("0.01")
MM_TO_M = Decimal("0.001")
SQ_FT_TO_SQ_M = Decimal("0.09290304")
MAX_VALUE = Decimal("1000000")

LENGTH_UNITS = {"ft": FT_TO_M, "in": IN_TO_M, "cm": CM_TO_M, "mm": MM_TO_M, "m": Decimal("1")}
AREA_UNITS = {"sq_ft": SQ_FT_TO_SQ_M, "sq_m": Decimal("1"), "sq_cm": Decimal("0.0001"), "sq_mm": Decimal("0.000001")}


def decimal(value: Any, field: str) -> Decimal:
    if value is None or value == "":
        raise ValueError(f"{field} is required")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field} must be a valid number") from exc
    if not result.is_finite() or result < 0 or result > MAX_VALUE:
        raise ValueError(f"{field} must be finite, non-negative and no greater than {MAX_VALUE}")
    return result


def length_m(value: Any, unit: str, field: str) -> Decimal:
    if unit not in LENGTH_UNITS:
        raise ValueError(f"Unsupported length unit: {unit}")
    result = decimal(value, field) * LENGTH_UNITS[unit]
    if result <= 0:
        raise ValueError(f"{field} must be greater than zero")
    return result


def pixel_distance(endpoint_a: dict[str, Any], endpoint_b: dict[str, Any], width: int, height: int) -> Decimal:
    coordinates = (endpoint_a.get("x"), endpoint_a.get("y"), endpoint_b.get("x"), endpoint_b.get("y"))
    if any(not isinstance(value, (int, float)) or not math.isfinite(float(value)) for value in coordinates):
        raise ValueError("Reference endpoints must contain finite coordinates")
    for x, y in ((float(endpoint_a["x"]), float(endpoint_a["y"])), (float(endpoint_b["x"]), float(endpoint_b["y"]))):
        if x < 0 or y < 0 or x > width or y > height:
            raise ValueError("Reference endpoints must be within the original image")
    distance = math.hypot(float(endpoint_b["x"]) - float(endpoint_a["x"]), float(endpoint_b["y"]) - float(endpoint_a["y"]))
    if not math.isfinite(distance) or distance <= 0:
        raise ValueError("Reference endpoints must not be identical")
    return Decimal(str(distance))


def reference_scale(endpoint_a: dict[str, Any], endpoint_b: dict[str, Any], actual_distance: Any, unit: str, width: int, height: int) -> dict[str, Decimal]:
    pixels = pixel_distance(endpoint_a, endpoint_b, width, height)
    actual_m = length_m(actual_distance, unit, "actual_distance")
    scale_m_per_px = actual_m / pixels
    return {"reference_pixel_distance": pixels, "actual_distance_m": actual_m, "scale_m_per_px": scale_m_per_px, "scale_ft_per_px": scale_m_per_px / FT_TO_M}


def target_length(endpoint_a: dict[str, Any], endpoint_b: dict[str, Any], scale_m_per_px: Any, width: int, height: int) -> dict[str, Decimal]:
    pixels = pixel_distance(endpoint_a, endpoint_b, width, height)
    length = pixels * Decimal(str(scale_m_per_px))
    return {"target_pixel_distance": pixels, "target_length_m": length, "target_length_ft": length / FT_TO_M}


def validate_planar_corners(corners: list[dict[str, Any]], width: int, height: int) -> list[tuple[float, float]]:
    if len(corners) != 4:
        raise ValueError("Provide exactly four corners in top-left, top-right, bottom-right, bottom-left order")
    points: list[tuple[float, float]] = []
    for corner in corners:
        x, y = corner.get("x"), corner.get("y")
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or not math.isfinite(float(x)) or not math.isfinite(float(y)):
            raise ValueError("All calibration corners must contain finite coordinates")
        if x < 0 or y < 0 or x > width or y > height:
            raise ValueError("Calibration corners must be inside the original image")
        points.append((float(x), float(y)))
    if len(set(points)) != 4:
        raise ValueError("Calibration corners must be unique")
    crosses = []
    for index in range(4):
        ax, ay = points[index]
        bx, by = points[(index + 1) % 4]
        cx, cy = points[(index + 2) % 4]
        crosses.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    if any(abs(value) <= 1e-9 for value in crosses) or not (all(value > 0 for value in crosses) or all(value < 0 for value in crosses)):
        raise ValueError("Calibration corners must form a convex, non-collinear quadrilateral in perimeter order")
    return points


def planar_calibration(corners: list[dict[str, Any]], actual_width: Any, width_unit: str, actual_height: Any, height_unit: str, image_width: int, image_height: int) -> dict[str, Any]:
    points = validate_planar_corners(corners, image_width, image_height)
    width_m = length_m(actual_width, width_unit, "actual_width")
    height_m = length_m(actual_height, height_unit, "actual_height")
    destination = np.array([[0.0, 0.0], [float(width_m), 0.0], [float(width_m), float(height_m)], [0.0, float(height_m)]], dtype=np.float32)
    source = np.array(points, dtype=np.float32)
    matrix = cv2.getPerspectiveTransform(source, destination)
    if matrix.shape != (3, 3) or not np.isfinite(matrix).all() or abs(float(np.linalg.det(matrix))) <= 1e-12:
        raise ValueError("The calibration quadrilateral produces an invalid homography")
    return {"corners": points, "actual_width_m": width_m, "actual_height_m": height_m, "plane_area_m2": width_m * height_m, "homography": matrix.astype(np.float64).tolist()}


def transform_planar_polygon(points: list[dict[str, Any]], homography: list[list[float]], width_m: Decimal, height_m: Decimal) -> tuple[list[tuple[Decimal, Decimal]], Decimal]:
    if len(points) < 3:
        raise ValueError("Associated region must have at least three vertices")
    source = np.array([[float(point["x"]), float(point["y"])] for point in points], dtype=np.float64).reshape(-1, 1, 2)
    transformed = cv2.perspectiveTransform(source, np.array(homography, dtype=np.float64)).reshape(-1, 2)
    tolerance = max(Decimal("0.01"), max(width_m, height_m) * Decimal("0.01"))
    result: list[tuple[Decimal, Decimal]] = []
    for x, y in transformed:
        if not math.isfinite(float(x)) or not math.isfinite(float(y)):
            raise ValueError("The homography produced a non-finite polygon vertex")
        dx, dy = Decimal(str(float(x))), Decimal(str(float(y)))
        if dx < -tolerance or dy < -tolerance or dx > width_m + tolerance or dy > height_m + tolerance:
            raise ValueError("Associated region lies outside the calibrated plane")
        result.append((dx, dy))
    area = abs(sum(result[index][0] * result[(index + 1) % len(result)][1] - result[index][1] * result[(index + 1) % len(result)][0] for index in range(len(result))) / Decimal("2"))
    if area <= 0:
        raise ValueError("Associated region has zero physical area")
    return result, area


def rectified_preview_base64(image_path: Path, homography: list[list[float]], width_m: Decimal, height_m: Decimal) -> str:
    data = np.fromfile(str(image_path), dtype=np.uint8)
    source = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if source is None:
        raise ValueError("Original image could not be decoded for rectification")
    output_width = 800
    output_height = max(1, round(output_width * float(height_m / width_m)))
    scale = np.array([[output_width / float(width_m), 0, 0], [0, output_height / float(height_m), 0], [0, 0, 1]], dtype=np.float64)
    warped = cv2.warpPerspective(source, scale @ np.array(homography, dtype=np.float64), (output_width, output_height))
    encoded, buffer = cv2.imencode(".png", warped)
    if not encoded:
        raise ValueError("Rectified preview could not be encoded")
    return base64.b64encode(buffer.tobytes()).decode("ascii")


def area_m2(value: Any, unit: str, field: str = "area") -> Decimal:
    if unit not in AREA_UNITS:
        raise ValueError(f"Unsupported area unit: {unit}")
    result = decimal(value, field) * AREA_UNITS[unit]
    if result <= 0:
        raise ValueError(f"{field} must be greater than zero")
    return result


def calculate(region_type: str, method: str, values: dict[str, Any], opening_deduction: Decimal = Decimal("0")) -> dict[str, Decimal | None | list[str]]:
    if method == "manual_area":
        area = area_m2(values.get("area"), values.get("area_unit", "sq_ft"))
        return {"area_m2": area, "gross_area_m2": area, "net_area_m2": area, "opening_deduction_m2": Decimal("0"), "surface_area_m2": area, "linear_length_m": None}
    if method == "direct_length":
        length = length_m(values.get("length"), values.get("length_unit", "ft"), "length")
        return {"area_m2": None, "gross_area_m2": None, "net_area_m2": None, "opening_deduction_m2": Decimal("0"), "surface_area_m2": None, "linear_length_m": length}
    if method != "direct_dimensions":
        raise ValueError("Unsupported measurement method")
    width = length_m(values.get("width"), values.get("length_unit", "ft"), "width")
    height = length_m(values.get("height"), values.get("length_unit", "ft"), "height")
    if region_type == "pillar":
        depth = length_m(values.get("depth"), values.get("length_unit", "ft"), "depth")
        faces = values.get("exposed_faces") or ["front", "back", "left", "right"]
        valid = {"front": width, "back": width, "left": depth, "right": depth}
        if not faces or any(face not in valid for face in faces) or len(set(faces)) != len(faces):
            raise ValueError("Select one or more unique exposed pillar faces")
        surface = height * sum((valid[face] for face in faces), Decimal("0"))
        return {"width_m": width, "height_m": height, "depth_m": depth, "area_m2": surface, "gross_area_m2": surface, "net_area_m2": surface, "opening_deduction_m2": Decimal("0"), "surface_area_m2": surface, "linear_length_m": None, "exposed_faces": list(faces)}
    gross = width * height
    if region_type in {"window", "door"}:
        return {"width_m": width, "height_m": height, "area_m2": gross, "gross_area_m2": gross, "net_area_m2": gross, "opening_deduction_m2": Decimal("0"), "surface_area_m2": gross, "linear_length_m": None}
    net = gross - opening_deduction
    if net < 0:
        raise ValueError("Opening deductions exceed the wall gross area")
    return {"width_m": width, "height_m": height, "area_m2": net, "gross_area_m2": gross, "net_area_m2": net, "opening_deduction_m2": opening_deduction, "surface_area_m2": net, "linear_length_m": None}
