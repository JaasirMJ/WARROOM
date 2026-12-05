"""HTTP adapter tests (A-01..A-14 over real HTTP). Require fastapi + httpx (backend/requirements.txt)."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from tests.samples import army_valid, base_clear, png_bytes  # noqa: E402


@pytest.fixture
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


def test_a01_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["llm_provider"] == "mock" and "key" not in r.text.lower()


def test_a02_a14_scout_and_image(client):
    r = client.post("/battle/scout", files={"file": ("../../x.png", png_bytes(), "image/png")})
    assert r.status_code == 200
    scan_id = r.json()["scan_id"]
    img = client.get(f"/scans/{scan_id}/image")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert client.get("/scans/nope/image").status_code == 404


def test_a03_pdf_rejected(client):
    r = client.post("/battle/scout", files={"file": ("a.png", b"%PDF-1.4 hello", "image/png")})
    assert r.status_code == 415 and "error" in r.json()


def test_a05_missing_army(client):
    r = client.post("/battle/analyze", json={"base_map": base_clear().model_dump()})
    assert r.status_code == 422 and r.json()["error"] == "Invalid request" and r.json()["details"]


def test_a06_analyze_and_poll(client):
    from app import service
    r = client.post("/battle/analyze", json={"base_map": base_clear().model_dump(),
                                             "army": army_valid().model_dump()})
    run_id = r.json()["run_id"]
    service.wait(run_id)
    body = client.get(f"/runs/{run_id}").json()
    assert body["state"] == "done" and body["report"]


def test_a07_unknown_run(client):
    r = client.get("/runs/missing")
    assert r.status_code == 404 and "error" in r.json()


def test_a08_cors(client):
    ok = client.options("/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    bad = client.options("/health", headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in bad.headers


def test_a09_internal_error(monkeypatch):
    from app import main, service

    def boom():
        raise RuntimeError("very secret stack detail")
    monkeypatch.setattr(service, "health", boom)
    with TestClient(main.app, raise_server_exceptions=False) as c:
        r = c.get("/health")
    assert r.status_code == 500 and r.json() == {"error": "Internal error"}


def test_a13_demo_traversal(client):
    assert client.get("/demo/..%2F..%2Fetc").status_code in (400, 404)
    assert client.get("/demo/BAD!").status_code == 400


def test_o09_malformed_override(client):
    assert client.post("/runs/x/override", json={"action": "reject_plan", "detail": {}}).status_code == 422
    assert client.post("/runs/x/override", json={"action": "rerun_critic", "detail": {"x": 1}}).status_code == 422


def test_video_scout_route(client):
    cv2 = pytest.importorskip("cv2")
    import os
    import tempfile

    import numpy as np
    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 120))
    for i in range(20):
        vw.write(np.full((120, 160, 3), i * 10, np.uint8))
    vw.release()
    data = open(path, "rb").read()
    os.unlink(path)
    r = client.post("/battle/scout-video", files={"file": ("clip.mp4", data, "video/mp4")})
    assert r.status_code == 200 and r.json()["scan_id"] and "frame_t_s" in r.json()
    bad = client.post("/battle/scout-video", files={"file": ("x.mp4", png_bytes(), "video/mp4")})
    assert bad.status_code == 415


def test_advise_route(client):
    from app import service
    r = client.post("/battle/analyze", json={"base_map": base_clear().model_dump(), "army": army_valid().model_dump()})
    run_id = r.json()["run_id"]
    service.wait(run_id)
    adv = client.post(f"/runs/{run_id}/advise")
    assert adv.status_code == 200 and adv.json()["strategies"] and "not simulated" in adv.json()["labels"]
    assert client.post("/runs/nope/advise").status_code == 404


def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]


def test_scans_route_lists_scan_history(client):
    from tests.samples import png_bytes
    up = client.post("/battle/scout", files={"file": ("base.png", png_bytes(), "image/png")})
    assert up.status_code == 200
    rows = client.get("/scans").json()
    assert rows[0]["scan_id"] == up.json()["scan_id"] and rows[0]["image_available"] is True
