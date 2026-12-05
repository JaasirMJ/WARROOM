# API contracts

Request/response models: `backend/app/schemas.py` (spec Section 7.4). Errors: `ErrorResponse` = `{"error": str, "details"?: list}`.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/health` | | `HealthResponse` |
| POST | `/battle/scout` | multipart `file` | `ScoutResponse` (415 not an image or unsupported format, 413 too large or too many pixels, 422 corrupt or truncated, 503 LLM not configured) |
| POST | `/battle/scout-video` (D-16) | multipart `file` (MP4/MOV/WEBM/MKV/AVI) | `VideoScoutResponse` = `ScoutResponse` + `frame_t_s`, `duration_s`, `frames_sampled`, `frames_distinct`, `frame_sharpness`, `candidates` (415 not a video, 413 too large/long, 422 undecodable, 503 LLM or OpenCV missing) |
| GET | `/scans/{scan_id}/image` | | `image/png` of the processed image (404 unknown or evicted) |
| POST | `/battle/analyze` | `AnalyzeRequest` | `AnalyzeResponse` (404 unknown `scan_id`, 422 invalid body, 429 too many runs) |
| GET | `/runs/{id}` | | `RunStatusResponse` (404 unknown, including after a restart) |
| GET | `/runs/{id}/events` | | `AgentEvent[]` |
| GET | `/runs/{id}/cost` | | `CostSummary` |
| POST | `/runs/{id}/override` | `RunOverrideRequest` | `OverrideResponse` (404 unknown run, 409 run busy or no plan, 422 bad detail) |
| POST | `/runs/{id}/advise` (D-17) | | `AdviceReport` (404 unknown run, 409 running/no base, 402 budget, 502 invalid advice twice) |
| GET | `/overrides` | `?run_id=` optional | `OverrideRecord[]` |
| POST | `/overrides/log` | `OverrideLogRequest` | `OkResponse` (village-scoped overrides such as `lock_builder`) |
| GET / PUT | `/profile/rules` | `list[UserRule]` | `list[UserRule]` |
| POST | `/village/plan` | `VillageInput` | `VillageResponse` (422 on invalid input). Enabled village rules stored in `rules.json` are added unless the request has a rule with the same id (D-37) |
| GET | `/demo/{name}` | | cached run JSON with `"cached": true` (404 unknown; 400 if the name fails `^[a-z0-9_-]{1,40}$` or the resolved path leaves `demo_cache/`) |
| POST | `/runs/{id}/outcome` (M10) | `OutcomeRequest` | `OkResponse` |
| GET | `/history` (M10) | | `HistoryItem[]`, newest first |
| GET | `/memory/similar` (M10) | `?run_id=` | `SimilarRun[]` |


## WARROOM_RULES additions

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/rules/catalog` | | every rule: id, section, kind, text, enforced_by, status |
| GET | `/game/constants` | | `config/game_constants.json` |
| POST | `/grid/overlay` | `{base_map, plan?}` | tile matrix, footprints, no-deploy tiles, defense ranges, drop validity (409 no grid) |
| POST | `/runs/{id}/live-call` | `LiveStateRequest` | `LiveCallResponse` (409 no plan) |
| POST | `/runs/{id}/outcome` | `OutcomeRequest` (text, stars, destruction, what_failed) | `OkResponse` |
| GET | `/history` | | `HistoryItem[]` newest first |
| GET | `/memory/similar?run_id=` | | similar past runs |
| POST | `/layout/check` | `LayoutCheckRequest` | `LayoutCheckResponse` (HARD 8.1/8.2, SOFT 8.3) |
| POST | `/layout/check-base` | `{base_map, town_hall?, slot, war_state, farming}` | `LayoutCheckResponse` |
| POST | `/loot/estimate` | `LootRequest` | `LootResponse` (available=false until config filled) |
| POST | `/war/score` | `WarScoreRequest` | `WarScoreResponse` |
| GET | `/coc/{player|war|cwl}/{tag}` | | API data, source "api" (503 no token, 403 IP not allowed) |
| GET | `/demo-kit` | | Judges' demo inputs: sample player, army, village, live-call moments, war attacks (D-43) |
| GET | `/demo-kit/base.png` | | Illustrated enemy base (PNG, labelled as an illustration) for the demo's Scout stage |
| GET | `/scans?limit=50` | | `ScanLogItem[]`, newest first: kind, detections, threats, unknown, size, `image_available` (D-42) |
| GET | `/coc/army/{player_tag}` | | `CocArmyFill`: `profile` (clan, league, trophies, war stars), Town Hall, home-village heroes, `hero_loadout` (worn equipment), `unlocked_equipment`, `player_levels` (spells keyed like game data: "Rage Spell" -> `rage`), `notes` |
| GET | `/coc/village/{clan_tag}` | | `CocVillageFill`: war window, CWL battle days (this clan's war in each drawn round), ongoing Raid Weekend, gold pass end, all in minutes from now; `notes` say what the API did not have |
| GET | `/coc/roster/{clan_tag}` | | `CocRoster`: current war, else the live CWL round; both sides' totals, line-ups by map position, every attack shaped for `POST /war/score` |

CoC errors: 503 no token or Supercell rate limit / maintenance; 403 token IP not allowed, or "war log is private" when the API body says `accessDenied`; 404 unknown tag or lookup.

New override actions: `approve_plan`, `edit_drop` ({phase, drop, at}), `edit_grid` ({grid}); `/overrides/log` also accepts `toggle_rule`.
`AnalyzeRequest.mode` selects the battle mode. `FinalReport` adds verifier, objections, critic_score, rounds_used, stop_reason, hard_failures, human_decision.

## Exact action times (D-45)

`Drop`, `SpellCast` and `AbilityCall` in `AttackPlan.phases[]` accept an optional `at_time` (elapsed "m:ss").
When present it must lie inside its phase's `start`-`end` and inside the battle timer, or the Verifier fails
R4.1. The frontend voice coach converts it to the game's countdown (elapsed 0:20 = clock 2:40).
