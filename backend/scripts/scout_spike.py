"""Scout accuracy spike (spec 8.14, R14).

python scripts/scout_spike.py <images_dir> [ground_truth.json] [--dump predictions.json] [--mode llm|yolo|hybrid]

Count ground truth   {"file.png": {"inferno_tower": 2}}          -> count table only
Positioned ground truth {"file.png": [{"type", "x", "y"}]}        -> count table + localization table
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.constants import KEY_TYPES, THREAT_TYPES  # noqa: E402

MATCH_DIST = 0.05
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def match(gt: list[dict], pred: list[dict], thresh: float = MATCH_DIST) -> dict[str, Counter]:
    """Greedy match by type and center distance. Returns per-type tp/fp/fn counters."""
    tp, fp, fn = Counter(), Counter(), Counter()
    for t in {g["type"] for g in gt} | {p["type"] for p in pred}:
        gs = [g for g in gt if g["type"] == t]
        ps = sorted([p for p in pred if p["type"] == t], key=lambda p: -p.get("confidence", 0))
        used: set[int] = set()
        for p in ps:
            best, best_d = None, thresh
            for i, g in enumerate(gs):
                if i in used:
                    continue
                d = math.dist((p["x"], p["y"]), (g["x"], g["y"]))
                if d <= best_d:
                    best, best_d = i, d
            if best is None:
                fp[t] += 1
            else:
                used.add(best)
                tp[t] += 1
        fn[t] += len(gs) - len(used)
    return {"tp": tp, "fp": fp, "fn": fn}


def localization_table(gt_all: dict, pred_all: dict, thresh: float = MATCH_DIST) -> dict:
    tot = {"tp": Counter(), "fp": Counter(), "fn": Counter()}
    for f, gt in gt_all.items():
        m = match(gt, pred_all.get(f, []), thresh)
        for k in tot:
            tot[k].update(m[k])
    rows = {}
    for t in KEY_TYPES:
        tp, fp, fn = tot["tp"][t], tot["fp"][t], tot["fn"][t]
        rows[t] = {"precision": tp / (tp + fp) if tp + fp else None,
                   "recall": tp / (tp + fn) if tp + fn else None, "tp": tp, "fp": fp, "fn": fn}
    def recall(types):
        tp = sum(tot["tp"][t] for t in types)
        fn = sum(tot["fn"][t] for t in types)
        return tp / (tp + fn) if tp + fn else None
    return {"per_type": rows, "overall_recall": recall(KEY_TYPES), "threat_recall": recall(THREAT_TYPES),
            "false_positives": sum(tot["fp"].values())}


def count_accuracy(gt_counts: dict, pred_all: dict) -> dict:
    rows = {}
    for t in KEY_TYPES:
        exact = total = 0
        abs_err = 0
        for f, counts in gt_counts.items():
            pc = sum(1 for p in pred_all.get(f, []) if p["type"] == t)
            gc = counts.get(t, 0)
            total += 1
            exact += int(pc == gc)
            abs_err += abs(pc - gc)
        rows[t] = {"exact_match_rate": exact / total if total else None, "mean_abs_error": abs_err / total if total else None}
    return rows


def gt_to_counts(gt: dict) -> dict:
    out = {}
    for f, v in gt.items():
        out[f] = dict(Counter(g["type"] for g in v)) if isinstance(v, list) else v
    return out


def _fmt(v):
    return "-" if v is None else f"{v:.2f}"


def render(results: dict) -> str:
    lines = [f"# Scout accuracy ({results['label']})", "",
             f"- images: {results['n_images']}  - ground truth: {results['gt_kind']}  - provider: {results['provider']}"
             f"  - split: {results['split']}  - generated: {results['generated']}", ""]
    if results.get("counts"):
        lines += ["## Count accuracy (does not measure localization)", "",
                  "| type | exact-match rate | mean abs error |", "|---|---|---|"]
        lines += [f"| {t} | {_fmt(r['exact_match_rate'])} | {_fmt(r['mean_abs_error'])} |"
                  for t, r in results["counts"].items()]
    if results.get("localization"):
        loc = results["localization"]
        lines += ["", f"## Localization (center distance <= {MATCH_DIST})", "",
                  "| type | precision | recall | TP | FP | FN |", "|---|---|---|---|---|---|"]
        lines += [f"| {t} | {_fmt(r['precision'])} | {_fmt(r['recall'])} | {r['tp']} | {r['fp']} | {r['fn']} |"
                  for t, r in loc["per_type"].items()]
        lines += ["", f"Overall recall: {_fmt(loc['overall_recall'])}; threat-class recall: "
                  f"{_fmt(loc['threat_recall'])}; false positives: {loc['false_positives']}"]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("images_dir")
    ap.add_argument("ground_truth", nargs="?")
    ap.add_argument("--dump")
    ap.add_argument("--mode", choices=["llm", "yolo", "hybrid"])
    ap.add_argument("--split", default="unspecified")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "docs" / "SCOUT_ACCURACY.md"))
    a = ap.parse_args(argv)
    if a.mode:
        os.environ["SCOUT_MODE"] = a.mode
    from app import config
    from app.agents import scout
    from app.cost import CostTracker
    from app.images import ImageError, process_bytes

    provider = config.settings().llm_provider
    files = sorted(p for p in Path(a.images_dir).iterdir() if p.suffix.lower() in IMAGE_EXT)
    preds: dict[str, list] = {}
    print(f"{'file':30} {'ok':3} " + " ".join(f"{t[:6]:>6}" for t in KEY_TYPES) + "  est/unk/conf")
    for f in files:
        try:
            img = process_bytes(f.read_bytes())
            base = scout.run(img.png_bytes, "image/png", CostTracker(max_calls=4))
        except (ImageError, Exception) as exc:   # report and continue
            print(f"{f.name:30} ERROR {exc.__class__.__name__}: {exc}")
            continue
        preds[f.name] = [{"type": d.type, "x": d.x, "y": d.y, "confidence": d.confidence} for d in base.detections]
        c = Counter(d.type for d in base.detections)
        st = Counter(d.status for d in base.detections)
        assert all(d.source and d.status and d.confidence is not None for d in base.detections)
        print(f"{f.name:30} {'Y' if base.image_ok else 'N':3} " + " ".join(f"{c[t]:>6}" for t in KEY_TYPES)
              + f"  {st['estimated']}/{st['unknown']}/{st['confirmed']}")
    if a.dump:
        Path(a.dump).write_text(json.dumps(preds, indent=2))
    results = {"label": "SIMULATED (mock provider)" if provider == "mock" else "measured",
               "provider": provider, "n_images": len(preds), "split": a.split,
               "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "gt_kind": "none"}
    if a.ground_truth:
        gt = json.loads(Path(a.ground_truth).read_text())
        positioned = any(isinstance(v, list) for v in gt.values())
        results["gt_kind"] = "positioned" if positioned else "counts"
        results["counts"] = count_accuracy(gt_to_counts(gt), preds)
        if positioned:
            results["localization"] = localization_table(gt, preds)
        report = render(results)
        print(report)
        Path(a.out).write_text(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
