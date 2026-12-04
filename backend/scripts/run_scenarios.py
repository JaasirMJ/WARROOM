"""Run WARROOM end to end on real inputs and write the evidence to a report.

Battle: every image or screen recording you pass (or a plain placeholder image in mock mode) goes through
Scout -> Tactician -> Verifier -> Critic -> Reviewer with the army file. Village: every village scenario file.

    python scripts/run_scenarios.py                                   # mock provider, shipped scenarios
    python scripts/run_scenarios.py --images ~/bases/*.png --army my_army.json --village my_village.json

The provider comes from .env (LLM_PROVIDER, LLM_API_KEY, LLM_MODEL). With LLM_PROVIDER=mock every battle
result is SIMULATED and the report says so on its first line. Images are never copied into the report.
Default output: docs/DEMO_RUN.md (mock) or docs/LIVE_RESULTS.md (any real provider).
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, gamedata, service  # noqa: E402  (path set above)
from app.errors import ApiError  # noqa: E402
from app.schemas import AnalyzeRequest, ArmyInput, VillageInput  # noqa: E402

SCENARIOS = config.REPO_ROOT / "config" / "scenarios"
VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}


def load_scenario(path: Path) -> tuple[str, str, dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if "input" in raw:                       # shipped scenario format: {"name", "description", "input"}
        return raw.get("name", path.stem), raw.get("description", ""), raw["input"]
    return path.stem, "", raw                # a bare ArmyInput / VillageInput JSON file


def placeholder_png() -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (900, 600), (90, 130, 60)).save(buf, format="PNG")
    return buf.getvalue()


def run_battle(label: str, data: bytes, is_video: bool, army: ArmyInput, mode: str) -> list[str]:
    try:
        scan = service.battle_scout_video([data]) if is_video else service.battle_scout([data])
    except ApiError as exc:
        return [f"### Battle: {label}", "", f"- Scout refused the file ({exc.status}): {exc.message}", ""]
    base = scan.base_map
    out = [f"### Battle: {label}", "",
           f"- Scout: {len(base.detections)} detections, image_ok={base.image_ok}, scout_mode={base.scout_mode}"
           + (f", sharpest frame at {getattr(scan, 'frame_t_s', 0.0):.1f}s" if is_video else ""),
           f"- Detection sources: {sorted({d.source for d in base.detections}) or '-'}; "
           f"statuses: {sorted({d.status for d in base.detections}) or '-'}"]
    run_id = service.battle_analyze(AnalyzeRequest(scan_id=scan.scan_id, base_map=base, army=army, mode=mode)).run_id
    service.wait(run_id, timeout=600)
    st = service.run_status(run_id)
    if st.state != "done" or st.report is None:
        return out + [f"- Run ended in state `{st.state}`: {st.error}", ""]
    r = st.report
    events = service.run_events(run_id)
    revisions = sum(1 for e in events if e.agent == "critic" and e.status == "revision_requested")
    out += [f"- **Status: {r.status}**; labels: {', '.join(r.labels)}; confidence {r.confidence:.2f}",
            f"- Agent trail: {' > '.join(f'{e.agent}:{e.status}' for e in events)}",
            f"- Critic revisions: {revisions}; objections: {len(r.objections)}"]
    if r.verifier is not None:
        failed = [f"{c.rule_id} ({c.detail})" for c in r.verifier.checks if c.status == "fail"]
        out.append(f"- Verifier: {len(r.verifier.checks)} HARD checks, failed: {', '.join(failed) or 'none'}")
    if r.plan:
        p = r.plan
        out += [f"- Plan: {p.summary}", f"  - Entry: {p.entry.label}; funnel: {p.funnel}",
                f"  - Threats answered: {', '.join(t.detection_id for t in p.threat_responses) or 'none'}",
                f"  - Steps: {' | '.join(f'{s.order}. {s.action}' for s in sorted(p.deployment, key=lambda s: s.order))}"]
    elif r.missing_info:
        out.append(f"- Needs info: {' '.join(r.missing_info)}")
    if r.risks:
        out.append(f"- Risks: {'; '.join(r.risks[:4])}")
    c = r.cost
    out += [f"- Cost: {c.calls} LLM calls, {c.input_tokens + c.output_tokens} tokens, ${c.usd:.4f}"
            f" (includes scout: {c.includes_scout})", ""]
    return out


def run_village(label: str, desc: str, v: VillageInput) -> list[str]:
    res = service.village_plan(v)
    p, rv = res.plan, res.review
    out = [f"### Village: {label}", ""] + ([f"_{desc}_", ""] if desc else [])
    out += [f"- Reviewer: {'approved' if rv.approved else 'REJECTED'}" + (f" ({'; '.join(rv.problems)})" if rv.problems else "")]
    for s in p.schedule:
        out.append(f"  - {s.candidate_id} on {s.slot}: minute {s.start_minute} -> {s.finish_minute}")
    for s in p.skipped:
        out.append(f"  - skipped {s.candidate_id}: `{s.reason_code}` {s.reason}")
    if p.warnings:
        out.append(f"- Warnings: {'; '.join(p.warnings)}")
    return out + [""]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run battle and village scenarios and write a markdown report.")
    ap.add_argument("--images", nargs="*", default=[], help="enemy base screenshots or screen recordings")
    ap.add_argument("--army", type=Path, default=SCENARIOS / "army_th10_air.json")
    ap.add_argument("--mode", default="war", help="battle mode (war, cwl, farming, ranked, ...)")
    ap.add_argument("--village", nargs="*", type=Path, default=sorted(SCENARIOS.glob("village_*.json")))
    ap.add_argument("--out", type=Path, help="report path (default docs/DEMO_RUN.md or docs/LIVE_RESULTS.md)")
    a = ap.parse_args(argv)

    s = config.settings()
    simulated = s.llm_provider == "mock"
    out_path = a.out or config.REPO_ROOT / "docs" / ("DEMO_RUN.md" if simulated else "LIVE_RESULTS.md")
    _, _, army_raw = load_scenario(a.army)
    army = ArmyInput.model_validate(army_raw)
    verified = gamedata.info()["verified"]
    lines = ["# WARROOM scenario run", "",
             ("> **SIMULATED (mock provider).** Battle outputs below come from canned mock responses and prove the "
              "pipeline, not real-game accuracy. Run with `LLM_PROVIDER=anthropic` and your own screenshots for live results.")
             if simulated else f"> Live run with provider `{s.llm_provider}`, model `{s.llm_model}`. Advice only; not a win guarantee.",
             "",
             f"- Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')} by `backend/scripts/run_scenarios.py`",
             f"- Game data verified: {verified}" + ("" if verified else " (every approval is labelled provisional)"),
             f"- Army: `{a.army.name}`, mode `{a.mode}`", "", "## Battle", ""]
    inputs: list[tuple[str, bytes, bool]] = [(Path(p).name, Path(p).read_bytes(), Path(p).suffix.lower() in VIDEO_SUFFIXES)
                                           for p in a.images]
    if not inputs:
        if not simulated:
            print("Live mode needs --images with real enemy base screenshots or recordings.")
            return 2
        inputs = [("placeholder image (mock)", placeholder_png(), False)]
    try:
        for label, data, is_video in inputs:
            lines += run_battle(label, data, is_video, army, a.mode)
        lines += ["## Village", ""]
        for path in a.village:
            label, desc, raw = load_scenario(path)
            lines += run_village(label, desc, VillageInput.model_validate(raw))
    finally:
        service.shutdown_executor()
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({'simulated' if simulated else s.llm_provider})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
