import type { Measurement } from "./api";

export function recalculationButtonState(measurement: Measurement | undefined, inFlight: boolean): { visible: boolean; disabled: boolean; label: string } {
  const supported = measurement?.measurement_method !== "reference_line" && measurement?.measurement_method !== "planar_area";
  const visible = measurement?.measurement_status === "stale" && supported;
  return { visible, disabled: !visible || inFlight, label: inFlight ? "Recalculating…" : "Recalculate stale measurement" };
}

export function refreshedMeasurement(items: Measurement[], next: Measurement): Measurement[] {
  return items.map((item) => item.region_id === next.region_id ? next : item);
}
