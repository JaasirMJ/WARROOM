"""Save a full battle run for the fallback demo (spec 8.14). Never saves the image.

python scripts/make_demo_cache.py <name> [--image path.png]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

NAME = re.compile(r"^[a-z0-9_-]{1,40}$")
DEMO_ARMY_FILE = Path(__file__).resolve().parents[2] / "config" / "scenarios" / "army_th10_air.json"
DEMO_ARMY = json.loads(DEMO_ARMY_FILE.read_text(encoding="utf-8"))["input"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--image")
    ap.add_argument("--army", help="JSON file with an ArmyInput")
    a = ap.parse_args(argv)
    if not NAME.match(a.name):
        print("name must match ^[a-z0-9_-]{1,40}$")
        return 2
    import io

    from PIL import Image

    from app import config, service
    from app.schemas import AnalyzeRequest, ArmyInput

    if a.image:
        data = Path(a.image).read_bytes()
    else:
        buf = io.BytesIO()
        Image.new("RGB", (800, 600), (40, 60, 40)).save(buf, format="PNG")
        data = buf.getvalue()
    army = ArmyInput.model_validate(json.loads(Path(a.army).read_text()) if a.army else DEMO_ARMY)
    scan = service.battle_scout([data])
    run_id = service.battle_analyze(AnalyzeRequest(scan_id=scan.scan_id, base_map=scan.base_map, army=army)).run_id
    service.wait(run_id, timeout=600)
    st = service.run_status(run_id)
    if st.state != "done":
        print(f"run failed: {st.error}")
        return 1
    provider = config.settings().llm_provider
    out = {"base_map": scan.base_map.model_dump(), "army": army.model_dump(),
           "report": st.report.model_dump(), "events": [e.model_dump() for e in service.run_events(run_id)],
           "cost": st.report.cost.model_dump(), "provider": provider,
           "simulated": provider == "mock", "image_width": scan.image_width, "image_height": scan.image_height,
           "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    path = config.BACKEND_DIR / "demo_cache" / f"{a.name}.json"
    path.write_text(json.dumps(out, indent=2))
    service.shutdown_executor()
    print(f"saved {path.relative_to(config.REPO_ROOT)} status={st.report.status} provider={provider}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
