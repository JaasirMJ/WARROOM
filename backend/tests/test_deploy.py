"""Deployment files (D-46): no secrets baked in, non-root container, mock by default, health check wired."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_dockerfile_builds_site_and_api_runs_as_non_root_in_mock_mode():
    df = (ROOT / "Dockerfile").read_text()
    assert "npm run build" in df and 'VITE_API_URL=""' in df          # website calls the API on the same origin
    assert "LLM_PROVIDER=mock" in df and "USER warroom" in df
    assert "${PORT}" in df and "/health" in df
    assert ".env" not in [line.split()[1] for line in df.splitlines() if line.startswith("COPY ") and len(line.split()) > 1]


def test_dockerignore_keeps_secrets_and_local_junk_out():
    ignored = (ROOT / ".dockerignore").read_text().splitlines()
    for entry in (".env", ".git", "**/node_modules", "**/.venv", "backend/data"):
        assert entry in ignored


def test_render_blueprint_has_no_secret_values():
    svc = yaml.safe_load((ROOT / "render.yaml").read_text())["services"][0]
    assert svc["runtime"] == "docker" and svc["healthCheckPath"] == "/health"
    env = {e["key"]: e for e in svc["envVars"]}
    assert env["LLM_PROVIDER"]["value"] == "mock"
    for secret in ("LLM_API_KEY", "COC_API_TOKEN"):
        assert env[secret] == {"key": secret, "sync": False}
