# Security notes

WARROOM is a **local, single-user tool**. The API has no authentication; run it on `127.0.0.1` (uvicorn's default)
and do not expose port 8000 to a network. CORS allows only `FRONTEND_ORIGIN`.

| Area | Protection |
|---|---|
| Secrets | `.env` is gitignored; `scripts/check_secrets.py` runs in CI and the pre-commit hook; the API key is never logged or returned (`/health` shows the model name only). |
| Image uploads | Size limit checked while streaming (never read whole past the limit), format detected from file content (not name/MIME), decompression-bomb pixel cap, truncated/corrupt files rejected, EXIF stripped by re-encoding. |
| Video uploads | Streamed straight to a temp file with a size limit, container signature check, frame-size cap, duration cap, frame-count cap and a decode deadline (`VIDEO_DECODE_TIMEOUT_S`); the temp file is always deleted. |
| Paths | Client filenames are never used as paths; demo names must match `^[a-z0-9_-]{1,40}$` and stay inside `demo_cache/`. |
| LLM output | Forced tool use + Pydantic validation; deterministic gates (Verifier, Critic rules, Reviewer) decide approval, so injected text in an image cannot approve a plan. |
| Errors | Unexpected exceptions return `{"error": "Internal error"}`; stack traces stay in the server log. |
| HTTP headers | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, a restrictive CSP on API responses. |
| Resource use | Bounded run executor (429 when full), per-run LLM budget and call cap, capped JSON logs (`MAX_LOG_ENTRIES`) and in-memory events (`MAX_EVENTS_PER_RUN`). |
| Dependencies | Major versions bounded in `backend/requirements.txt`; CI runs `pip-audit` and `npm audit`. Run `pip freeze > requirements.lock` and commit `package-lock.json` for exact reproducibility. |
| Game safety | Advisory only: no input automation, no memory reading, no screen capture. |

Report a problem by opening a private issue to the team.

## Public deployment

The deployed site has no login. Keep `LLM_PROVIDER=mock` for a public link, or follow `docs/DEPLOY.md`
(per-run budget caps plus a provider spending limit) before adding a real key. Secrets are set in the host's
dashboard only; the image never contains `.env`.
