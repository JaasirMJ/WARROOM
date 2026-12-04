import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import scout_spike  # noqa: E402

from tests.samples import png_bytes  # noqa: E402


def test_s12_positioned_matching():
    gt = {"a.png": [{"type": "inferno_tower", "x": .4, "y": .5}, {"type": "air_defense", "x": .1, "y": .1}]}
    pred = {"a.png": [{"type": "inferno_tower", "x": .42, "y": .5, "confidence": .9},
                      {"type": "inferno_tower", "x": .9, "y": .9, "confidence": .5}]}
    loc = scout_spike.localization_table(gt, pred)
    it = loc["per_type"]["inferno_tower"]
    assert (it["tp"], it["fp"], it["fn"]) == (1, 1, 0) and it["precision"] == .5 and it["recall"] == 1
    assert loc["per_type"]["air_defense"]["recall"] == 0 and loc["threat_recall"] == .5


def test_perfect_predictions_score_one():
    gt = {"a.png": [{"type": "x_bow", "x": .3, "y": .3}]}
    loc = scout_spike.localization_table(gt, {"a.png": [dict(gt["a.png"][0], confidence=1)]})
    assert loc["overall_recall"] == 1 and loc["false_positives"] == 0


def test_spike_cli_mock_count_and_positioned(tmp_path, capsys):
    imgs = tmp_path / "imgs"
    imgs.mkdir()
    (imgs / "th10_base01.png").write_bytes(png_bytes())
    gt_c = tmp_path / "gt_counts.json"
    gt_c.write_text(json.dumps({"th10_base01.png": {"inferno_tower": 2}}))
    out = tmp_path / "acc.md"
    assert scout_spike.main([str(imgs), str(gt_c), "--out", str(out), "--dump", str(tmp_path / "p.json")]) == 0
    text = out.read_text()
    assert "Count accuracy (does not measure localization)" in text and "Localization" not in text
    assert "SIMULATED" in text
    gt_p = tmp_path / "gt_pos.json"
    gt_p.write_text(json.dumps({"th10_base01.png": [{"type": "inferno_tower", "x": .4, "y": .5}]}))
    scout_spike.main([str(imgs), str(gt_p), "--out", str(out)])
    text = out.read_text()
    assert "Count accuracy" in text and "## Localization" in text
    assert json.loads((tmp_path / "p.json").read_text())["th10_base01.png"]


def test_run_scenarios_mock_report_is_labelled_simulated_and_covers_battle_and_village(tmp_path):
    import run_scenarios
    out = tmp_path / "run.md"
    from tests.samples import army_valid
    img = tmp_path / "base.png"
    img.write_bytes(png_bytes(320, 240))
    army = tmp_path / "army.json"             # fixture troop names (tests never use the shipped game data)
    army.write_text(army_valid().model_dump_json())
    assert run_scenarios.main(["--images", str(img), "--army", str(army), "--out", str(out)]) == 0
    text = out.read_text()
    assert text.splitlines()[2].startswith("> **SIMULATED (mock provider).**")
    assert "### Battle: base.png" in text and "**Status: approved**" in text and "includes scout: True" in text
    assert "skipped queen1: `user_rule`" in text and "`insufficient_resources`" in text   # VS-B and VS-C
    assert "provisional" in text


def test_run_scenarios_live_mode_requires_real_images(monkeypatch, tmp_path):
    import run_scenarios
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "k" * 8)
    monkeypatch.setenv("LLM_MODEL", "some-model")
    assert run_scenarios.main(["--out", str(tmp_path / "x.md")]) == 2
    assert not (tmp_path / "x.md").exists()
