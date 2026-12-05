# End-to-end tests

Browser tests drive the real UI with Playwright against a **mock-mode** backend (no API key, deterministic).

```bash
pip install -r backend/requirements-dev.txt && python -m playwright install chromium
cd backend && LLM_PROVIDER=mock MAX_LLM_CALLS_PER_RUN=20 DATA_DIR=$(mktemp -d) uvicorn app.main:app --port 8000 &
cd frontend && npm run build && npx vite preview --port 5173 &
cd e2e
python api_smoke.py      # 28 HTTP checks against E2E_API_URL (default http://localhost:8000)
python ui_rules.py       # WARROOM_RULES features (needs a fresh DATA_DIR: memory checks expect no earlier runs)
python ui_keyboard.py    # keyboard-only use; restart the backend with MAX_LLM_CALLS_PER_RUN=4 for the dialog part
python ui_demo.py       # the judges' demo: the autopilot drives the real app end to end
```

Set `E2E_UI_URL` / `E2E_API_URL` if the servers run elsewhere. Screenshots go to `E2E_SHOTS` (default `e2e-screenshots/`).
The accessibility audit (`a11y_audit.py`) is a lightweight in-page check, not a full WCAG audit;
colour contrast is covered by `frontend/src/lib/contrast.test.ts`.

Why `MAX_LLM_CALLS_PER_RUN=20`: once memory holds a failed past run, later runs on similar bases take an extra
Critic round (the past-run objection) and can reach the default cap of 10 — that budget stop is correct behaviour,
but the UI suites assume calls are left. The keyboard suite deliberately uses a cap of 4 to open the budget dialog.

Every check is named after the spec ID it proves (for example `F-09 cost incl. scout`), so
`scripts/traceability.py` can link it in `docs/TRACEABILITY.md`. `checks.py` holds the shared helpers:
`check(name, condition)` and `check_ui(name, lambda: expect(...))`, which runs the Playwright assertion
inside the check so a timed-out expectation is recorded as FAIL rather than passed.
