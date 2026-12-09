from decimal import Decimal

import pytest

from app.services.measurements import AREA_UNITS, FT_TO_M, IN_TO_M, calculate, length_m, planar_calibration, transform_planar_polygon, reference_scale, target_length


def test_exact_unit_constants_and_mixed_length():
    assert FT_TO_M == Decimal("0.3048")
    assert IN_TO_M == Decimal("0.0254")
    assert length_m("5", "ft", "width") + length_m("6", "in", "height") == Decimal("1.6764")
    assert AREA_UNITS["sq_ft"] == Decimal("0.09290304")


def test_wall_area_and_opening_deduction_are_decimal_based():
    result = calculate("exterior_wall", "direct_dimensions", {"width": "20", "height": "10", "length_unit": "ft"}, Decimal("41") * AREA_UNITS["sq_ft"])
    assert result["gross_area_m2"] == Decimal("200") * AREA_UNITS["sq_ft"]
    assert result["net_area_m2"] == Decimal("159") * AREA_UNITS["sq_ft"]


def test_pillar_exposed_faces():
    result = calculate("pillar", "direct_dimensions", {"width": "1.5", "depth": "1.5", "height": "10", "length_unit": "ft", "exposed_faces": ["front", "back", "left", "right"]})
    assert result["surface_area_m2"] == Decimal("60") * AREA_UNITS["sq_ft"]
    adjacent = calculate("pillar", "direct_dimensions", {"width": "1.5", "depth": "1.5", "height": "10", "length_unit": "ft", "exposed_faces": ["front", "left"]})
    one_face = calculate("pillar", "direct_dimensions", {"width": "1.5", "depth": "1.5", "height": "10", "length_unit": "ft", "exposed_faces": ["front"]})
    assert adjacent["surface_area_m2"] == Decimal("30") * AREA_UNITS["sq_ft"]
    assert one_face["surface_area_m2"] == Decimal("15") * AREA_UNITS["sq_ft"]


def test_railing_is_linear_not_area():
    result = calculate("railing", "direct_length", {"length": "25", "length_unit": "ft"})
    assert result["linear_length_m"] == Decimal("25") * FT_TO_M


def test_balcony_wall_uses_dimension_area_without_special_rounding():
    result = calculate("balcony_wall", "direct_dimensions", {"width": "12", "height": "4", "length_unit": "ft"})
    assert result["gross_area_m2"] == Decimal("48") * AREA_UNITS["sq_ft"]


def test_reference_scale_three_feet_at_120_pixels_and_target_length():
    scale = reference_scale({"x": 0, "y": 0}, {"x": 120, "y": 0}, "3", "ft", 564, 705)
    assert scale["reference_pixel_distance"] == Decimal("120.0")
    assert scale["actual_distance_m"] == Decimal("0.9144")
    assert scale["scale_m_per_px"] == Decimal("0.00762")
    assert scale["scale_ft_per_px"] == Decimal("0.025")
    target = target_length({"x": 0, "y": 0}, {"x": 200, "y": 0}, scale["scale_m_per_px"], 564, 705)
    assert target["target_length_ft"] == Decimal("5.00")
    assert target["target_length_m"] == Decimal("1.52400")


def test_reference_scale_supports_diagonal_and_equivalent_units():
    diagonal = reference_scale({"x": 0, "y": 0}, {"x": 120, "y": 160}, "5", "ft", 564, 705)
    assert diagonal["reference_pixel_distance"] == Decimal("200.0")
    assert diagonal["scale_ft_per_px"] == Decimal("0.025")
    scales = [reference_scale({"x": 0, "y": 0}, {"x": 120, "y": 0}, value, unit, 564, 705)["scale_m_per_px"] for value, unit in [("3", "ft"), ("36", "in"), ("91.44", "cm"), ("914.4", "mm")]]
    assert scales == [Decimal("0.00762")] * 4


def test_reference_scale_rejects_invalid_endpoints_and_distances():
    import pytest

    with pytest.raises(ValueError, match="identical"):
        reference_scale({"x": 10, "y": 10}, {"x": 10, "y": 10}, "3", "ft", 564, 705)
    with pytest.raises(ValueError, match="greater than zero"):
        reference_scale({"x": 0, "y": 0}, {"x": 10, "y": 0}, "0", "ft", 564, 705)
    with pytest.raises(ValueError, match="within"):
        reference_scale({"x": -1, "y": 0}, {"x": 10, "y": 0}, "3", "ft", 564, 705)


def test_planar_calibration_and_polygon_area_use_homography():
    calibration = planar_calibration([{"x": 0, "y": 0}, {"x": 120, "y": 0}, {"x": 120, "y": 120}, {"x": 0, "y": 120}], "20", "ft", "12", "ft", 120, 120)
    assert calibration["plane_area_m2"] == Decimal("240") * AREA_UNITS["sq_ft"]
    _points, area = transform_planar_polygon([{"x": 0, "y": 0}, {"x": 60, "y": 0}, {"x": 60, "y": 60}, {"x": 0, "y": 60}], calibration["homography"], calibration["actual_width_m"], calibration["actual_height_m"])
    assert float(area) == pytest.approx(float(Decimal("60") * AREA_UNITS["sq_ft"]), abs=1e-6)


def test_planar_calibration_recovers_skewed_rectangle():
    calibration = planar_calibration([{"x": 30, "y": 20}, {"x": 170, "y": 35}, {"x": 150, "y": 155}, {"x": 15, "y": 140}], "20", "ft", "12", "ft", 200, 200)
    _points, area = transform_planar_polygon([{"x": 30, "y": 20}, {"x": 170, "y": 35}, {"x": 150, "y": 155}, {"x": 15, "y": 140}], calibration["homography"], calibration["actual_width_m"], calibration["actual_height_m"])
    assert float(area) == pytest.approx(float(Decimal("240") * AREA_UNITS["sq_ft"]), abs=1e-6)


def test_planar_calibration_rejects_invalid_quadrilaterals():
    import pytest

    invalid = [
        [{"x": 0, "y": 0}, {"x": 10, "y": 0}, {"x": 0, "y": 0}, {"x": 0, "y": 10}],
        [{"x": 0, "y": 0}, {"x": 10, "y": 10}, {"x": 0, "y": 10}, {"x": 10, "y": 0}],
        [{"x": 0, "y": 0}, {"x": 10, "y": 0}, {"x": 20, "y": 0}, {"x": 0, "y": 10}],
    ]
    for corners in invalid:
        with pytest.raises(ValueError):
            planar_calibration(corners, "20", "ft", "12", "ft", 200, 200)
