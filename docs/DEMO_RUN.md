# WARROOM scenario run

> **SIMULATED (mock provider).** Battle outputs below come from canned mock responses and prove the pipeline, not real-game accuracy. Run with `LLM_PROVIDER=anthropic` and your own screenshots for live results.

- Generated: 2026-12-04T22:27:05+00:00 by `backend/scripts/run_scenarios.py`
- Game data verified: False (every approval is labelled provisional)
- Army: `army_th10_air.json`, mode `war`

## Battle

### Battle: placeholder image (mock)

- Scout: 7 detections, image_ok=True, scout_mode=mock
- Detection sources: ['simulated']; statuses: ['estimated', 'unknown']
- **Status: approved**; labels: recommended, provisional: unverified game data; confidence 0.60
- Agent trail: intake:passed > validator:passed > tactician:completed > verifier:passed > critic:revision_requested > tactician:completed > verifier:passed > critic:passed > reviewer:passed
- Critic revisions: 1; objections: 0
- Verifier: 10 HARD checks, failed: none
- Plan: Revised simulated plan: enter from the south-east edge and clear threats in order.
  - Entry: South-east edge (simulated); funnel: Funnel toward the core from the south-east (simulated)
  - Threats answered: inferno_tower_1, inferno_tower_2, scattershot_1, air_defense_1, eagle_artillery_1
  - Steps: 1. Send attackers at inferno_tower_1 (simulated) | 2. Send attackers at inferno_tower_2 (simulated) | 3. Send attackers at scattershot_1 (simulated) | 4. Send attackers at air_defense_1 (simulated) | 5. Send attackers at eagle_artillery_1 (simulated) | 6. Lure the Clan Castle troops from clan_castle_1 (simulated)
- Risks: Simulated plan: not based on real analysis; Hidden Teslas and traps cannot be seen in a screenshot (R3.5-c); Army checked against unverified game data
- Cost: 5 LLM calls, 0 tokens, $0.0000 (includes scout: True)

## Village

### Village: vs_a

_Idle lab, two builders free soon, war tomorrow: lab first, hero held, buildings queued (UC-V1, UC-V2)_

- Reviewer: approved
  - research on lab: minute 0 -> 900
  - cannon on builder:B1: minute 180 -> 780
  - mine on builder:B2: minute 180 -> 480
  - skipped king1: `war_conflict` King would be upgrading 180-4500, overlapping war 1440-2880 (R9.5-a)
- Warnings: B1 is idle from minute 780 (R9.5-e: avoid idle builders); B2 is idle from minute 480 (R9.5-e: avoid idle builders)

### Village: vs_b

_Rule 'hold Queen for war': Queen upgrade blocked by the rule (UC-V3)_

- Reviewer: approved
  - skipped queen1: `user_rule` Rule 'hold_queen' holds Queen for war: upgrade would run 0-3600, war 2880-5760 (buffer 0 min)
- Warnings: B1 is idle from minute 0 (R9.5-e: avoid idle builders)

### Village: vs_c

_Not enough resources: every item skipped with its exact shortfall (UC-V4)_

- Reviewer: approved
  - skipped research: `insufficient_resources` Needs 300 elixir, have 50 (short by 250)
  - skipped cannon: `insufficient_resources` Needs 500 gold, have 100 (short by 400)
  - skipped mine: `insufficient_resources` Needs 400 elixir, have 50 (short by 350)
- Warnings: B1 is idle from minute 600 (R9.5-e: avoid idle builders); B2 is idle from minute 600 (R9.5-e: avoid idle builders)

