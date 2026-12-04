"""Tile grid model (WARROOM_RULES 0.1, 3.1).

The village is an isometric diamond in the screenshot. A grid calibration gives the image
positions (normalized, 0-1) of its four corners. Tile space (u, v) in [0, N] maps to the image
by an affine transform: image = top + (right - top) * u / N + (left - top) * v / N.
That is exact for an isometric (parallel) projection, so it can be inverted.

deploy_valid(tile) = inside_map(tile) AND tile not in (footprint expanded by 1) of any known
non-trap building. Only detected/tagged buildings are known, so a valid result inside the base
is "valid against known buildings"; the outer border strip is always valid (rule 3.1).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional

from . import gameconfig
from .schemas import BaseMap, Detection, GridCalibration, Point


@dataclass(frozen=True)
class Footprint:
    id: str
    type: str
    x: int
    y: int
    w: int
    h: int
    category: str = "building"

    def contains(self, tx: int, ty: int, pad: int = 0) -> bool:
        return self.x - pad <= tx < self.x + self.w + pad and self.y - pad <= ty < self.y + self.h + pad


class Grid:
    def __init__(self, cal: GridCalibration, n: Optional[int] = None):
        self.cal = cal
        self.n = n or gameconfig.grid_size()
        t, r, l_ = cal.top, cal.right, cal.left
        self.ox, self.oy = t.x, t.y
        self.ax, self.ay = (r.x - t.x) / self.n, (r.y - t.y) / self.n     # per +1 u
        self.bx, self.by = (l_.x - t.x) / self.n, (l_.y - t.y) / self.n   # per +1 v
        self.det = self.ax * self.by - self.bx * self.ay
        if abs(self.det) < 1e-12:
            raise ValueError("Grid calibration corners are collinear")

    def to_image(self, u: float, v: float) -> Point:
        x = self.ox + self.ax * u + self.bx * v
        y = self.oy + self.ay * u + self.by * v
        return Point(x=min(1.0, max(0.0, x)), y=min(1.0, max(0.0, y)))

    def to_tile(self, p: Point) -> tuple[float, float]:
        dx, dy = p.x - self.ox, p.y - self.oy
        u = (dx * self.by - self.bx * dy) / self.det
        v = (self.ax * dy - dx * self.ay) / self.det
        return u, v

    def tile_of(self, p: Point) -> tuple[int, int]:
        u, v = self.to_tile(p)
        return math.floor(u), math.floor(v)

    def inside(self, tx: int, ty: int) -> bool:
        return 0 <= tx < self.n and 0 <= ty < self.n

    def on_border_strip(self, tx: int, ty: int) -> bool:
        b = int(gameconfig.get("grid", "border_strip_tiles", default=1))
        return self.inside(tx, ty) and (tx < b or ty < b or tx >= self.n - b or ty >= self.n - b)

    def svg_matrix(self) -> list[float]:
        """matrix(a b c d e f) mapping tile space to the normalized image (for the overlay)."""
        return [self.ax, self.ay, self.bx, self.by, self.ox, self.oy]


def footprints(base: BaseMap, grid: Grid) -> list[Footprint]:
    sizes = gameconfig.get("footprints", default={}) or {}
    out = []
    for d in base.detections:
        w, h = sizes.get(d.type, [2, 2])
        u, v = grid.to_tile(Point(x=d.x, y=d.y))           # detection = centre of the building
        out.append(Footprint(d.id, d.type, int(round(u - w / 2)), int(round(v - h / 2)), int(w), int(h)))
    return out


def deploy_check(grid: Grid, fps: Iterable[Footprint], p: Point) -> tuple[bool, str]:
    """(valid, reason) for a troop/hero/CC/siege drop point."""
    tx, ty = grid.tile_of(p)
    if not grid.inside(tx, ty):
        return False, f"tile ({tx},{ty}) is outside the map"
    pad = int(gameconfig.get("grid", "no_deploy_border_tiles", default=1))
    for f in fps:
        if f.category == "trap":
            continue                                   # traps never block deployment
        if f.contains(tx, ty, pad):
            return False, f"tile ({tx},{ty}) is inside the no-deploy zone of {f.id} ({f.type} + {pad}-tile border)"
    if grid.on_border_strip(tx, ty):
        return True, f"tile ({tx},{ty}) is on the outer border strip (always valid)"
    return True, f"tile ({tx},{ty}) is open against all known buildings (untagged buildings are not checked)"


def blocked_tiles(grid: Grid, fps: Iterable[Footprint]) -> list[list[int]]:
    pad = int(gameconfig.get("grid", "no_deploy_border_tiles", default=1))
    cells = set()
    for f in fps:
        if f.category == "trap":
            continue
        for x in range(max(0, f.x - pad), min(grid.n, f.x + f.w + pad)):
            for y in range(max(0, f.y - pad), min(grid.n, f.y + f.h + pad)):
                cells.add((x, y))
    return [list(c) for c in sorted(cells)]


def detection_tile(grid: Grid, d: Detection) -> tuple[int, int]:
    return grid.tile_of(Point(x=d.x, y=d.y))
