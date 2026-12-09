import { flattenOriginalPoints, hasMinimumPolygonPoints, validPolygonPoints, type Point } from "./coordinateTransform";

export type ImageBounds = { width: number; height: number };

export function polygonLinePoints(points: Point[]): number[] {
  return flattenOriginalPoints(validPolygonPoints(points));
}

export function movePolygonVertex(points: Point[], index: number, next: Point): Point[] {
  if (index < 0 || index >= points.length || !Number.isFinite(next.x) || !Number.isFinite(next.y)) return points;
  return points.map((point, pointIndex) => pointIndex === index ? next : point);
}

export function isPointWithinImage(point: Point, bounds: ImageBounds): boolean {
  return Number.isFinite(point.x) && Number.isFinite(point.y) && point.x >= 0 && point.y >= 0 && point.x <= bounds.width && point.y <= bounds.height;
}

export function clampPointToImage(point: Point, bounds: ImageBounds): Point {
  return { x: Math.max(0, Math.min(bounds.width, point.x)), y: Math.max(0, Math.min(bounds.height, point.y)) };
}

function orientation(a: Point, b: Point, c: Point): number {
  return (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
}

function onSegment(a: Point, b: Point, point: Point): boolean {
  return point.x >= Math.min(a.x, b.x) && point.x <= Math.max(a.x, b.x) && point.y >= Math.min(a.y, b.y) && point.y <= Math.max(a.y, b.y);
}

function segmentsIntersect(a: Point, b: Point, c: Point, d: Point): boolean {
  const abC = orientation(a, b, c); const abD = orientation(a, b, d); const cdA = orientation(c, d, a); const cdB = orientation(c, d, b);
  const epsilon = 1e-7;
  if (Math.abs(abC) < epsilon && onSegment(a, b, c)) return true;
  if (Math.abs(abD) < epsilon && onSegment(a, b, d)) return true;
  if (Math.abs(cdA) < epsilon && onSegment(c, d, a)) return true;
  if (Math.abs(cdB) < epsilon && onSegment(c, d, b)) return true;
  return (abC > 0) !== (abD > 0) && (cdA > 0) !== (cdB > 0);
}

export function isSimplePolygon(points: Point[]): boolean {
  if (points.length < 3) return false;
  for (let first = 0; first < points.length; first += 1) {
    const second = (first + 1) % points.length;
    for (let other = first + 1; other < points.length; other += 1) {
      const otherSecond = (other + 1) % points.length;
      if (first === other || second === other || first === otherSecond) continue;
      if (segmentsIntersect(points[first], points[second], points[other], points[otherSecond])) return false;
    }
  }
  return true;
}

export function isValidPolygonGeometry(points: Point[]): boolean {
  const valid = validPolygonPoints(points);
  if (valid.length < 3 || new Set(valid.map((point) => `${point.x}:${point.y}`)).size < 3 || !isSimplePolygon(valid)) return false;
  const area = valid.reduce((sum, point, index) => {
    const next = valid[(index + 1) % valid.length];
    return sum + point.x * next.y - next.x * point.y;
  }, 0) / 2;
  return Math.abs(area) >= 0.5;
}

export function insertPolygonVertex(points: Point[], next: Point): { points: Point[]; index: number } | null {
  if (!isPointWithinImage(next, { width: Number.MAX_SAFE_INTEGER, height: Number.MAX_SAFE_INTEGER }) || points.length < 3) return null;
  let bestIndex = 0;
  let bestDistance = Number.POSITIVE_INFINITY;
  for (let index = 0; index < points.length; index += 1) {
    const start = points[index]; const end = points[(index + 1) % points.length];
    const dx = end.x - start.x; const dy = end.y - start.y;
    const denominator = dx * dx + dy * dy;
    const t = denominator === 0 ? 0 : Math.max(0, Math.min(1, ((next.x - start.x) * dx + (next.y - start.y) * dy) / denominator));
    const closest = { x: start.x + t * dx, y: start.y + t * dy };
    const distance = Math.hypot(next.x - closest.x, next.y - closest.y);
    if (distance < bestDistance) { bestDistance = distance; bestIndex = index; }
  }
  const updated = [...points.slice(0, bestIndex + 1), next, ...points.slice(bestIndex + 1)];
  return isValidPolygonGeometry(updated) ? { points: updated, index: bestIndex + 1 } : null;
}

export function canSavePolygon(points: Point[]): boolean {
  return hasMinimumPolygonPoints(points) && isValidPolygonGeometry(points);
}

export function canFinishDrawing(points: Point[]): boolean {
  return canSavePolygon(points);
}

export function removePolygonVertex(points: Point[], index: number): Point[] | null {
  if (index < 0 || index >= points.length || points.length <= 3) return null;
  const updated = points.filter((_, pointIndex) => pointIndex !== index);
  return isValidPolygonGeometry(updated) ? updated : null;
}
