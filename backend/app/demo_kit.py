"""Judges' demo kit (D-43): everything the automated Demo page needs, served by the real backend.

* `base_png()` draws an illustrated enemy base (isometric grass diamond, tile grid, walls and labelled
  buildings). It is clearly marked as an illustration, not a game screenshot. Building positions are the
  ones the mock Scout reports, so in mock mode the markers sit on the drawings; with a real provider the
  Scout reads the picture like any upload.
* `kit()` returns the demo army, a village scenario, raid moments for live calls and war attacks.

The demo then calls the normal endpoints (scout, analyze, override, advise, live call, village, war score):
nothing in the demo bypasses the agents, the validators or the budget.
"""
from __future__ import annotations

import io
import json
from functools import lru_cache
from typing import Any

from . import config, mock_data

W, H = 1200, 900
COLORS = {
    "town_hall": (214, 162, 60), "clan_castle": (160, 82, 45), "inferno_tower": (220, 70, 40),
    "scattershot": (120, 120, 130), "air_defense": (70, 110, 200), "eagle_artillery": (90, 90, 70),
}


def _scenario(name: str) -> dict[str, Any]:
    path = config.REPO_ROOT / "config" / "scenarios" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8"))["input"]


@lru_cache(maxsize=1)
def base_png() -> bytes:
    from PIL import Image, ImageDraw

    scout = mock_data._scout()
    g = scout["grid"]
    pt = {k: (v["x"] * W, v["y"] * H) for k, v in g.items()}
    img = Image.new("RGB", (W, H), (58, 96, 44))
    d = ImageDraw.Draw(img)
    d.polygon([pt["top"], pt["right"], pt["bottom"], pt["left"]], fill=(110, 160, 70), outline=(40, 70, 30))
    for i in range(1, 44):                     # tile grid lines (44 x 44)
        t = i / 44
        a = (pt["top"][0] + (pt["right"][0] - pt["top"][0]) * t, pt["top"][1] + (pt["right"][1] - pt["top"][1]) * t)
        b = (pt["left"][0] + (pt["bottom"][0] - pt["left"][0]) * t, pt["left"][1] + (pt["bottom"][1] - pt["left"][1]) * t)
        c = (pt["top"][0] + (pt["left"][0] - pt["top"][0]) * t, pt["top"][1] + (pt["left"][1] - pt["top"][1]) * t)
        e = (pt["right"][0] + (pt["bottom"][0] - pt["right"][0]) * t, pt["right"][1] + (pt["bottom"][1] - pt["right"][1]) * t)
        d.line([a, b], fill=(100, 148, 64))
        d.line([c, e], fill=(100, 148, 64))
    cx, cy = W * 0.5, H * 0.45                 # wall ring around the core
    d.polygon([(cx, cy - H * 0.22), (cx + W * 0.2, cy), (cx, cy + H * 0.22), (cx - W * 0.2, cy)],
              outline=(120, 120, 120), width=6)
    for det in scout["detections"]:
        x, y, r = det["x"] * W, det["y"] * H, 26 if det["type"] == "town_hall" else 18
        d.polygon([(x, y - r), (x + r * 1.4, y), (x, y + r), (x - r * 1.4, y)], fill=COLORS.get(det["type"], (150, 150, 150)),
                  outline=(30, 30, 30))
        d.text((x - r * 1.4, y + r + 2), det["type"].replace("_", " "), fill=(20, 20, 20))
    d.rectangle([0, 0, W, 28], fill=(30, 30, 30))
    d.text((10, 8), "WARROOM DEMO BASE - illustration for the judges' demo, not a game screenshot", fill=(250, 240, 200))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def kit() -> dict[str, Any]:
    village = _scenario("village_vs_a")
    return {
        "label": "Demo data: illustrated base, sample army and village. Advice only.",
        "player": {"name": "Demo Commander", "town_hall": 10, "clan": "Demo Clan",
                   "note": "In a real session this card comes from the Clash of Clans API (sign in with your tag)."},
        "army": _scenario("army_th10_air"),
        "mode": "war",
        "village": village,
        "live_states": [
            {"elapsed": "0:40", "destruction": 22, "th_alive": True, "hero_hp": {"archer_queen": 70},
             "defenses_alive": ["inferno_tower_1", "inferno_tower_2", "eagle_artillery_1"]},
            {"elapsed": "1:30", "destruction": 48, "th_alive": True, "hero_hp": {"archer_queen": 35},
             "defenses_alive": ["inferno_tower_2", "eagle_artillery_1"]},
            {"elapsed": "2:20", "destruction": 71, "th_alive": False, "stars": 2, "hero_hp": {},
             "defenses_alive": ["eagle_artillery_1"]},
        ],
        "war": {"bases_per_side": 5, "attacks": [
            {"attacker": "Demo Commander", "side": "us", "target_base": "1", "stars": 2, "destruction": 71},
            {"attacker": "Ally", "side": "us", "target_base": "2", "stars": 3, "destruction": 100},
            {"attacker": "Rival", "side": "them", "target_base": "1", "stars": 2, "destruction": 88},
            {"attacker": "Rival 2", "side": "them", "target_base": "3", "stars": 1, "destruction": 52}]},
    }
