import { describe, expect, it } from "vitest";

import { canvasToOriginal, fitToView, originalToCanvas, pan, zoomAt } from "./coordinateTransform";
import { isPointWithinImage } from "./polygonEditorState";

describe("coordinate transformations", () => {
  it("round-trips original and canvas coordinates", () => {
    const viewport = { scale: 1.75, offsetX: 42, offsetY: 18 };
    const point = { x: 320, y: 140 };
    const canvas = originalToCanvas(point, viewport);
    const roundTrip = canvasToOriginal(canvas, viewport);
    expect(roundTrip.x).toBeCloseTo(point.x);
    expect(roundTrip.y).toBeCloseTo(point.y);
  });

  it("keeps a zoom anchor fixed", () => {
    const viewport = { scale: 1, offsetX: 20, offsetY: 10 };
    const anchor = { x: 300, y: 200 };
    const zoomed = zoomAt(viewport, 2, anchor);
    expect(originalToCanvas(canvasToOriginal(anchor, viewport), zoomed)).toEqual(anchor);
  });

  it("pans without changing the scale", () => {
    expect(pan({ scale: 2, offsetX: 5, offsetY: 8 }, 12, -4)).toEqual({ scale: 2, offsetX: 17, offsetY: 4 });
  });

  it("fits an image without changing its aspect ratio", () => {
    const viewport = fitToView(1600, 900, 800, 600, 20);
    expect(viewport.scale).toBeCloseTo(0.475);
    expect(1600 * viewport.scale / (900 * viewport.scale)).toBeCloseTo(1600 / 900);
    expect(viewport.offsetY).toBeGreaterThan(viewport.offsetX);
  });

  it("maps source corners and rejects the letterboxed area at multiple view scales", () => {
    const image = { width: 564, height: 705 };
    for (const view of [{ width: 760, height: 480 }, { width: 1200, height: 700 }, { width: 400, height: 500 }]) {
      const viewport = fitToView(image.width, image.height, view.width, view.height);
      for (const source of [{ x: 0, y: 0 }, { x: image.width, y: 0 }, { x: image.width, y: image.height }, { x: 0, y: image.height }, { x: image.width / 2, y: image.height / 2 }]) {
        const roundTrip = canvasToOriginal(originalToCanvas(source, viewport), viewport);
        expect(roundTrip.x).toBeCloseTo(source.x, 8);
        expect(roundTrip.y).toBeCloseTo(source.y, 8);
        expect(isPointWithinImage(roundTrip, image)).toBe(true);
      }
      const letterbox = { x: viewport.offsetX - 1, y: viewport.offsetY + image.height * viewport.scale / 2 };
      expect(isPointWithinImage(canvasToOriginal(letterbox, viewport), image)).toBe(false);
    }
  });
});

