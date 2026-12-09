import { describe, expect, it } from "vitest";
import { defaultMeasurementMethod } from "./MeasurementsPage";

describe("measurement defaults", () => {
  it("uses direct dimensions for walls and architectural openings", () => {
    expect(defaultMeasurementMethod("exterior_wall")).toBe("direct_dimensions");
    expect(defaultMeasurementMethod("balcony_wall")).toBe("direct_dimensions");
    expect(defaultMeasurementMethod("window")).toBe("direct_dimensions");
    expect(defaultMeasurementMethod("door")).toBe("direct_dimensions");
    expect(defaultMeasurementMethod("pillar")).toBe("direct_dimensions");
  });

  it("uses direct length for railings and manual area for other surfaces", () => {
    expect(defaultMeasurementMethod("railing")).toBe("direct_length");
    expect(defaultMeasurementMethod("other")).toBe("manual_area");
  });
});
