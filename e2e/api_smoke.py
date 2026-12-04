"""End-to-end HTTP smoke test against a live backend (mock mode). Uses only urllib. See e2e/README.md."""
import io
import json
import time
import urllib.error
import urllib.request
import uuid

from PIL import Image

from checks import check, finish
from config import API as BASE


def req(method, path, body=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    r = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": ctype} if data else {})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            b = resp.read()
            return resp.status, resp.headers.get("content-type", ""), b
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read()


def j(b): return json.loads(b)


def upload(data, filename="base.png", ctype="image/png"):
    bd = uuid.uuid4().hex
    body = (f"--{bd}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + data + f"\r\n--{bd}--\r\n".encode()
    return req("POST", "/battle/scout", raw=body, ctype=f"multipart/form-data; boundary={bd}")



def poll(run_id, limit=10):
    t0 = time.time()
    while time.time() - t0 < limit:
        s, _, b = req("GET", f"/runs/{run_id}")
        if j(b)["state"] != "running":
            return j(b)
        time.sleep(0.1)
    return j(b)


def png(w=900, h=600):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 90, 30)).save(buf, format="PNG")
    return buf.getvalue()


ARMY = {"town_hall": 10, "troops": {"dragon": 8, "balloon": 4}, "spells": {"rage": 2, "freeze": 1},
        "heroes_available": ["barbarian_king", "archer_queen"], "army_capacity": 200, "spell_capacity": 5}

# Health
s, _, b = req("GET", "/health"); h = j(b)
check("A-01 health", s == 200 and h["llm_provider"] == "mock" and not h["game_data_verified"], f"{h['llm_provider']} verified={h['game_data_verified']}")

# Battle story
s, _, b = upload(png(), filename="../../etc/passwd.png"); sc = j(b)
check("A-02 scout upload (hostile filename)", s == 200 and len(sc["base_map"]["detections"]) == 7,
      f"scan={sc.get('scan_id','')[:8]} {sc.get('image_width')}x{sc.get('image_height')} calls={sc['cost']['calls']}")
check("S-13 scout output simulated, none confirmed",
      all(d["source"] == "simulated" and d["status"] != "confirmed" for d in sc["base_map"]["detections"]))
s, ct, b = req("GET", f"/scans/{sc['scan_id']}/image")
check("A-14 processed image served", s == 200 and ct == "image/png" and Image.open(io.BytesIO(b)).size == (900, 600))

bm = sc["base_map"]
bm["detections"][4]["x"] = 0.58; bm["detections"][4]["source"] = "screenshot"   # user moves scattershot, tries to keep label
s, _, b = req("POST", "/battle/analyze", {"scan_id": sc["scan_id"], "base_map": bm, "army": ARMY})
run_id = j(b)["run_id"]; st = poll(run_id); rep = st["report"]
check("A-06 analyze + poll", s == 200 and st["state"] == "done", f"status={rep['status']}")
check("E-01 approved + provisional label", rep["status"] == "approved" and "provisional: unverified game data" in rep["labels"], str(rep["labels"]))
check("CO-08 cost includes scout", rep["cost"]["includes_scout"] and rep["cost"]["calls"] == 5, f"calls={rep['cost']['calls']}")
s, _, b = req("GET", f"/runs/{run_id}/events"); ev = j(b)
seq = [(e["agent"], e["status"]) for e in ev]
check("UC-B6 one critic revision visible", seq.count(("critic", "revision_requested")) == 1, " > ".join(f"{a}:{x}" for a, x in seq))
plan = rep["plan"]
check("R4 drawable geometry present", plan["entry"]["point"] and plan["funnel_points"] and all(
      d["x"] is not None for d in plan["deployment"]) and plan["possible_trap_zones"][0]["uncertain"] is True)
check("UC-B15 trap zones only 'possible/uncertain'", all("uncertain" in z["label"] for z in plan["possible_trap_zones"]))

# Overrides
s, _, b = req("POST", f"/runs/{run_id}/override", {"action": "reject_plan", "detail": {"reason": "Try the north side"}})
st2 = poll(run_id)
check("O-01 reject plan -> new plan", s == 200 and st2["state"] == "done" and st2["report"]["plan"])
s, _, b = req("POST", f"/runs/{run_id}/override", {"action": "rerun_critic"}); poll(run_id)
s2, _, b2 = req("GET", f"/runs/{run_id}/cost")
check("O-03 rerun critic, cost updates", s == 200 and j(b2)["calls"] > rep["cost"]["calls"], f"calls now {j(b2)['calls']}")
s, _, b = req("POST", f"/runs/{run_id}/override", {"action": "reject_plan", "detail": {}})
check("O-09 malformed override -> 422", s == 422 and j(b)["error"] == "Invalid request")
s, _, b = req("GET", f"/overrides?run_id={run_id}")
check("O-05 override log", [o["action"] for o in j(b)] == ["reject_plan", "rerun_critic"])

# Error paths
s, _, b = upload(b"%PDF-1.4 not an image", filename="a.png")
check("A-03/IMG-09 PDF named .png -> 415", s == 415, j(b)["error"])
s, _, b = upload(b"\x89PNG\r\n\x1a\n" + b"junk" * 20)
check("IMG-02 corrupt PNG -> 422", s == 422)
s, _, b = req("POST", "/battle/analyze", {"base_map": bm})
check("A-05 missing army -> 422 with details", s == 422 and j(b)["details"])
s, _, b = req("POST", "/battle/analyze", {"scan_id": "gone", "base_map": bm, "army": ARMY})
check("PV-04 unknown scan -> 404", s == 404, j(b)["error"])
s, _, b = req("GET", "/runs/nope")
check("A-07 unknown run -> 404", s == 404)
s, _, b = req("POST", "/battle/analyze", {"base_map": bm, "army": {**ARMY, "army_capacity": 10}})
st3 = poll(j(b)["run_id"])
check("E-03 over-capacity army rejected, no plan", st3["report"]["status"] == "rejected" and st3["report"]["plan"] is None,
      st3["report"]["explanation"][:80])

# Rules
s, _, b = req("PUT", "/profile/rules", [{"id": "no_dragons", "kind": "never_use_troop", "troop": "dragon"}])
s2, _, b2 = req("GET", "/profile/rules")
check("A-10 rules round trip", s == 200 and j(b2)[0]["id"] == "no_dragons")
s, _, b = req("POST", "/battle/analyze", {"base_map": bm, "army": ARMY})
st4 = poll(j(b)["run_id"])
check("UC-B12 stored rule enforced", st4["report"]["status"] == "rejected" and st4["report"]["rule_violations"][0]["rule_id"] == "no_dragons")
req("PUT", "/profile/rules", [])

# Village
vs_a = {"builders": [{"name": "B1", "minutes_remaining": 180}, {"name": "B2", "minutes_remaining": 180}],
        "heroes": [{"name": "King"}], "war_start_in_minutes": 1440, "war_end_in_minutes": 2880,
        "candidates": [{"id": "king1", "name": "King", "category": "hero", "hero": "King", "duration_minutes": 4320, "cost": 1, "resource": "dark"},
                       {"id": "cannon", "name": "Cannon", "category": "defense", "duration_minutes": 600, "cost": 1, "resource": "gold"},
                       {"id": "mine", "name": "Mine", "category": "economy", "duration_minutes": 300, "cost": 1, "resource": "gold"},
                       {"id": "lab1", "name": "Research", "category": "lab", "duration_minutes": 900, "cost": 1, "resource": "elixir"}],
        "resources": {"gold": 100, "elixir": 100, "dark": 100}}
s, _, b = req("POST", "/village/plan", vs_a); vp = j(b)
sched = {x["candidate_id"]: x for x in vp["plan"]["schedule"]}
check("E-05 VS-A over HTTP", s == 200 and sched["lab1"]["start_minute"] == 0 and vp["plan"]["skipped"][0]["reason_code"] == "war_conflict"
      and sched["cannon"]["start_minute"] == 180 and vp["review"]["approved"])
s, _, b = req("POST", "/village/plan", {"war_start_in_minutes": 10})
check("UC-V7 invalid village input -> 422", s == 422)
s, _, b = req("POST", "/overrides/log", {"action": "lock_builder", "detail": {"builder": "B1", "locked": True}})
check("O-07 lock_builder logged", s == 200 and j(b) == {"ok": True})

# Demo
s, _, b = req("GET", "/demo/mock_demo_01")
check("A-12 demo cache served", s == 200 and j(b)["cached"] is True and j(b)["simulated"] is True)
s, _, b = req("GET", "/demo/..%2F..%2Fetc%2Fpasswd")
check("A-13 traversal blocked", s == 400)

# Secrets never leak
s, _, b = req("GET", "/health")
check("SEC-02 no key in /health", b"api_key" not in b.lower())

finish("HTTP smoke checks")
