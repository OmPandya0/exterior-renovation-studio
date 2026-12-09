import math

from fastapi import HTTPException

from app.schemas.building_region import RegionPoint


def validate_polygon(points: list[RegionPoint], width: int, height: int) -> list[dict[str, float]]:
    if len(points) < 3:
        raise HTTPException(status_code=422, detail="A polygon needs at least three vertices")
    if len(points) > 500:
        raise HTTPException(status_code=422, detail="A polygon cannot exceed 500 vertices")
    normalized = [{"x": float(point.x), "y": float(point.y)} for point in points]
    for point in normalized:
        if not math.isfinite(point["x"]) or not math.isfinite(point["y"]):
            raise HTTPException(status_code=422, detail="Coordinates must be finite numbers")
        if point["x"] < 0 or point["x"] > width or point["y"] < 0 or point["y"] > height:
            raise HTTPException(status_code=422, detail="Coordinates must be inside the original image bounds")
    distinct = {(point["x"], point["y"]) for point in normalized}
    if len(distinct) < 3:
        raise HTTPException(status_code=422, detail="A polygon needs three distinct vertices")
    area = sum(
        normalized[index]["x"] * normalized[(index + 1) % len(normalized)]["y"]
        - normalized[(index + 1) % len(normalized)]["x"] * normalized[index]["y"]
        for index in range(len(normalized))
    ) / 2
    if abs(area) < 0.5:
        raise HTTPException(status_code=422, detail="Polygon area must be greater than zero")
    return normalized

