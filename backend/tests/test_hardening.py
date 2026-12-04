"""Security hardening: log caps, event caps, video decode deadline and frame-size cap."""
import pytest

from app import config, events, jsonstore, overrides, service

cv2 = pytest.importorskip("cv2")
from tests.test_video_advisor import make_video  # noqa: E402


def test_override_log_is_capped(monkeypatch):
    monkeypatch.setenv("MAX_LOG_ENTRIES", "3")
    for i in range(5):
        overrides.log_override("lock_builder", {"builder": f"B{i}", "locked": True})
    recs = overrides.list_overrides()
    assert [r.detail["builder"] for r in recs] == ["B2", "B3", "B4"]


def test_append_json_list_keeps_newest(tmp_path):
    p = tmp_path / "x.json"
    for i in range(6):
        jsonstore.append_json_list(p, i, max_items=4)
    assert jsonstore.read_json(p, None) == [2, 3, 4, 5]


def test_events_per_run_are_capped(monkeypatch):
    monkeypatch.setenv("MAX_EVENTS_PER_RUN", "5")
    for i in range(8):
        events.emit("r1", "intake", "info", f"e{i}")
    assert [e.summary for e in events.get_events("r1")] == ["e3", "e4", "e5", "e6", "e7"]


def test_video_decode_deadline(monkeypatch):
    monkeypatch.setenv("VIDEO_DECODE_TIMEOUT_S", "0")
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video([make_video()])
    assert e.value.status == 422 and "longer than" in e.value.message


def test_video_frame_pixel_cap(monkeypatch):
    monkeypatch.setenv("MAX_IMAGE_PIXELS", "1000")
    with pytest.raises(service.ApiError) as e:
        service.battle_scout_video([make_video()])
    assert e.value.status == 413 and "dimensions" in e.value.message


def test_video_upload_streamed_not_buffered(monkeypatch):
    """The size check stops reading as soon as the limit is passed."""
    monkeypatch.setenv("MAX_VIDEO_MB", "1")
    read = {"n": 0}

    def body():
        for _ in range(50):
            read["n"] += 1
            yield b"\x00" * (1024 * 1024)
    with pytest.raises(service.ApiError):
        service.battle_scout_video(body())
    assert read["n"] == 2
    assert config.settings().max_video_mb == 1
