# WARROOM

Advisory AI command centre for Clash of Clans: **Battle Mode** (enemy base screenshot or screen recording -> annotated,
Critic-reviewed attack plan, plus checked suggestions for other strategies and troop sets) and **Village Mode** (upgrade schedule that respects war day).

> Unofficial fan project. Not affiliated with or endorsed by Supercell. "Clash of Clans" is a
> trademark of Supercell. Check Supercell's current fan content policy before publishing
> screenshots or assets. Advice only: WARROOM never taps, deploys troops or reads game memory.

[![CI](https://github.com/JaasirMJ/WARROOM_V1/actions/workflows/ci.yml/badge.svg)](https://github.com/JaasirMJ/WARROOM_V1/actions)

## Problem -> solution

The problem statement is shipped in [`docs/spec/`](docs/spec/) (build spec v2 and `WARROOM_RULES.md`).
Every use case, test case and rule in it is linked to the test that proves it in
[`docs/TRACEABILITY.md`](docs/TRACEABILITY.md), which `pytest` regenerates and checks on every run.

| The player's problem | What WARROOM does | Where | Proof |
|---|---|---|---|
| "How do I attack this base?" | Screenshot or screen recording -> Scout marks defenses -> Planner writes a timed, phased plan with an entry, funnel, threat responses and possible trap zones, drawn on the image | `agents/scout.py`, `agents/tactician.py`, `video.py`, Battle page | UC-B1, E-01, F-21 |
| "Is this plan even legal for my army?" | Verifier runs the HARD rules (army capacity, Clan Castle, heroes, deploy zones, timer, building ids); a plan that still fails is never shown | `validators/army.py`, `agents/verifier.py`, `grid.py` | V-01..V-16, R10.1-a..e, R12.2-a |
| "Will it actually work?" | Critic raises objections that must cite a rule or a past run; the Planner must fix or justify each one; up to 3 rounds | `agents/critic.py`, `pipeline.py` | CR-01..08, P-02, P-03, R12.2-b..d |
| "What else could I bring?" | Advisor suggests other strategies with the same army and alternative troop sets, each re-checked by the validator | `agents/advisor.py` | Advisor checks in `e2e/ui_core.py` |
| "When do I upgrade without hurting war?" | Deterministic schedule for builders, lab, Pet House and Blacksmith with war/CWL/raid windows, resource ledger and an independent reviewer | `village/planner.py`, `village/reviewer.py` | UC-V1..V10, VL-01..24 |
| "Can I trust it?" | Provenance on every field (model output is never `confirmed`), cost and budget caps, user rules as HARD rules, override log, memory of real outcomes, advisory only | `provenance.py`, `cost.py`, `rules.py`, `memory.py` | PV-01..05, CO-01..09, UR-01..06, M-01..08 |

Run it end to end in one command (mock by default; set a real provider in `.env` for live results):

```bash
cd backend
python scripts/run_scenarios.py                                    # writes docs/DEMO_RUN.md (labelled SIMULATED)
python scripts/run_scenarios.py --images my_bases/*.png --army my_army.json --village my_village.json
                                                                   # with LLM_PROVIDER=anthropic: docs/LIVE_RESULTS.md
```

## Judges' demo (one click)

Start both servers, open **http://localhost:5173/demo** and press **Start the demo**: WARROOM goes on autopilot
and operates the real app with a visible cursor (sign-in, army, base upload and Scout, live agents with Critic
revision, Ask box, human override with the cost guardrail, Advisor, live raid calls, callout view, War Room,
Village Mode, war score, dashboard), with voice narration.

**Voice battle coach** (Battle page, under the plan): start it when the in-game 3:00 clock starts and it speaks
every drop, spell and ability three seconds before it is due, on the game's countdown ("At 2:20: drop Rage spell
near Inferno Tower 1"). Exact times come from the verified plan. Talking points:
[`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

## Deploy

One container serves the website and the API on one URL. On Render: **New + → Blueprint → this repo** (free
plan, mock mode by default). Locally: `docker build -t warroom .` then `docker run -p 8000:8000 warroom`.
Details, limits and how to enable a real model safely: [`docs/DEPLOY.md`](docs/DEPLOY.md).

## How it is organised

1. **Sign in** with your player tag (or continue as a guest). WARROOM loads your Town Hall, heroes, equipment,
   levels, clan and its war / CWL / Raid Weekend schedule from the official Clash of Clans API (`COC_API_TOKEN`).
2. **Home dashboard:** your profile, Upgrade & Economy Planning (schedule, rule-based hints, alerts, last plan),
   your base layout (scan it: the API has no layouts), a War Room glimpse, battle history and scan history.
3. **Battle Mode** (Scout & Plan, War Room, Intel, History, Rules): Battle & Scouting Intelligence, Agent
   Teamwork & Guardrails, War Room Dashboard & Polish.
4. **Village Mode** (Upgrade Planner, Rules): Upgrade & Economy Planning.

## Status

| Part | State |
|---|---|
| Battle Mode: Scout (image and video), Planner, Verifier, Critic loop, Reviewer, advisor, budget, overrides | Built and tested (backend service layer, HTTP layer, browser) |
| Village Mode: builders, lab, pets, blacksmith, war/CWL/raid, ledger, magic items, reviewer | Built and tested |
| WARROOM_RULES.md (74 rules) | Implemented with ids; `GET /rules/catalog`, Rules page, `docs/TRACEABILITY.md` |
| M10 extras: memory line, History, rules editor, Ask box, callout view, live raid calls | Built and tested ("Review my defense" is covered by the layout checker, R8) |
| Live use with real bases | Needs your API key, CoC token and verified constants: `docs/LIVE_RUNBOOK.md`; record results with `run_scenarios.py` |
| Part B (YOLO detector training) | Not built: the spec schedules it after the MVP |

## Quality gates

| Check | Command |
|---|---|
| Backend tests + coverage (includes the traceability check) | `cd backend && pytest -q --cov=app` |
| Types / lint | `mypy` and `ruff check .` (in `backend/`), `npm run lint` and `npm run format:check` (in `frontend/`) |
| Frontend unit tests | `cd frontend && npm test` |
| End-to-end (browser + API) | see `e2e/README.md` |
| Requirement coverage | `python scripts/traceability.py --check` |
| Dependency audit | `pip-audit -r backend/requirements.txt`, `npm audit` |

Security notes: `SECURITY.md`. Accessibility: keyboard use of the map is described in the map's own label
(arrows move a crosshair, Enter places it).

## Setup (Python 3.11, Node 20)

```bash
cp .env.example .env            # mock mode by default: no API key needed
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt     # or requirements.txt for runtime only
pytest -q
uvicorn app.main:app --reload --port 8000
curl localhost:8000/health
```

Frontend (second terminal):

```bash
cd frontend
npm install            # then commit the generated package-lock.json (CI uses npm ci)
npm run dev            # http://localhost:5173
```

If PowerShell blocks scripts: `Set-ExecutionPolicy -Scope Process RemoteSigned`.
After the first install, pin versions: `pip freeze > requirements.txt`.

Enable the secrets pre-commit hook once per clone: `git config core.hooksPath .githooks`.

## Modes

- **Mock** (`LLM_PROVIDER=mock`): runs fully offline. All Scout output is `source="simulated"`;
  the mock Tactician deliberately leaves one threat without a response so the Critic forces exactly
  one visible revision.
- **Real** (`LLM_PROVIDER=anthropic`): set `LLM_API_KEY` and a vision-capable `LLM_MODEL`.
  If either is missing the app still starts, `/health` shows `llm_configured=false` with a
  `config_error`, Village mode works, and LLM endpoints return 503.

## Cost and budget

Set `COST_PER_MTOK_IN/OUT` from your provider's pricing page. Every call is pre-flighted against its
worst case (input estimate + `LLM_MAX_TOKENS` output); a call that might exceed `MAX_RUN_BUDGET_USD`
or `MAX_LLM_CALLS_PER_RUN` is never sent, and the run returns `budget_exceeded` until you confirm
(`budget_override`, which doubles the caps and keeps spend so far). Actual spend can exceed the
budget only if the input estimate was too low. The battle cost includes the Scout call.

## Honesty rules

- Model output is never `confirmed`; only a human edit is (`source="manual"`, server-enforced).
- Hidden traps are shown only as "possible trap zones (uncertain)".
- Shipped game data is an **unverified template**: every approval is labeled
  `provisional: unverified game data` until the team verifies `backend/game_data/*.json`.
- Runs and scans live in memory and are **lost on backend restart**. Do not restart mid-demo.

## Demo fallback

```bash
cd backend && python scripts/make_demo_cache.py <name>     # name: ^[a-z0-9_-]{1,40}$
```
Served at `GET /demo/<name>` with `"cached": true`. A cache made in mock mode is labeled simulated.
`backend/demo_cache/mock_demo_01.json` is a simulated example.

## GitHub (human steps)

1. Create an empty repo, e.g. `gh repo create WARROOM --private --source=. --remote=origin`.
2. `git push -u origin main`; add teammates as collaborators.
3. Protect `main`: require PRs and the `backend`, `frontend`, `secrets` checks; block force pushes.
4. Never commit keys. If one leaks: revoke it at the provider first, then clean history.

## VS Code

Open the repo root (`code .`), run **Python: Select Interpreter** -> `backend/.venv`.
**Terminal > Run Task > dev: all** starts both servers; the Testing sidebar runs the backend tests.

## Limitations

Hidden traps are never detected; detection accuracy is only what `docs/SCOUT_ACCURACY.md` measures;
deterministic checks prove plan structure and rule compliance, not tactical soundness (troop pathing is not
simulated); game numbers are an unverified template until your team checks them; Builder Base and Clan
Capital attacks are not modelled.

## Future work

YOLO detector (Part B), multi-frame video stitching, troop pathing simulation, Discord/Telegram alerts,
base monitoring.

See `docs/ARCHITECTURE.md`, `docs/API_CONTRACTS.md`, `docs/DECISIONS.md`, `docs/TRACEABILITY.md`.
