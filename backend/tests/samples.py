"""Sample inputs built from fixtures (made-up values; never the shipped game data)."""
import io
import json
import struct
import zlib
from pathlib import Path

from PIL import Image

from app.schemas import ArmyInput, AttackPlan, BaseMap, VillageInput


def det(id, type, x=0.5, y=0.5, conf=0.8, status="estimated", source="screenshot", level=None):
    return {"id": id, "type": type, "x": x, "y": y, "level": level, "confidence": conf,
            "status": status, "source": source}


GRID = {"top": {"x": 0.5, "y": 0.04}, "right": {"x": 0.96, "y": 0.5},
        "bottom": {"x": 0.5, "y": 0.96}, "left": {"x": 0.04, "y": 0.5}, "source": "manual"}


def base_clear():
    return BaseMap.model_validate({"grid": GRID, "detections": [
        det("town_hall_1", "town_hall", 0.5, 0.45, 0.9),
        det("inferno_tower_1", "inferno_tower", 0.4, 0.5),
        det("air_defense_1", "air_defense", 0.35, 0.35, 0.7),
    ]})


def base_empty():
    return BaseMap(image_ok=False, detections=[], missing_info=["Image too blurry"])


def base_unknown_threat():
    return BaseMap.model_validate({"grid": GRID, "detections": [
        det("town_hall_1", "town_hall", 0.5, 0.45),
        det("inferno_tower_1", "inferno_tower", 0.4, 0.5, status="unknown"),
    ]})


def base_dup_ids_raw():
    return {"detections": [det("a", "town_hall"), det("a", "air_defense")]}


def army_valid(**kw):
    d = dict(town_hall=10, troops={"alpha": 10, "bravo": 4}, spells={"zap": 2, "boost": 1},
             heroes_available=["King", "Queen"], army_capacity=40, spell_capacity=5,
             cc_troops={"bravo": 2}, cc_spells={"zap": 1}, cc_troop_capacity=10, cc_spell_capacity=1)
    d.update(kw)
    return ArmyInput(**d)


def plan_for(base: BaseMap, army: ArmyInput, respond_to=None, **kw) -> AttackPlan:
    threats = [d for d in base.detections if d.type in
               ("inferno_tower", "scattershot", "air_defense", "eagle_artillery") and d.status != "unknown"]
    respond_to = [d.id for d in threats] if respond_to is None else respond_to
    deployment = [{"order": i + 1, "action": f"hit {d.id}", "x": d.x, "y": d.y, "target_id": d.id}
                  for i, d in enumerate(threats)] or [{"order": 1, "action": "go"}]
    order_of = {d.id: i + 1 for i, d in enumerate(threats)}
    data = {
        "summary": "test plan", "entry": {"point": {"x": 0.5, "y": 0.95}, "label": "South"},
        "funnel": "south funnel", "funnel_points": [{"x": 0.5, "y": 0.8}],
        "priority_targets": [d.id for d in threats],
        "threat_responses": [{"detection_id": i, "response": "dedicated group", "deployment_orders": [order_of[i]]}
                             for i in respond_to],
        "deployment": deployment,
        "possible_trap_zones": [{"polygon": [{"x": 0.1, "y": 0.1}, {"x": 0.2, "y": 0.1}, {"x": 0.15, "y": 0.2}],
                                 "label": "possible trap zone (uncertain)"}],
        "troops_used": dict(army.troops), "spells_used": dict(army.spells),
        "cc_troops_used": dict(army.cc_troops), "cc_spells_used": dict(army.cc_spells),
        "heroes_used": list(army.heroes_available),
    }
    data.update(kw)
    return AttackPlan.model_validate(data)


# ---------------------------------------------------------------- images
def png_bytes(w=64, h=48, color=(200, 30, 30)):
    b = io.BytesIO()
    Image.new("RGB", (w, h), color).save(b, format="PNG")
    return b.getvalue()


def jpeg_bytes(w=64, h=48):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (10, 120, 10)).save(b, format="JPEG")
    return b.getvalue()


def webp_bytes(w=64, h=48):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (10, 10, 120)).save(b, format="WEBP")
    return b.getvalue()


def jpeg_with_exif_rotation(w=40, h=20):
    img = Image.new("RGB", (w, h), (255, 255, 0))
    exif = img.getexif()
    exif[0x0112] = 6       # rotate 90 CW on display
    exif[0x010F] = "TestCam"
    b = io.BytesIO()
    img.save(b, format="JPEG", exif=exif.tobytes())
    return b.getvalue()


def truncated_png():
    data = png_bytes(300, 300, (1, 2, 3))
    return data[: len(data) // 2]


def corrupt_png():
    return b"\x89PNG\r\n\x1a\n" + b"garbage" * 50


def pdf_bytes():
    return b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << >>\n%%EOF\n"


def huge_dims_png(w=50000, h=50000):
    """Valid PNG header declaring huge dimensions (decompression-bomb test)."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00")) + chunk(b"IEND", b"")


# ---------------------------------------------------------------- village states (12.3)
SCENARIOS = Path(__file__).resolve().parents[2] / "config" / "scenarios"


def scenario(name: str) -> dict:
    """The shipped scenario files (config/scenarios/) are the single source for VS-A/B/C and the demo army."""
    return json.loads((SCENARIOS / f"{name}.json").read_text(encoding="utf-8"))["input"]


def vs_a():
    return VillageInput.model_validate(scenario("village_vs_a"))


def vs_b():
    return VillageInput.model_validate(scenario("village_vs_b"))


def vs_c():
    return VillageInput.model_validate(scenario("village_vs_c"))
