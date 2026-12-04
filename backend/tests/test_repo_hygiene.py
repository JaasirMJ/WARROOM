import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check_secrets", ROOT / "scripts" / "check_secrets.py")
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)

FAKE_KEY = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0KLMNOP"


def test_g01_planted_key_detected_value_not_printed():
    findings = cs.scan_text(f"x = '{FAKE_KEY}'\n", "app.py")
    assert findings and "app.py:1" in findings[0]
    assert FAKE_KEY not in " ".join(findings)
    generic = cs.scan_text("API_KEY" + "=" + "abcdefghijklmnop" + "qrstuvwxyz123456", "c.py")
    assert generic and "abcdefghijklmnop" not in generic[0]


def test_g02_env_example_not_flagged():
    text = (ROOT / ".env.example").read_text()
    assert cs.scan_text(text, ".env.example") == []
    assert cs.check_path(".env.example") == []


def test_g03_forbidden_paths():
    # Spec: SEC-07
    assert cs.check_path(".env")
    assert cs.check_path("backend/models/scout.pt")
    assert cs.check_path("clips/raid.mp4")
    assert cs.check_path("backend/demo_cache/images/run1.png")
    assert not cs.check_path("frontend/src/App.tsx")


def test_g03_script_fails_on_tracked_env(tmp_path):
    repo = tmp_path / "r"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "check_secrets.py").write_text((ROOT / "scripts" / "check_secrets.py").read_text())
    (repo / ".env").write_text("LLM_API_KEY=x\n")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-f", "."], cwd=repo, check=True)
    r = subprocess.run([sys.executable, "scripts/check_secrets.py"], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 1 and "tracked .env" in r.stdout


def test_g04_ci_yaml():
    # Spec: UC-X6 (CI runs on pull requests; branch protection itself is a human step on GitHub)
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    assert {"backend", "frontend", "secrets"} <= set(ci["jobs"])


def test_g05_vscode_json():
    for f in (ROOT / ".vscode").glob("*.json"):
        json.loads(f.read_text())


def test_g06_pre_commit_hook_runs_secret_check():
    hook = ROOT / ".githooks" / "pre-commit"
    assert "check_secrets.py" in hook.read_text()
    if sys.platform != "win32":
        assert hook.stat().st_mode & 0o111
        return
    # Windows files have no execute bit. What matters is the mode git stores, because CI checks out on Linux.
    r = subprocess.run(["git", "ls-files", "-s", ".githooks/pre-commit"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0 or not r.stdout.strip():
        pytest.skip("not committed yet; after `git add` run: git update-index --chmod=+x .githooks/pre-commit")
    assert r.stdout.startswith("100755"), "run: git update-index --chmod=+x .githooks/pre-commit"


def test_toolchain_pins():
    assert (ROOT / ".python-version").read_text().strip() == "3.11"
    assert (ROOT / ".nvmrc").read_text().strip() == "20"
