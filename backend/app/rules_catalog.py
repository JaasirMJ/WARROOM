"""Every rule from WARROOM_RULES.md with its id, type and what enforces it (GET /rules/catalog).

status:
  enforced  - checked in code; HARD failures block the plan, SOFT ones are scored by the Critic
  config    - value comes from config/game_constants.json (template until verified)
  info      - game behaviour WARROOM explains or uses in prompts but cannot simulate
  partial   - enforced with a stated limitation
"""
from __future__ import annotations

R: list[dict[str, str]] = []


def rule(id: str, section: str, kind: str, text: str, enforced_by: str, status: str = "enforced",
         note: str = "") -> None:
    R.append({"id": id, "section": section, "kind": kind, "text": text, "enforced_by": enforced_by,
              "status": status, "note": note})


# 0 Data model
rule("R0.1", "0.1 Grid", "HARD", "Square tile grid; outer border strip is always a valid deploy area.",
     "grid.Grid (affine calibration of the isometric diamond)", "partial",
     "Positions come from a 4-corner grid calibration (estimated by the Scout or clicked by the user).")
rule("R0.2", "0.2 Building object", "INFO", "Buildings have id, type, category, level, x, y, w, h, hidden, upgrading.",
     "schemas.LayoutBuilding; footprints from config", "config")
rule("R0.3", "0.3 Defense profile", "CONFIG", "targets, range_max, range_min, damage_mode per defense type.",
     "config/game_constants.json defense_profiles", "config")
rule("R0.4", "0.4 Army object", "INFO", "Troops, spells, siege, Clan Castle, heroes with level, equipment, pet.",
     "schemas.ArmyInput (+ hero_loadout, siege, levels)")
rule("R0.5", "0.5 Player state", "INFO", "Town Hall, builders, levels, timers, resources, caps, war/CWL/raid state.",
     "schemas.VillageInput; coc_api for levels and war state", "partial", "Ore and gems are tracked as plain resources.")
# 1 Modes
rule("R1.1", "1 Battle modes", "HARD", "The plan declares its battle mode and it must match the requested mode.",
     "agents.verifier (R1.1)")
rule("R1.2", "1 Ranked modifiers", "CONFIG", "Higher Ranked leagues apply Battle Modifiers loaded for the target league.",
     "gameconfig ranked_battle_modifiers -> Tactician prompt", "config", "Empty until the team fills the modifiers.")
# 2 Pre-attack
for rid, text, fn in [
    ("R2.1-a", "Troop housing space <= army camp capacity.", "validators.army.validate_army"),
    ("R2.1-b", "Spell housing space <= spell capacity.", "validators.army.validate_army"),
    ("R2.1-c", "Max 1 siege machine; requires Workshop + Clan Castle.", "validators.army.validate_army"),
    ("R2.1-d", "Clan Castle troops <= CC capacity, only if the CC is filled.", "validators.army.validate_army"),
    ("R2.1-e", "Max 4 heroes in the loadout.", "validators.army.validate_army + verifier"),
    ("R2.1-f", "A hero that is upgrading is not available.", "validators.army.validate_army"),
    ("R2.1-g", "Troop/spell/hero/equipment levels must not exceed the player's current levels.", "validators.army.validate_army"),
    ("R2.1-h", "Equipment must be unlocked and assigned to that hero (max per hero from config).", "validators.army.validate_army"),
]:
    rule(rid, "2.1 Army validity", "HARD", text, fn)
rule("R2.2", "2.2 Scouting phase", "INFO", "~30 s scouting; battle starts at first troop or spell; leaving after start counts.",
     "Tactician prompt; live call timer starts at first deploy", "info")
# 3 Deployment
rule("R3.1", "3.1 Deploy zone", "HARD",
     "Troops/heroes/CC/siege only on open tiles: building footprint + 1-tile border blocks; "
     "traps, decorations and obstacles do not.",
     "grid.deploy_check via agents.verifier", "partial",
     "Only detected or tagged buildings are known; drops on the outer border strip are always valid.")
rule("R3.2", "3.2 Spells", "HARD", "Spells can be cast anywhere on the map.", "agents.verifier (spells skip deploy check)")
rule("R3.3", "3.3 Deploy actions", "INFO", "tap / hold / drag / CC icon / siege icon / hero icon / ability / spell.",
     "schemas.Drop.action, AbilityCall")
rule("R3.4", "3.4 Troop behaviour", "SOFT", "Troops pick targets by type; ground troops path around walls; air ignores walls.",
     "config troop_targets -> Tactician prompt; Critic soft check on air units vs air defenses")
rule("R3.5-a", "3.5 Defense notes", "SOFT", "Mortar / Scattershot / Eagle dead zones inside range_min.",
     "dashboard range rings + Critic context")
rule("R3.5-b", "3.5 Defense notes", "SOFT", "Check `targets` for every defense (e.g. Air Defense hits air only).", "agents.critic S3.5-b")
rule("R3.5-c", "3.5 Defense notes", "SOFT", "Hidden Tesla is invisible until units come near.",
     "Critic risk note (cannot be detected)", "info")
rule("R3.5-d", "3.5 Defense notes", "SOFT", "Inferno single vs multi mode affects tank vs swarm choice.", "agents.critic S3.5-d")
rule("R3.5-e", "3.5 Defense notes", "SOFT", "Plan a CC lure if the Clan Castle can trigger.", "agents.critic S3.5-e")
# 4/5
rule("R4.1", "4 Timer", "HARD", "Battle timer 3:00; all phase times must be within 0:00-3:00.", "agents.verifier (R4.1)")
rule("R4.2", "4 End conditions", "INFO", "Timer 0, 100%, all units deployed and dead, or surrender; loot kept.", "live call panel", "info")
rule("R5.1", "5.1 Stars", "SOFT", "50% = 1 star, TH = 1 star, 100% = 1 star; plan states star goal and reasoning.",
     "live.py stars; agents.critic S5.1")
rule("R5.2", "5.2 Destruction", "INFO", "Walls, traps, decorations and obstacles do not count toward %.",
     "layout.py outside-50% check", "info")
rule("R5.3", "5.3 Builder Base", "INFO", "Two stages, 6 stars / 200%.", "not modelled (Home Village only)", "info")
# 6/7
rule("R6", "6 Loot", "CONFIG", "Loot depends on defender TH; storage %, caps, collector 50%, attacking-down multiplier, Loot Cart 10%.",
     "loot.estimate (refuses until config is filled)", "config")
rule("R7", "7 Defense / shields", "INFO", "Automatic defense; Magic Shield at >=30% loot for 8 h; Legend Shield; Revenge 12 h.",
     "shown in catalog; not simulated", "info")
# 8 Layout
rule("R8.1", "8.1 Placement", "HARD", "No overlap, inside grid, building count <= TH limit.", "layout.check")
rule("R8.2", "8.2 Layout slots", "HARD",
     "War/CWL base locked on Battle Day; Ranked applies next tournament; suggestions name their slot.",
     "layout.check")
for rid, text in [("R8.3-a", "Town Hall exposure"), ("R8.3-b", "Coverage gaps"), ("R8.3-c", "Core protection"),
                  ("R8.3-d", "50% from outside"), ("R8.3-e", "Storage placement (farming)"), ("R8.3-f", "Trap paths"),
                  ("R8.3-g", "Compartments"), ("R8.3-h", "CC position (lure-able)")]:
    rule(rid, "8.3 Layout enhancement", "SOFT", text, "layout.check", "partial" if rid in ("R8.3-c", "R8.3-g") else "enforced",
         "Needs wall tiles; reported as not_checked without them." if rid in ("R8.3-c", "R8.3-g") else "")
# 9 Upgrades
rule("R9.1", "9.1 Builders", "HARD", "1 builder = 1 active upgrade; heroes, buildings and walls use builders.",
     "village.planner + reviewer")
rule("R9.2", "9.2 Lab / Pet House / Blacksmith", "HARD",
     "One research, one pet upgrade at a time; Blacksmith uses Ore.", "village.planner + reviewer")
rule("R9.3", "9.3 Town Hall gating", "HARD", "Max levels depend on Town Hall.", "village.planner (max_levels_by_th config)", "config")
rule("R9.4-a", "9.4 Resources", "HARD", "Upgrade cost <= storage capacity, else upgrade storage first.", "village.planner + reviewer")
rule("R9.4-b", "9.4 Resources", "HARD", "Resource flow: cost vs stock + projected income.", "village.planner ledger + reviewer")
rule("R9.4-c", "9.4 Magic items", "SOFT", "Books/potions are a finite stock the optimizer may spend.", "village.planner use_book")
rule("R9.5-a", "9.5 War schedule", "HARD", "No hero upgrade overlapping a war Battle Day (unless user overrides).",
     "village.planner + reviewer")
rule("R9.5-b", "9.5 War schedule", "HARD", "No hero upgrade overlapping CWL (unless user overrides).", "village.planner + reviewer")
rule("R9.5-c", "9.5 War schedule", "SOFT", "Defense/wall upgrades during war are fine (war base is a copy).",
     "village.planner (not blocked)")
rule("R9.5-d", "9.5 Raid Weekend", "SOFT", "Plan Capital Gold spending around Raid Weekend.", "village.planner warning")
rule("R9.5-e", "9.5 Idle builders", "SOFT", "Avoid leaving builders idle.", "village.planner warning")
rule("R9.5-f", "9.5 Offense first", "SOFT", "Prioritize offense upgrades before war-heavy periods.", "village.planner warning")
rule("R9.6", "9.6 Optimizer output", "INFO", "Builder, lab and pet timelines; resource ledger; conflicts list.",
     "VillagePlan + Village page")
# 10
rule("R10.1-a", "10.1 Plan validation", "HARD", "Army passes 2.1.", "agents.verifier")
rule("R10.1-b", "10.1 Plan validation", "HARD", "Every troop/hero/CC/siege drop point passes deploy_valid.", "agents.verifier")
rule("R10.1-c", "10.1 Plan validation", "HARD", "Phase times within 0:00-3:00.", "agents.verifier")
rule("R10.1-d", "10.1 Plan validation", "HARD", "Every referenced building id exists in the enemy layout.", "agents.verifier")
rule("R10.1-e", "10.1 Plan validation", "HARD", "Units dropped across phases do not exceed what the plan and army have.", "agents.verifier")
rule("R10.2", "10.2 Live raid calls", "SOFT", "Checkpoints with triggers on destruction %, TH alive, hero HP, key defense alive.",
     "live.evaluate (user taps); screen capture not implemented", "partial", "Input is user taps; no screen capture.")
# 11
rule("R11", "11 Clan War & CWL", "INFO", "Best attack per base counts; most stars wins, tie -> destruction.", "war.score")
# 12
rule("R12.2-a", "12.2 Guardrails", "HARD", "A plan with any HARD failure never reaches the user.", "pipeline (plan withheld)")
rule("R12.2-b", "12.2 Guardrails", "HARD", "Critic gives a reason with a rule id or past run for every objection.",
     "agents.critic (Objection.rule_id)")
rule("R12.2-c", "12.2 Guardrails", "HARD", "Planner answers each objection (fixed or justified).", "agents.critic S12.2-c")
rule("R12.2-d", "12.2 Guardrails", "CONFIG", "Max critique rounds (default 3).", "pipeline MAX_CRITIQUE_ROUNDS", "config")
rule("R12.2-e", "12.2 Guardrails", "HARD", "Per-run budget; stop and log the reason; show every stop reason.",
     "cost.py + FinalReport.stop_reason")
rule("R12.3", "12.3 Memory", "SOFT", "Past attacks stored; agents cite relevant past runs.", "memory.py + Critic MEM objections")
rule("R12.4", "12.4 User rules", "HARD", "User rules are treated as HARD by the Verifier.", "rules.check_battle + village planner")
rule("R13", "13 Dashboard", "INFO", "Annotated map, agent panel, timeline, ledger, overrides, run log.", "frontend")
rule("R14", "14 Data sources", "INFO", "CoC API for player/clan/war; layout from screenshot or manual tags; timers from user.",
     "coc_api.py + coc_sync.py (army/village auto-fill, war roster; needs COC_API_TOKEN)", "partial",
     "API calls need a token and an allowed IP; layouts, builder timers and resources are not in the API.")
rule("W-PLAN", "WARROOM spec 8.7", "HARD", "Entry label, funnel description + points and deployment must be present.", "agents.critic")
rule("W-TRAP", "WARROOM spec rule 6", "HARD", "Trap zones are labelled possible/uncertain; no confidence number.", "agents.critic")
# WARROOM spec v2 rule kept
rule("W-THREAT", "WARROOM spec 8.7", "HARD", "Each known-type key defense needs a concrete threat response linked to deployment steps.",
     "agents.critic rule_check")


def catalog() -> list[dict]:
    return list(R)
