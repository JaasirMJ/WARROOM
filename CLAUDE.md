# CLAUDE.md (persistent rules: spec v2 Sections 0, 1, 2)

## 0. How to work (read first)

1. Build in the order in Section 14. After each milestone: run its verification commands, show the actual output, commit, then continue.
2. Do not ask questions unless truly blocked. If a detail is missing, choose the simplest option consistent with this spec and record it in `docs/DECISIONS.md`.
3. **Never invent game data.** Troop sizes, costs and durations come from `backend/game_data/*.json` or user input. Tests use `backend/tests/fixtures/`. The shipped game data is a small template flagged `"verified": false`. While any game data file is unverified, the UI shows a visible warning and every approval is labeled provisional (Section 8.7).
4. Never claim something works unless you ran it. If a test fails, fix it or report it plainly.
5. No dependencies beyond those listed in Section 4 without a reason recorded in `docs/DECISIONS.md`.
6. Never commit secrets, API keys, raw screenshots or videos, datasets, or model weights. Commit locally; push only if a GitHub remote is already configured (Section 5).
7. Create `CLAUDE.md` at the repo root in M0 containing Sections 0, 1 and 2 of this file so the rules persist.
8. Cut order if time runs short: M10 (P2 features, then memory and history, then the rules-editor page). **Never cut:** validator, Critic rules, Reviewer rules, rule enforcement in code, cost display, budget stop and confirm, overrides, tests, honesty labels.
9. Part B (training) must not break Part A. The app must run with `SCOUT_MODE=llm` (default) and in mock mode without any training dependency installed.
10. Claude cannot label images. Humans label datasets. Claude writes the scripts, tests them on synthetic data, and documents the workflow.
11. Never download third-party videos or screenshots (for example from YouTube) for training. Use only the team's own captures.

**Only the human can provide (do not fake):** the LLM API key and model name, real screenshots and recordings with labels, verified game data (including Clan Castle capacities for the demo account), GitHub account and repo creation, GitHub branch protection settings, and the official judging-criteria check. Everything must run end to end in **mock mode** without these (Section 12).

---

## 1. Product rules (non-negotiable)

1. Advisory only. The tool never taps, swipes, deploys troops, automates input or reads game memory. No code path may do so.
2. Every detection carries `confidence`, `status` and `source`. Status meanings:
   - `confirmed`: verified by a human (manual add or edit) and nothing else;
   - `estimated`: produced by a model (LLM, YOLO, hybrid or mock);
   - `unknown`: a model saw something but is unsure of its type.
   No model output is ever `confirmed`.
3. A plan is `approved` only if all of the following hold: the army passed the validator, the plan uses only troops, spells, heroes and Clan Castle contents that the army has, the Critic approved, and no user rule is violated. Enforced in code. If the game data is unverified, the approval is labeled provisional.
4. The Critic can reject. It combines deterministic rule checks with an LLM review; any rule-check failure forces rejection.
5. The agent panel shows real structured outputs and events, never invented dialogue.
6. Hidden traps cannot be seen in a screenshot. Show only "possible trap zones (uncertain)", with no confidence number.
7. Village math (timers, overlaps, costs) is deterministic code. The LLM may only write wording.
8. A blurry or unreadable image produces a request for a clearer image or manual tagging, never a guess.
9. Plans are labeled "recommended" with risks. Never promise a win.
10. Every important field shows its source: `screenshot`, `manual`, `game_data`, `api`, `simulated`. Provenance is never overwritten except by a human edit (which sets `manual`).
11. Every override is logged.
12. Every run shows its cost, including the Scout call. A per-run budget stops the run *before* a call that could exceed it and asks the user to confirm.
13. The README and UI footer state that this is an unofficial fan project, not affiliated with or endorsed by Supercell, and that "Clash of Clans" is a trademark of Supercell. The team must check Supercell's current fan content policy before publishing screenshots or assets.
14. No game assets (images, sprites, icons) are committed to the repo. Only the team's own screenshots may be used, with player names and clan tags blurred or cropped before sharing.

**Agent contract mapping:** every agent output carries confidence, assumptions and missing information.
- Scout: a `confidence` on each detection, plus `assumptions` and `missing_info` on `BaseMap`.
- Tactician: `assumptions`, `risks`, `missing_info` and `threat_responses` on `AttackPlan`.
- Critic: `issues`, `required_changes`, `unaddressed_threats`.
- Reviewer: `confidence` (computed in code), `risks`, `missing_info`, `validation_provisional`.

The Orchestrator "mode router" is the URL and endpoint split between Battle and Village. Both modes share one profile (rules), one game-data table and one event log.

---

## 2. Locked decisions and priorities

| Topic | Decision |
|---|---|
| Frontend | React + TypeScript + Vite + Tailwind CSS v4 (`@tailwindcss/vite`); SVG overlay for the blueprint |
| Backend | Python 3.11+, FastAPI, Pydantic v2, uvicorn |
| Orchestration | Plain Python pipeline in `pipeline.py` (not LangGraph) |
| LLM | Anthropic SDK behind `llm.py`, structured output via forced tool use; model from `LLM_MODEL`; provider `mock` for offline runs |
| Scout modes | `SCOUT_MODE=llm` (default, MVP) \| `yolo` \| `hybrid` (Part B) |
| Storage | In-memory run and scan state plus JSON files in `DATA_DIR` (default `backend/data/`, gitignored). No database. Runs and scans do not survive a restart (documented) |
| Input | Screenshots only (png/jpg/webp). Video is used offline for dataset frames (Part B) |
| Deployment | Local only |
| Supercell API | Not implemented (future work; manual input is the source for village data) |
| Voice, live feed, Discord/Telegram alerts, base monitoring | Future work (README only) |
| Long runs | `POST /battle/analyze` submits to a bounded thread pool and returns `run_id`; the frontend polls |
| Village mode LLM use | Optional wording only; template explanation by default and on any failure |
| Version control | Git + GitHub, PR-based workflow, CI on every push and PR (Section 5) |
| Editor | VS Code with shared `.vscode` config (Section 6) |

**Priorities.**
- **P0:** screenshot upload, intake, Scout, correction, Tactician, validator, Critic loop, Reviewer, blueprint (structured geometry), agent panel, mock mode.
- **P1:** Village planner and reviewer, cost tracking and budget stop/confirm, user-rule enforcement in code (rules entered with the request or via `PUT /profile/rules`), overrides, demo cache, Scout accuracy script, GitHub/CI/VS Code setup.
- **P2 (M10, only after M9):** memory and similar-run line, battle history page, Settings rules-editor page, "Ask" box, "Review my defense", callout view.
- **Part B:** training and detector pipeline.

---

