import os

import pytest

from app import config, gamedata, jsonstore, service


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(config.StartupConfigError):
        config.settings()


def test_s16_anthropic_without_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "")
    h = service.health()
    assert h.llm_configured is False and h.config_error == config.MISSING_KEY_ERROR
    with pytest.raises(service.ApiError) as e:
        from tests.samples import png_bytes
        service.battle_scout([png_bytes()])
    assert e.value.status == 503


def test_a01_health_never_returns_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_API_KEY", "sk-ant-" + "SECRET" * 5)
    monkeypatch.setenv("LLM_MODEL", "some-model")
    h = service.health()
    assert h.llm_configured and "SECRET" not in h.model_dump_json()
    assert "SECRET" not in repr(config.settings())


def test_data_dir_is_temp():
    assert "data" in str(config.settings().data_dir) and os.path.isabs(config.settings().data_dir)


def test_m08_atomic_write_failure_keeps_old(tmp_path, monkeypatch):
    p = tmp_path / "x.json"
    jsonstore.write_json(p, {"a": 1})

    class Boom:
        pass
    with pytest.raises(TypeError):
        jsonstore.write_json(p, {"bad": Boom()})
    assert jsonstore.read_json(p, None) == {"a": 1}
    assert [f.name for f in tmp_path.iterdir()] == ["x.json"]   # temp file cleaned up


def test_corrupt_json_returns_default(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{not json")
    assert jsonstore.read_json(p, []) == []


def test_gamedata_verified_flag(verified_gamedata):
    assert gamedata.info() == {"version": "fixture-1", "verified": True}


def test_gamedata_unverified_default():
    assert gamedata.info()["verified"] is False


def test_shipped_gamedata_is_flagged_unverified(monkeypatch):
    monkeypatch.delenv("GAME_DATA_DIR")
    assert gamedata.info()["verified"] is False
