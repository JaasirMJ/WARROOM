import { describe, expect, it } from "vitest";
import { clamp01, clickToNorm, deploymentPath, polygonPoints, toNorm, toPx } from "./geometry";

describe("geometry (F-01)", () => {
  it("round-trips normalized <-> pixels at several sizes", () => {
    for (const [w, h] of [
      [100, 50],
      [1568, 882],
      [390, 700],
    ]) {
      const p = { x: 0.25, y: 0.8 };
      const px = toPx(p, w, h);
      expect(px).toEqual({ x: 0.25 * w, y: 0.8 * h });
      const back = toNorm(px.x, px.y, w, h);
      expect(back.x).toBeCloseTo(0.25);
      expect(back.y).toBeCloseTo(0.8);
    }
  });

  it("clamps out-of-range and handles zero size", () => {
    expect(clamp01(1.5)).toBe(1);
    expect(clamp01(-2)).toBe(0);
    expect(toNorm(10, 10, 0, 0)).toEqual({ x: 0, y: 0 });
  });

  it("converts clicks relative to the element box", () => {
    expect(clickToNorm(150, 75, { left: 100, top: 50, width: 200, height: 100 })).toEqual({ x: 0.25, y: 0.25 });
  });

  it("formats polygons for a 0 0 1 1 viewBox", () => {
    expect(
      polygonPoints([
        { x: 0.1, y: 0.2 },
        { x: 0.33333333, y: 1 },
        { x: 0, y: 0 },
      ]),
    ).toBe("0.1,0.2 0.3333,1 0,0");
  });

  it("orders the deployment path from the entry and skips steps without coordinates", () => {
    const path = deploymentPath({ x: 0.5, y: 0.95 }, [
      { order: 2, x: 0.2, y: 0.2 },
      { order: 1, x: 0.4, y: 0.4 },
      { order: 3 },
    ]);
    expect(path).toEqual([
      { x: 0.5, y: 0.95 },
      { x: 0.4, y: 0.4 },
      { x: 0.2, y: 0.2 },
    ]);
  });
});

import { imageToTile, tileToImage } from "./geometry";

describe("grid affine (R0.1)", () => {
  it("round-trips tile <-> image through the calibration matrix", () => {
    const n = 44;
    const m = [(0.96 - 0.5) / n, (0.5 - 0.04) / n, (0.04 - 0.5) / n, (0.5 - 0.04) / n, 0.5, 0.04];
    const t = { x: 12.5, y: 30 };
    const back = imageToTile(tileToImage(t, m), m);
    expect(back.x).toBeCloseTo(12.5);
    expect(back.y).toBeCloseTo(30);
    expect(tileToImage({ x: 0, y: 0 }, m)).toEqual({ x: 0.5, y: 0.04 });
  });
});
