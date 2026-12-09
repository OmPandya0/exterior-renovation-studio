import { describe, expect, it } from "vitest";
import { recalculationButtonState, refreshedMeasurement } from "./measurementReview";

const measurement = (status: string, method = "direct_dimensions") => ({ region_id: "region-1", region_name: "Wall", region_type: "exterior_wall", measurement_status: status, measurement_method: method, provenance: "user_measured" });

describe("measurement recalculation review state", () => {
  it("shows stale recalculation only for supported stale measurements", () => {
    expect(recalculationButtonState(measurement("stale"), false)).toEqual({ visible: true, disabled: false, label: "Recalculate stale measurement" });
    expect(recalculationButtonState(measurement("stale", "planar_area"), false).visible).toBe(false);
    expect(recalculationButtonState(measurement("confirmed"), false).visible).toBe(false);
  });

  it("locks duplicate requests and keeps stale state until refreshed data is confirmed", () => {
    expect(recalculationButtonState(measurement("stale"), true).label).toBe("Recalculating…");
    expect(recalculationButtonState(measurement("stale"), true).disabled).toBe(true);
    const refreshed = refreshedMeasurement([measurement("stale")], measurement("confirmed"));
    expect(refreshed[0].measurement_status).toBe("confirmed");
    expect(recalculationButtonState(refreshed[0], false).visible).toBe(false);
    expect(recalculationButtonState(measurement("stale"), false).visible).toBe(true);
  });
});
