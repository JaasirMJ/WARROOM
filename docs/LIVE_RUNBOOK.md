# Running WARROOM live (real bases, real battles, real village states)

Mock mode proves the plumbing. Live use needs four things only you can supply.

## 1. One-time setup
1. `cp .env.example .env`, then set:
   - `LLM_PROVIDER=anthropic`, `LLM_API_KEY=<your key>`, `LLM_MODEL=<a vision-capable model>`
   - `COST_PER_MTOK_IN` / `COST_PER_MTOK_OUT` from the provider's pricing page, and `MAX_RUN_BUDGET_USD`
   - `COC_API_TOKEN=<token from developer.clashofclans.com, created for your machine's public IP>`
2. Verify the numbers in `config/game_constants.json` and `backend/game_data/*.json` against the game
   (footprints, defense ranges, timer, Town Hall limits/max levels, loot table if you want loot estimates).
   Set `"verified": true` in each file only after checking. Until then every approval says "provisional".
3. Start: `cd backend && uvicorn app.main:app --port 8000`, then `cd frontend && npm run dev`, open http://localhost:5173.
   `/health` (Overview page) must show provider `anthropic` and "LLM configured: yes".

## 2. Battle (real enemy layout)
1. Battle page -> pick the battle mode (war, CWL, farming, ranked...).
2. Open **Fill from Clash of Clans (player tag)** above the army form and press **Fill army**: Town Hall, heroes,
   hero equipment and unit levels come from the official API. Then add your troop and spell counts (the API does
   not know your army composition).
3. Upload your own screenshot, or a short screen recording of the scout (the sharpest frame is used).
4. Check the markers. Fix wrong ones (edits become manual/confirmed). If the dashed grid diamond does not sit on
   the village edges, press "Re-calibrate grid" and click the top, right, bottom and left corners.
   Deploy-zone checks (R3.1) depend on this calibration.
5. "Confirm and analyze". Watch the War Room: Planner -> Verifier (HARD) -> Critic (SOFT) -> revisions.
   A plan that still breaks a HARD rule is never shown (R12.2-a); the Verifier list says why.
6. Approve the plan, or move a drop point (click a ▼ marker, then the new spot), reject, re-run.
7. In the game: start "Live raid calls" when your first troop/spell lands and tap destruction %, TH alive,
   hero HP and standing defenses. Calls fire at their checkpoints. WARROOM never touches the game.
8. After the attack, "Log the real result": stars, %, what failed. Later runs on bases with similar defense
   counts cite it (R12.3).

## 3. Village (real upgrade state)
1. Open **Fill from Clash of Clans (player and clan tag)** and press **Fill village**: Town Hall, heroes, the war
   window, CWL battle days and an ongoing Raid Weekend are filled (hours from now). Untick heroes that are upgrading.
   Intel -> **War roster** shows the enemy line-up and copies real attacks into War score.
2. Village page: builders (busy hours), lab, Pet House, Blacksmith, heroes (upgrading hours), candidates with
   cost/resource/duration (and target level), resources with storage caps and income per hour, magic items,
   rules (hold hero for war, no hero upgrade in CWL, max builders on walls).
3. "Plan upgrades": builder/lab/pet/blacksmith timeline with war/CWL/raid bands, resource ledger, conflicts,
   and the independent reviewer's verdict.

## 4. Measure the Scout honestly
`cd backend && python scripts/scout_spike.py <your_images> <positioned_ground_truth.json> --split test`
writes count and localization tables to `docs/SCOUT_ACCURACY.md`. Report only these numbers.

## 5. Record the live evidence (for judges and the team)
```bash
cd backend
python scripts/run_scenarios.py --images ~/bases/base1.png ~/bases/base2.png ~/bases/scout.mp4 \
    --army my_army.json --mode war --village my_village.json
```
Writes `docs/LIVE_RESULTS.md`: per base the Scout counts and provenance, status and labels, the agent trail,
Verifier failures, Critic revisions, the plan steps and the real cost; per village state the schedule,
skips with reasons and the reviewer verdict. Images are never copied into the report. Commit the report,
not the screenshots. `army.json` / `village.json` use the same shape as `config/scenarios/*.json`
(or a bare `ArmyInput` / `VillageInput`).

## What stays out of reach
Hidden traps and Hidden Teslas are never visible; troop pathing is not simulated; Builder Base and Clan Capital
are not modelled; live calls take your taps, not screen capture.
