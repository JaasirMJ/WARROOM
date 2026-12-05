# Judges' demo: run it and what to say

One click puts WARROOM on **autopilot**: a visible cursor operates the real app page by page. It types into
the real fields, uploads the enemy base through the real upload control and presses the real buttons, then
waits for what the app actually shows (Scout markers, the live agent timeline, results, the village schedule).
Only the inputs are prepared: an illustrated enemy base, a sample army, a sample village and sample war
attacks (`backend/app/demo_kit.py`, `config/scenarios/`).

## Before the judges arrive (5 minutes)

1. Start both servers (README: Setup). Mock mode needs no keys and no internet.
2. Open http://localhost:5173/demo and press **Start demo** once to warm up, then **Restart demo**.
3. Turn **Voice narration** on (default) and check the laptop's volume: each stage is read aloud, and the
   voice coach speaks its battle commands.
4. Pick the **Speed**: Normal (about 2 minutes) for a walkthrough, Fast (about 1 minute and 15 seconds).
5. Optional, with keys in `.env`: `LLM_PROVIDER=anthropic` makes Scout, Tactician, Critic and Advisor real
   model calls on the same illustrated base (slower, costs a little, still capped by the budget).

## Running it

- **Start the demo** runs all 15 stages. The bar at the bottom shows the stage, the criterion it proves and a
  one-line explanation; the gold bar fills as it goes.
- **Pause** freezes the cursor (the backend keeps working); **Resume** carries on; **Stop** ends it.
  If a stage fails, the bar says why and **Retry this step** runs it again.
- After the demo, **Home** shows the run in the dashboard (War Room glimpse, battle history, scan history, cost).

## Talking points per stage

| # | Stage (what the cursor does) | Criterion | Say |
|---|---|---|---|
| 1 | Sign in: types a tag, lands on the dashboard | Dashboard & Polish | Real sign-in loads the player from the Clash of Clans API by tag; the demo uses a labelled sample commander. |
| 2 | Battle Mode: fills the army | Battle & Scouting | The army form takes troops, spells, heroes, equipment and Clan Castle; with a token it is pre-filled from the API. |
| 3 | Uploads the enemy base: Scout markers appear | Battle & Scouting | Every defense has confidence and status; model output is never "confirmed" until a human says so. |
| 4 | Confirm and analyze: the agent timeline streams | Teamwork & Guardrails | Real events: the Critic rejects the first draft, the Tactician revises, the Verifier re-checks. |
| 5 | Verified plan and map | Dashboard & Polish | Entry, funnel, timed drops, threat responses; the HARD checklist is code, not prompts. |
| 6 | Asks "Where is the inferno tower?" | Dashboard & Polish | Answers come from what is on screen; matches are highlighted, unknowns are never guessed. |
| 7 | Types a reason, presses Reject plan | Teamwork & Guardrails | The human is in charge; agents replan; the override is logged; the cost cap stops runaway runs until a human approves. |
| 8 | Presses the Advisor | Battle & Scouting | Other strategies with the same army and other army sets, each re-validated. |
| 9 | Starts the battle clock, moves destruction to 45% | Battle & Scouting | Clock, destruction and what is standing in; the next call for that moment out. |
| 10 | Starts the voice battle coach | Battle & Scouting | It counts down 3:00 with the game and speaks every drop, spell and ability three seconds early: "At 2:20, drop Rage spell near Inferno Tower 1". |
| 11 | Steps through the callout view | Dashboard & Polish | One instruction per screen, read-aloud; advice only, the player plays. |
| 12 | Opens the War Room | Teamwork & Guardrails | The full reasoning trail: every agent step, payload and override. |
| 13 | Village Mode: Load sample, Plan upgrades | Upgrade & Economy | Builders, lab, pets, blacksmith against resources and war; heroes held for war, every skip explained, reviewer approves. |
| 14 | Intel: types attacks, presses Score war | Battle & Scouting | Real attacks (from the API war roster, or typed) become best-per-base stars and the winner. |
| 15 | Back to the dashboard | Dashboard & Polish | The run is in battle history, the scan is listed, cost is shown against the budget. |

## Honest notes for questions

- In mock mode the agent texts are canned and labelled "simulated": the demo proves the pipeline, the rules,
  the guardrails and the UI. Real-game accuracy needs a real provider and verified game data
  (`docs/LIVE_RUNBOOK.md`).
- The base is an illustration drawn by code (labelled on the image), not a game screenshot.
- The same flow is checked on every push by `e2e/ui_demo.py` (the autopilot reaches the end, every stage visited, no page errors) and by
  `backend/tests/test_demo_kit.py` (every stage through the service layer on the shipped game data).
