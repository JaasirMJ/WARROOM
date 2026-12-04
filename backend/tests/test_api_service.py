"""API-level checks through the framework-free service layer.
HTTP-only behaviors (CORS, exception-handler JSON shape) need FastAPI installed; see test_main_http.py."""
import json

import pytest

from app import config, service


def test_a12_demo_cache(tmp_path, monkeypatch):
    # Spec: UC-B16, E-09 (cached fallback served and labelled cached)
    root = config.BACKEND_DIR / "demo_cache"
    p = root / "pytest_tmp_demo.json"
    p.write_text(json.dumps({"report": {"status": "approved"}, "provider": "mock"}))
    try:
        assert service.demo("pytest_tmp_demo")["cached"] is True
    finally:
        p.unlink()
    with pytest.raises(service.ApiError) as e:
        service.demo("does_not_exist")
    assert e.value.status == 404


@pytest.mark.parametrize("name", ["../../etc", "..%2F..%2Fetc", "UPPER", "a/b", "", "x" * 41, "a.json"])
def test_a13_sec04_demo_name_rejected(name):
    with pytest.raises(service.ApiError) as e:
        service.demo(name)
    assert e.value.status == 400


def test_sec06_no_automation_code():
    # Spec: UC-X5
    """No code path taps, swipes, injects input or reads game memory."""
    banned = ("pyautogui", "adb ", "uiautomator", "ReadProcessMemory", "ptrace", "pynput", "frida", "/dev/mem")
    for f in (config.BACKEND_DIR / "app").rglob("*.py"):
        text = f.read_text()
        for b in banned:
            assert b not in text, f"{b} in {f}"
