"""Serve the built frontend (frontend/dist) from the API server, for a one-URL deployment (D-46).

The website and the API share paths such as /history and /rules (page vs JSON). A browser opening a page
sends `Accept: text/html`; the app's fetch() calls do not. So for GET/HEAD:
  * a path that is a real file in dist (/assets/*.js, /favicon.svg) -> that file, cached for a long time;
  * a request that accepts text/html (not /docs, /redoc, /openapi.json) -> index.html, the app's router takes over;
  * anything else -> the API, unchanged.
Pages get their own Content-Security-Policy: the API's `default-src 'none'` would block the app's own scripts.
"""
from __future__ import annotations

from pathlib import Path

from starlette.responses import FileResponse
from starlette.types import ASGIApp, Receive, Scope, Send

API_ONLY = ("/docs", "/redoc", "/openapi.json")
PAGE_HEADERS = {
    "Content-Security-Policy": ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data: blob:; connect-src 'self'; font-src 'self' data:; "
                                "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def dist_ready(dist: Path) -> bool:
    return (dist / "index.html").is_file()


class SpaMiddleware:
    def __init__(self, app: ASGIApp, dist: Path) -> None:
        self.app = app
        self.dist = dist.resolve()

    def _file(self, path: str) -> Path | None:
        if path in ("", "/"):
            return None
        target = (self.dist / path.lstrip("/")).resolve()
        # never serve outside dist (../ tricks) and never serve directories
        if self.dist not in target.parents or not target.is_file():
            return None
        return target

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD"):
            await self.app(scope, receive, send)
            return
        path: str = scope["path"]
        f = self._file(path)
        if f is not None:
            cache = "public, max-age=31536000, immutable" if path.startswith("/assets/") else "no-cache"
            await FileResponse(f, headers={**PAGE_HEADERS, "Cache-Control": cache})(scope, receive, send)
            return
        accept = dict(scope.get("headers") or []).get(b"accept", b"").decode("latin-1")
        if "text/html" in accept and not path.startswith(API_ONLY):
            await FileResponse(self.dist / "index.html", headers={**PAGE_HEADERS, "Cache-Control": "no-cache"})(
                scope, receive, send)
            return
        await self.app(scope, receive, send)
