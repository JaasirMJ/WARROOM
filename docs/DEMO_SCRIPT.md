# Judges' demo: run it and what to say

One click runs WARROOM end to end. Every stage calls the real backend (Scout, the agent pipeline, the
override, the Advisor, live calls, the village planner, war score, history). Only the inputs are prepared:
an illustrated enemy base, a sample army and a sample village (`backend/app/demo_kit.py`,
`config/scenarios/`).

## Before the judges arrive (5 minutes)

1. Start both servers (README: Setup). Mock mode needs no keys and no internet.
2. Open http://localhost:5173/demo and press **Start demo** once to warm up, then **Restart demo**.
3. Pick **Seconds per stage**: 4 for a quick run (about 1 minute), 8 for a walkthrough, 15 if you talk a lot.
4. Optional, with keys in `.env`: `LLM_PROVIDER=anthropic` makes Scout, Tactician, Critic and Advisor real
   model calls on the same illustrated base (slower, costs a little, still capped by the budget).

## Running it

- **Start demo** runs all 12 stages; each one finishes, stays on screen for the chosen seconds, then the next starts.
- **Pause** stops auto-play after the current stage; **Next stage** runs one stage by hand; a failed stage shows
  the reason and **Retry stage** runs it again.
- After the demo, **Home** shows the run in the dashboard (War Room glimpse, battle history, scan history, cost).

## Talking points per stage

| # | Stage | Criterion | Say |
|---|---|---|---|
| 1 | Sign in | Dashboard & Polish | Real sign-in loads the player from the Clash of Clans API by tag; the demo uses a sample commander. |
| 2 | Scout | Battle & Scouting | Every defense has confidence and status; model output is never "confirmed" until a human says so. |
| 3 | Agents plan (live) | Teamwork & Guardrails | Real events: the Critic rejects the first draft, the Tactician revises, the Verifier re-checks. |
| 4 | Verifier and Critic | Teamwork & Guardrails | HARD rules are code, not prompts; objections must cite a rule or a past run; a failing plan is withheld. |
| 5 | Annotated map | Dashboard & Polish | Entry, funnel, timed drops, ranges, dead zones, no-deploy tiles; the Ask box highlights infernos. |
| 6 | Human override | Teamwork & Guardrails | Reject the plan: agents replan, the override is logged; the cost cap stops runaway runs until a human approves. |
| 7 | Advisor | Battle & Scouting | Other strategies with the same army and other army sets, each re-validated. |
| 8 | Live raid calls | Battle & Scouting | Clock, destruction and what is standing in; the next call for that moment out. |
| 9 | Callout view | Dashboard & Polish | One instruction per screen, read-aloud; advice only, the player plays. |
| 10 | Village Mode | Upgrade & Economy | Builders, lab, pets, blacksmith against resources and war; heroes held for war, every skip explained, reviewer approves. |
| 11 | War score | Battle & Scouting | Real attacks (from the API war roster or typed) become best-per-base stars and the winner. |
| 12 | Memory and cost | Dashboard & Polish | Runs remembered with outcomes, scans listed, cost per run against its budget. |

## Honest notes for questions

- In mock mode the agent texts are canned and labelled "simulated": the demo proves the pipeline, the rules,
  the guardrails and the UI. Real-game accuracy needs a real provider and verified game data
  (`docs/LIVE_RUNBOOK.md`).
- The base is an illustration drawn by code (labelled on the image), not a game screenshot.
- The same flow is checked on every push by `e2e/ui_demo.py` (all 12 stages, no page errors) and by
  `backend/tests/test_demo_kit.py` (every stage through the service layer on the shipped game data).
