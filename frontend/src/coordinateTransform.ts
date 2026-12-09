export type Point = { x: number; y: number };

export type Viewport = {
  scale: number;
  offsetX: number;
  offsetY: number;
};

export function originalToCanvas(point: Point, viewport: Viewport): Point {
  return {
    x: point.x * viewport.scale + viewport.offsetX,
    y: point.y * viewport.scale + viewport.offsetY,
  };
}

export function canvasToOriginal(point: Point, viewport: Viewport): Point {
  return {
    x: (point.x - viewport.offsetX) / viewport.scale,
    y: (point.y - viewport.offsetY) / viewport.scale,
  };
}

export function fitToView(
  imageWidth: number,
  imageHeight: number,
  viewWidth: number,
  viewHeight: number,
  padding = 24,
): Viewport {
  const scale = Math.min(
    Math.max(viewWidth - padding * 2, 1) / imageWidth,
    Math.max(viewHeight - padding * 2, 1) / imageHeight,
  );
  return {
    scale,
    offsetX: (viewWidth - imageWidth * scale) / 2,
    offsetY: (viewHeight - imageHeight * scale) / 2,
  };
}

export function zoomAt(viewport: Viewport, factor: number, anchor: Point): Viewport {
  const nextScale = Math.min(Math.max(viewport.scale * factor, 0.1), 20);
  const imagePoint = canvasToOriginal(anchor, viewport);
  return {
    scale: nextScale,
    offsetX: anchor.x - imagePoint.x * nextScale,
    offsetY: anchor.y - imagePoint.y * nextScale,
  };
}

export function pan(viewport: Viewport, deltaX: number, deltaY: number): Viewport {
  return { ...viewport, offsetX: viewport.offsetX + deltaX, offsetY: viewport.offsetY + deltaY };
}

export function flattenPoints(points: Point[], viewport: Viewport): number[] {
  return points.flatMap((point) => {
    const canvasPoint = originalToCanvas(point, viewport);
    return [canvasPoint.x, canvasPoint.y];
  });
}

export function flattenOriginalPoints(points: Point[]): number[] {
  return points.flatMap((point) => [point.x, point.y]);
}

export function validPolygonPoints(points: Point[]): Point[] {
  return points.filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y));
}

export function hasMinimumPolygonPoints(points: Point[]): boolean {
  return validPolygonPoints(points).length >= 3;
}

