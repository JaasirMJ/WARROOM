# WARROOM — Clash of Clans Rules Spec

Rule reference for the WARROOM agents (Battle Mode + Village Mode).
Rules marked **[HARD]** are enforced by the Verifier agent: a plan that breaks one is rejected.
Rules marked **[SOFT]** are scored by the Critic agent.
Values marked **[CONFIG]** change with game patches — load them from `config/game_constants.json`, never hard-code them.

Last reviewed: December 2026 (post October 2025 "Ranked" update and 2026 Ranked changes).

---

## 0. Data Model

### 0.1 Grid
- The village is a square tile grid. Coordinates `(x, y)` = top-left tile of a footprint.
- Outer border strip around the grid is always a valid deploy area.

### 0.2 Building object
```json
{
  "id": "inferno_1",
  "type": "inferno_tower",
  "category": "defense | resource | army | trap | wall | townhall | clan_castle | hero_altar | other",
  "level": 10,
  "x": 20, "y": 18, "w": 2, "h": 2,
  "hidden": false,
  "upgrading": false
}
```

### 0.3 Defense profile (per type, from [CONFIG])
```json
{
  "type": "mortar",
  "targets": "ground | air | both",
  "range_max": 11,
  "range_min": 4,
  "damage_mode": "single | splash | multi",
  "notes": "dead zone inside range_min"
}
```

### 0.4 Army object
```json
{
  "troops": [{ "type": "hog_rider", "level": 12, "count": 20 }],
  "spells": [{ "type": "heal", "level": 9, "count": 4 }],
  "siege": { "type": "log_launcher", "level": 4 },
  "clan_castle": [{ "type": "super_wizard", "count": 2 }],
  "heroes": [{ "type": "barbarian_king", "level": 85, "equipment": ["giant_gauntlet", "rage_vial"], "pet": "lassi" }]
}
```

### 0.5 Player state
- Town Hall level, builder count, all building/troop/spell/hero/pet/equipment levels.
- Active timers (builders, lab, pet house, blacksmith).
- Resources: Gold, Elixir, Dark Elixir, Gems, Shiny/Glowy/Starry Ore, magic items.
- Storage capacities.
- Clan war state (prep / battle / none), CWL dates, Raid Weekend dates.

---

## 1. Battle Modes

| Mode | Purpose | Attacks | Trophies | Shield |
|---|---|---|---|---|
| Battle (farming) | Loot, practice | Unlimited; can skip bases | No effect | Magic Shield applies |
| Ranked Battle | Competitive league | Limited per week by league [CONFIG] | Yes | No Magic Shield |
| Legend I (Ranked) | Top tier | 8 per day, 8 defenses [CONFIG] | Yes | Legend Shield only |
| Clan War | Clan vs clan | 2 per player | No | Not applicable |
| CWL | 7-round league | 1 per round day | No | Not applicable |
| Friendly Challenge / War | Practice | Unlimited | No | Not applicable |
| Builder Base | Versus battles | Per [CONFIG] | BB trophies | Not applicable |
| Clan Capital Raid | Weekend raids | Per [CONFIG] | No | Not applicable |

- Ranked matchmaking is based on league progress, not Town Hall level.
- Higher Ranked leagues apply **Battle Modifiers** [CONFIG] that change attack difficulty — the planner must load the modifiers for the target league.

---

## 2. Pre-Attack Rules

### 2.1 Army validity — [HARD]
- Sum of troop housing space ≤ army camp capacity.
- Sum of spell housing space ≤ spell capacity.
- Max 1 siege machine; requires Workshop + Clan Castle.
- Clan Castle troops ≤ CC capacity, and only if CC is filled.
- Max 4 heroes in the loadout.
- A hero that is upgrading is not available [CONFIG: verify per patch].
- Troop / spell / hero / equipment levels must not exceed the player's current levels.
- Equipment must be unlocked and assigned to that hero.

### 2.2 Scouting phase
- ~30 seconds of scouting before the 3:00 timer starts.
- In Battle mode the player can press Next (small Gold cost) or leave with no penalty.
- The battle starts when the first troop **or spell** is deployed, or when scouting time runs out.
- After the battle starts, leaving counts as a completed attack.

---

## 3. Troop Deployment Rules

### 3.1 Deploy zone — [HARD]
- Troops, heroes, Clan Castle troops and siege machines can only be dropped on **open tiles in the deploy zone**.
- Every **building and wall** blocks its own footprint **plus a 1-tile border** around it (no-deploy zone).
- **Do not block deployment:** traps, decorations, obstacles (trees, rocks, gem boxes).
  - Troops can be dropped directly on top of hidden traps.
- The outer grid border strip is always valid.

```
deploy_valid(tile) =
  inside_map(tile)
  AND NOT any(building.footprint.expand(1) contains tile
              for building in buildings if building.category != "trap")
```

### 3.2 Spells — [HARD]
- Spells can be cast **anywhere on the map**, including inside the base. Deploy-zone rules do not apply.

### 3.3 Deploy actions
| Action | Effect |
|---|---|
| Tap | 1 unit (or 1 batch for some troops) |
| Hold | Continuous deploy at one point |
| Drag / swipe | Spread troops along a line |
| Tap CC icon | Releases **all** CC troops at that point |
| Tap siege icon | Drops siege machine; carries CC troops |
| Tap hero icon (deploy) | Drops hero (pet spawns with it) |
| Tap hero icon (again) | Activates hero ability / equipment ability |
| Tap spell | Casts 1 spell immediately |

- Siege machine releases CC troops when destroyed or when it reaches its target (machine-dependent). CC can be released early from the icon.

### 3.4 Troop behaviour after deploy (no direct control)
| Preferred target | Example troops |
|---|---|
| Defenses | Giant, Balloon, Golem, Hog Rider, Lava Hound (air defenses) |
| Resources (incl. Town Hall & CC) | Goblin |
| Walls | Wall Breaker |
| Nearest building | Barbarian, Archer, P.E.K.K.A, Dragon, Wizard |

- Ground troops path around walls through gaps; if no short path exists they attack walls.
- Air troops ignore walls.
- Steering tools: drop position, funnel troops, Jump Spell, Wall Breakers, siege machines, hero placement.

### 3.5 Defense interaction notes — [SOFT]
- Mortar has a dead zone near itself (range_min).
- Air Defense hits air only; check `targets` for every defense.
- Hidden Tesla is invisible until units come near.
- Inferno Tower: single-target or multi-target mode — affects tank vs swarm choice.
- CC defending troops trigger when enemies enter the CC radius — plan a CC lure if needed.

---

## 4. Battle Timer & End Conditions

- Battle timer: **3:00** (Home Village, multiplayer, war, Ranked).
- Battle ends when any of these happen:
  1. Timer reaches 0.
  2. 100% destruction.
  3. All available units are deployed and all deployed units are dead (unused spells do not keep the battle alive).
  4. Player presses End Battle / Surrender.
- Loot collected before the end is kept, even on a loss.

---

## 5. Scoring

### 5.1 Stars
| Star | Condition |
|---|---|
| ⭐ | Reach 50% destruction |
| ⭐ | Destroy the Town Hall |
| ⭐ | Reach 100% destruction |

- 1+ star = attacker wins. 0 stars = defender wins.

### 5.2 Destruction %
- **Counts:** all buildings (defenses, resource, army, Clan Castle, Town Hall, builder huts, etc.).
- **Does not count:** walls, traps, decorations, obstacles.

### 5.3 Builder Base
- Two-stage attacks. Stage 1 → Bronze stars, Stage 2 → Silver stars. Max 6 stars / 200%.
- Versus result: compare stars first, then destruction %.

---

## 6. Loot Rules (Battle mode)

- Loot available depends on the **defender's Town Hall level**; never 100% of resources.
- **Storages:** a % of stored amount, capped per Town Hall [CONFIG]. Dark Elixir uses a lower % and cap.
- **Collectors / Mines / Drills:** up to ~50% of uncollected resources.
- **Town Hall:** holds its own loot share; looted only when fully destroyed.
- **Clan Castle / Treasury:** small share can be stolen [CONFIG].
- **Attacking down:** attacker with higher Town Hall gets reduced loot [CONFIG multiplier].
- Loot is gained progressively as resource buildings take damage (except Town Hall).
- **Loot Cart (defender):** returns 10% of lost loot.

---

## 7. Village Mode — Defense Rules

- Defense is automatic (tower-defense style); no player input during an attack.
- Traps re-arm automatically after every defense.
- CC troops and heroes defend within their trigger / guard radius.
- **Magic Shield (Battle mode):**
  - Granted when an attacker takes ≥30% of the available loot. Town Hall destruction alone does not trigger it.
  - Lasts 8 hours, same for everyone.
  - Attacking does **not** shorten it; the player can remove it manually.
  - No effect in Ranked Battles.
- **Legend Shield:** Legend I only; covers whole League Days.
- **Revenge:** after a raid that triggers a Magic Shield, a Revenge attack is available for 12 hours. Against a shielded village it hits a Shadow Base copy (defender loses nothing).
- Ranked defenses are capped to match the attack count. Missed Legend defenses are filled with an average result [CONFIG].
- Old Village Guard no longer exists.

---

## 8. Layout Editing Rules

### 8.1 Placement — [HARD]
- No overlapping footprints.
- All footprints inside the grid.
- Obstacles block placement until removed.
- All owned buildings must be placed before save (unless the layout type allows otherwise).
- Buildings can be moved while upgrading.
- Building count per type ≤ Town Hall limit [CONFIG].

### 8.2 Layout slots — [HARD]
| Layout | When editable / when it applies |
|---|---|
| Home Village | Any time; applies to next defense |
| War base | Editable in Preparation Day; **locked on Battle Day** |
| CWL base | Same as war, per round |
| Ranked | Changes apply from the **next tournament** (next League Day in Legend I) |

- Every layout suggestion must name its target slot.

### 8.3 Layout enhancement checks — [SOFT]
| Check | Fail signal |
|---|---|
| Town Hall exposure | TH reachable from the edge = easy star |
| Coverage gaps | Tiles not covered by any ground or air defense |
| Core protection | Key defenses reachable by a fast funnel |
| 50% from outside | Outer ring alone gives ≥50% |
| Storage placement | Storages not shielding the core (farming layouts) |
| Trap paths | No Giant Bomb / Spring Trap on likely ground paths; no Air Mines on air paths |
| Compartments | Large compartments with multiple key defenses |
| CC position | CC lure-able from the edge |

---

## 9. Upgrade & Economy Rules

### 9.1 Builders — [HARD]
- 1 builder = 1 active upgrade.
- Builder count [CONFIG] (base 5, plus unlockable helpers such as the Builder Base 6th builder and Builder's Apprentice).
- Heroes, buildings and walls all use builders.

### 9.2 Lab, Pet House, Blacksmith — [HARD]
- Laboratory: 1 research at a time. Max research level capped by Lab level → capped by Town Hall.
- Pet House: 1 pet upgrade at a time.
- Blacksmith: equipment upgrades cost Ore (Shiny / Glowy / Starry).

### 9.3 Town Hall gating — [HARD]
- Max level for each building / troop / spell / hero / pet / equipment depends on Town Hall [CONFIG].
- Plans must never exceed the max for the current Town Hall.

### 9.4 Resources — [HARD]
- Upgrade cost ≤ storage capacity for that resource. If not, the plan must upgrade storage first.
- Plan resource flow: required cost vs current stock + expected farming income.
- Magic items (Books, Hammers, Runes, Potions, Builder/Research Potions) are a finite stock the optimizer may spend.

### 9.5 War & event schedule constraints
| Rule | Type |
|---|---|
| No hero upgrade that overlaps a war Battle Day | [HARD] unless user overrides |
| No hero upgrade that overlaps CWL (first days of each month) [CONFIG dates] | [HARD] unless user overrides |
| Defense / wall upgrades during war are fine (war base is a copy) | [SOFT] |
| Plan Capital Gold spending around Raid Weekend (Fri–Mon) | [SOFT] |
| Avoid leaving builders idle | [SOFT] |
| Prioritize offense upgrades before war-heavy periods | [SOFT] |

### 9.6 Optimizer output
- Builder timeline (queue per builder with start/end time).
- Lab and Pet House timelines.
- Resource ledger: costs vs stock vs projected income, with storage-cap checks.
- Conflicts list (war / CWL overlaps, cap overflows).

---

## 10. Attack Plan Format

```json
{
  "target_base_id": "enemy_07",
  "mode": "war",
  "star_goal": 3,
  "star_reasoning": "TH in core, weak air on north side",
  "army": { "...": "see 0.4" },
  "phases": [
    { "name": "funnel", "time": "0:00-0:20", "drops": [{ "unit": "wall_breaker", "count": 4, "at": [12, 3] }], "spells": [] },
    { "name": "main_push", "time": "0:20-1:30", "drops": [], "spells": [{ "spell": "rage", "at": [20, 18], "trigger": "when hogs reach inferno_1" }] },
    { "name": "hero_dive", "time": "1:00-2:00", "drops": [], "abilities": [{ "hero": "archer_queen", "trigger": "hp < 50%" }] },
    { "name": "cleanup", "time": "2:00-3:00", "drops": [] }
  ],
  "live_calls": [
    { "at": "1:30", "if": "destruction < 50", "then": "drop remaining troops toward TH side" },
    { "at": "0:45", "if": "TH alive", "then": "send CC + remaining spells at TH" }
  ],
  "risks": ["suspected giant bomb at (18,14)", "CC not lured"]
}
```

### 10.1 Plan validation — [HARD]
- Army passes section 2.1.
- Every troop/hero/CC/siege drop point passes `deploy_valid`.
- Phase times within 0:00–3:00.
- Every referenced building id exists in the enemy layout.

### 10.2 Live raid calls
- Checkpoints at fixed times (for example 2:30 / 1:30 / 0:45).
- Triggers: destruction %, TH alive, hero HP, key defense alive.
- Input source: screen capture + vision, or quick user taps.

---

## 11. Clan War & CWL Rules

- Preparation Day (24h) → Battle Day (24h).
- War base is separate from the home village; no resources are lost.
- 2 attacks per player in war, 1 per day in CWL.
- Only the best attack (most stars, then %) per enemy base counts.
- Winner: most stars; tie → higher total destruction %.
- War Win Bonus with 0 stars is reduced to the destruction %.
- Deployment, timer and star rules are the same as sections 3–5.
- Friendly Wars / Challenges may use the opt-in **Hard Mode** rule set [CONFIG].

---

## 12. Agent Teamwork & Guardrails

### 12.1 Pipeline
```
Scout Agent  → parses layout → Base Model
Planner Agent → draft plan (attack / layout / upgrade)
Verifier Agent → runs all [HARD] rules → pass / fail list
Critic Agent  → scores [SOFT] rules + strategy → objections with reasons
Planner revises → loop (max N rounds)
Final plan → Dashboard → Human approve / override
```

### 12.2 Rules
- A plan with any [HARD] failure never reaches the user.
- The Critic must give a reason for every objection, referencing a rule id or a past run.
- The Planner must answer each objection (fix or justify).
- Max critique rounds: [CONFIG, default 3].
- Per-run token / API budget: [CONFIG]. When hit, stop and log the reason.
- Every stop reason is shown on the dashboard.

### 12.3 Memory
- Past attacks: base archetype, army, plan, stars, %, what failed.
- Player upgrade history and current timers.
- User rules (persistent).
- Agents must cite relevant past runs when they apply.

### 12.4 User rules (examples)
- "Never upgrade heroes during CWL."
- "Max 2 builders on walls."
- "Farming only — ignore trophies."
- "Use only hybrid attacks."
- User rules are treated as [HARD] by the Verifier.

---

## 13. Dashboard Requirements

- **Annotated base map:** grid, footprints, defense range circles, dead zones, suspected traps, deploy-zone shading, drop markers, spell circles, phase arrows.
- **Agent panel:** each agent's output in order; Verifier pass/fail list; Critic objections and Planner replies.
- **Upgrade timeline:** Gantt by builder, lab, pet house; war / CWL / Raid Weekend shown as blocked windows.
- **Resource ledger:** stock vs cost vs storage caps.
- **Override controls:** approve / reject plan, edit a drop point, lock a builder, toggle a user rule, re-run.
- **Run log:** cost used, rounds used, stop reason.

---

## 14. Data Sources

| Data | Source |
|---|---|
| Player levels, clan, war, CWL state | Official Clash of Clans API (player, clan, war endpoints) |
| Enemy base layout | Screenshot → vision detection or manual tagging onto grid (the API does not provide layouts) |
| Active upgrade timers | User input (not fully exposed by the API) |
| Live battle state | Screen capture or user taps |
| Game constants (levels, caps, ranges, %) | `config/game_constants.json`, updated per patch |
