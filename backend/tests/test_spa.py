"""One-URL deployment (D-46): pages and assets from frontend/dist, everything else to the API."""
import asyncio

from app.spa import SpaMiddleware, dist_ready


async def _api(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": b'{"api": true}'})


def call(app, path, method="GET", accept="*/*"):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(msg):
        sent.append(msg)

    scope = {"type": "http", "method": method, "path": path, "headers": [(b"accept", accept.encode())],
             "query_string": b"", "http_version": "1.1", "scheme": "http", "server": ("x", 80), "root_path": ""}
    asyncio.run(app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], {k.decode(): v.decode() for k, v in start["headers"]}, body


def _dist(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>app</html>")
    (tmp_path / "assets" / "main.js").write_text("console.log(1)")
    (tmp_path.parent / "secret.txt").write_text("no")
    return tmp_path


def test_pages_assets_and_api_share_paths_correctly(tmp_path):
    dist = _dist(tmp_path)
    assert dist_ready(dist) and not dist_ready(tmp_path / "missing")
    app = SpaMiddleware(_api, dist)
    # a browser opening /history gets the app; the app's fetch to /history gets JSON
    st, h, body = call(app, "/history", accept="text/html,application/xhtml+xml")
    assert st == 200 and body == b"<html>app</html>" and "script-src 'self'" in h["content-security-policy"]
    assert call(app, "/history")[2] == b'{"api": true}'
    st, h, body = call(app, "/assets/main.js")
    assert body == b"console.log(1)" and "immutable" in h["cache-control"]
    # API docs stay the API's, writes always go to the API
    assert call(app, "/docs", accept="text/html")[2] == b'{"api": true}'
    assert call(app, "/battle/analyze", method="POST", accept="text/html")[2] == b'{"api": true}'


def test_paths_outside_dist_are_never_served(tmp_path):
    app = SpaMiddleware(_api, _dist(tmp_path))
    assert call(app, "/../secret.txt")[2] == b'{"api": true}'
    assert call(app, "/assets")[2] == b'{"api": true}'          # a directory, not a file
