import { describe, expect, it } from "vitest";
import { referenceLinePixelDistance } from "./ReferenceLineCalibration";

describe("reference-line geometry", () => {
  it("calculates horizontal and diagonal pixel distances", () => {
    expect(referenceLinePixelDistance({ x: 0, y: 0 }, { x: 120, y: 0 })).toBe(120);
    expect(referenceLinePixelDistance({ x: 0, y: 0 }, { x: 120, y: 160 })).toBe(200);
  });

  it("does not create a distance until both endpoints exist", () => {
    expect(referenceLinePixelDistance({ x: 10, y: 10 }, null)).toBeNull();
    expect(referenceLinePixelDistance({ x: 10, y: 10 }, { x: 10, y: 10 })).toBe(0);
  });
});
