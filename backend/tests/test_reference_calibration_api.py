from test_measurements_api import _setup, measurement_client
import pytest


def test_calibration_preview_save_target_and_update_marks_target_stale(measurement_client):
    project_id, image_id, region_id = _setup(measurement_client)
    calibration_input = {"image_id": image_id, "region_id": region_id, "endpoint_a": {"x": 0, "y": 0}, "endpoint_b": {"x": 60, "y": 0}, "actual_distance": "3", "distance_unit": "ft", "reference_source_type": "site_measured", "provenance": "reference_based"}
    preview = measurement_client.post(f"/api/projects/{project_id}/calibrations/preview", json=calibration_input)
    assert preview.status_code == 200, preview.text
    assert float(preview.json()["scale_ft_per_px"]) == 0.05
    saved = measurement_client.post(f"/api/projects/{project_id}/calibrations", json=calibration_input)
    assert saved.status_code == 200, saved.text
    calibration_id = saved.json()["id"]
    listed = measurement_client.get(f"/api/projects/{project_id}/calibrations")
    assert listed.status_code == 200
    target = {"region_id": region_id, "endpoint_a": {"x": 0, "y": 0}, "endpoint_b": {"x": 70, "y": 0}}
    target_preview = measurement_client.post(f"/api/projects/{project_id}/calibrations/{calibration_id}/target/preview", json=target)
    assert target_preview.status_code == 200, target_preview.text
    assert float(target_preview.json()["target_length_ft"]) == 3.5
    target_saved = measurement_client.put(f"/api/projects/{project_id}/calibrations/{calibration_id}/target", json=target)
    assert target_saved.status_code == 200, target_saved.text
    assert target_saved.json()["measurement_method"] == "reference_line"
    updated = {**calibration_input, "endpoint_b": {"x": 50, "y": 0}}
    changed = measurement_client.patch(f"/api/projects/{project_id}/calibrations/{calibration_id}", json=updated)
    assert changed.status_code == 200, changed.text
    assert measurement_client.get(f"/api/projects/{project_id}/measurements").json()[0]["measurement_status"] == "stale"


def test_calibration_rejects_wrong_image_and_invalid_provenance(measurement_client):
    project_id, image_id, region_id = _setup(measurement_client)
    payload = {"image_id": "00000000-0000-0000-0000-000000000000", "region_id": region_id, "endpoint_a": {"x": 0, "y": 0}, "endpoint_b": {"x": 20, "y": 0}, "actual_distance": "3", "distance_unit": "ft", "reference_source_type": "site_measured", "provenance": "reference_based"}
    assert measurement_client.post(f"/api/projects/{project_id}/calibrations/preview", json=payload).status_code == 404
    payload["image_id"] = image_id
    payload["reference_source_type"] = "assumed_standard"
    assert measurement_client.post(f"/api/projects/{project_id}/calibrations/preview", json=payload).status_code == 422


def test_planar_calibration_persists_and_saves_area(measurement_client):
    project_id, image_id, region_id = _setup(measurement_client)
    payload = {"image_id": image_id, "region_id": region_id, "corners": [{"x": 0, "y": 0}, {"x": 80, "y": 0}, {"x": 80, "y": 60}, {"x": 0, "y": 60}], "actual_width": "20", "width_unit": "ft", "actual_height": "12", "height_unit": "ft", "description": "Front wall plane", "reference_source_type": "site_measured", "provenance": "reference_based", "associated_region_ids": [region_id]}
    preview = measurement_client.post(f"/api/projects/{project_id}/planar-calibrations/preview", json=payload)
    assert preview.status_code == 200, preview.text
    assert float(preview.json()["plane_area_m2"]) == pytest.approx(240 * 0.09290304)
    saved = measurement_client.post(f"/api/projects/{project_id}/planar-calibrations", json=payload)
    assert saved.status_code == 200, saved.text
    calibration_id = saved.json()["id"]
    assert saved.json()["calibration_type"] == "planar_four_corner"
    assert len(saved.json()["corners"]) == 4
    areas = measurement_client.post(f"/api/projects/{project_id}/planar-calibrations/{calibration_id}/regions/preview", json={"region_ids": [region_id]})
    assert areas.status_code == 200, areas.text
    stored = measurement_client.put(f"/api/projects/{project_id}/planar-calibrations/{calibration_id}/regions", json={"region_ids": [region_id]})
    assert stored.status_code == 200, stored.text
    measurement = measurement_client.get(f"/api/projects/{project_id}/measurements").json()[0]
    assert measurement["measurement_method"] == "planar_area"
    assert float(measurement["area_m2"]) > 0
