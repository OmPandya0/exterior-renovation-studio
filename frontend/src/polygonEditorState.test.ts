import { describe, expect, it } from "vitest";

import { canvasToOriginal, originalToCanvas } from "./coordinateTransform";
import { canFinishDrawing, canSavePolygon, insertPolygonVertex, isPointWithinImage, isValidPolygonGeometry, movePolygonVertex, polygonLinePoints, removePolygonVertex } from "./polygonEditorState";

describe("polygon editor state", () => {
  it("converts backend point objects into Konva numeric coordinate arrays", () => {
    expect(polygonLinePoints([{ x: 10, y: 20 }, { x: 40, y: 20 }, { x: 40, y: 60 }])).toEqual([10, 20, 40, 20, 40, 60]);
  });

  it("moves the selected vertex in original-image coordinates", () => {
    const points = [{ x: 10, y: 20 }, { x: 40, y: 20 }, { x: 40, y: 60 }];
    expect(movePolygonVertex(points, 1, { x: 55, y: 35 })[1]).toEqual({ x: 55, y: 35 });
    expect(movePolygonVertex(points, 3, { x: 1, y: 1 })).toEqual(points);
  });


  it("preserves original coordinates through zoom and pan round trips", () => {
    const viewport = { scale: 1.8, offsetX: 35, offsetY: 22 };
    const original = { x: 240, y: 135 };
    expect(canvasToOriginal(originalToCanvas(original, viewport), viewport)).toEqual(original);
  });

  it("requires at least three finite points before saving", () => {
    expect(canSavePolygon([{ x: 1, y: 1 }, { x: 2, y: 2 }])).toBe(false);
    expect(canSavePolygon([{ x: 1, y: 1 }, { x: 2, y: 2 }, { x: 3, y: 3 }])).toBe(false);
    expect(canSavePolygon([{ x: 1, y: 1 }, { x: 10, y: 1 }, { x: 3, y: 8 }])).toBe(true);
    expect(canSavePolygon([{ x: 1, y: 1 }, { x: Number.NaN, y: 2 }, { x: 3, y: 3 }])).toBe(false);
  });

  it("accepts only points inside the source image bounds", () => {
    const bounds = { width: 564, height: 705 };
    expect(isPointWithinImage({ x: 0, y: 0 }, bounds)).toBe(true);
    expect(isPointWithinImage({ x: 564, y: 705 }, bounds)).toBe(true);
    expect(isPointWithinImage({ x: -0.01, y: 200 }, bounds)).toBe(false);
    expect(isPointWithinImage({ x: 300, y: 705.01 }, bounds)).toBe(false);
  });

  it("inserts an add-vertex click at the nearest polygon boundary position", () => {
    const polygon = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 100 }, { x: 0, y: 100 }];
    const result = insertPolygonVertex(polygon, { x: 40, y: 4 });
    expect(result?.index).toBe(1);
    expect(result?.points[1]).toEqual({ x: 40, y: 4 });
    expect(result?.points).toHaveLength(5);
    expect(isValidPolygonGeometry(result?.points ?? [])).toBe(true);
  });

  it("accepts an interior add-vertex click while preserving valid geometry", () => {
    const polygon = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 100 }, { x: 0, y: 100 }];
    expect(insertPolygonVertex(polygon, { x: 50, y: 50 })).not.toBeNull();
  });

  it("only finishes a drawing with three distinct valid vertices", () => {
    expect(canFinishDrawing([{ x: 0, y: 0 }, { x: 10, y: 0 }])).toBe(false);
    expect(canFinishDrawing([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 10 }])).toBe(true);
    expect(canFinishDrawing([{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 0 }])).toBe(false);
  });

  it("removes only a selected vertex while preserving the minimum polygon", () => {
    const polygon = [{ x: 0, y: 0 }, { x: 100, y: 0 }, { x: 100, y: 100 }, { x: 0, y: 100 }];
    expect(removePolygonVertex(polygon, 1)).toHaveLength(3);
    expect(removePolygonVertex(polygon.slice(0, 3), 1)).toBeNull();
    expect(removePolygonVertex(polygon, 8)).toBeNull();
  });
});
