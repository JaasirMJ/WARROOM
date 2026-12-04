// Coordinate helpers (spec 7.0): normalized [0,1], origin top-left, y down, on the processed image.
import type { Point } from "../types/api";

export const clamp01 = (v: number): number => Math.min(1, Math.max(0, v));

export function toPx(p: Point, width: number, height: number): Point {
  return { x: p.x * width, y: p.y * height };
}

export function toNorm(px: number, py: number, width: number, height: number): Point {
  if (width <= 0 || height <= 0) return { x: 0, y: 0 };
  return { x: clamp01(px / width), y: clamp01(py / height) };
}

/** Normalized point from a click on an element whose box is `rect`. */
export function clickToNorm(
  clientX: number,
  clientY: number,
  rect: { left: number; top: number; width: number; height: number },
): Point {
  return toNorm(clientX - rect.left, clientY - rect.top, rect.width, rect.height);
}

/** SVG "points" attribute for a polygon/polyline in a viewBox of 0 0 1 1. */
export function polygonPoints(points: Point[]): string {
  return points.map((p) => `${round(p.x)},${round(p.y)}`).join(" ");
}

export function round(v: number, digits = 4): number {
  const f = 10 ** digits;
  return Math.round(v * f) / f;
}

/** Ordered path: entry point followed by every deployment step that has coordinates, in `order`. */
export function deploymentPath(
  entry: Point | null,
  steps: { order: number; x?: number | null; y?: number | null }[],
): Point[] {
  const pts = [...steps]
    .filter((s) => s.x != null && s.y != null)
    .sort((a, b) => a.order - b.order)
    .map((s) => ({ x: s.x as number, y: s.y as number }));
  return entry ? [entry, ...pts] : pts;
}

export function distance(a: Point, b: Point): number {
  return Math.hypot(a.x - b.x, a.y - b.y);
}

/** Inverse of the tile->image affine matrix [a b c d e f]; returns tile (u, v) for an image point. */
export function imageToTile(p: Point, m: number[]): Point {
  const [a, b, c, d, e, f] = m;
  const det = a * d - c * b;
  if (Math.abs(det) < 1e-12) return { x: 0, y: 0 };
  const dx = p.x - e;
  const dy = p.y - f;
  return { x: (dx * d - c * dy) / det, y: (a * dy - dx * b) / det };
}

export function tileToImage(t: Point, m: number[]): Point {
  const [a, b, c, d, e, f] = m;
  return { x: e + a * t.x + c * t.y, y: f + b * t.x + d * t.y };
}

export const CORNERS = ["top", "right", "bottom", "left"] as const;
