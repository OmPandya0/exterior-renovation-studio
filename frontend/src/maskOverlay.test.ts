import { describe, expect, it } from "vitest";
import { grayscaleRgbaToColoredAlpha } from "./maskOverlay";

describe("SAM mask overlay conversion", () => {
  it("makes black mask pixels transparent and preserves white mask pixels", () => {
    const result = grayscaleRgbaToColoredAlpha(new Uint8ClampedArray([
      0, 0, 0, 255,
      255, 255, 255, 255,
      128, 128, 128, 255,
    ]));
    expect(Array.from(result)).toEqual([
      226, 162, 60, 0,
      226, 162, 60, 255,
      226, 162, 60, 128,
    ]);
  });
});
