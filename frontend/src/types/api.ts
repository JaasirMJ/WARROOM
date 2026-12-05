// Mirror of backend/app/schemas.py (spec Section 7). Keep in sync.

export type Status = "confirmed" | "estimated" | "unknown";
export type Source = "screenshot" | "manual" | "game_data" | "api" | "simulated";
export type ScoutMode = "llm" | "yolo" | "hybrid" | "mock" | "manual";
export const DETECTION_TYPES = [
  "town_hall",
  "clan_castle",
  "inferno_tower",
  "scattershot",
  "air_defense",
  "eagle_artillery",
  "x_bow",
  "wizard_tower",
  "air_sweeper",
] as const;
export type DetectionType = (typeof DETECTION_TYPES)[number];
export const THREAT_TYPES: readonly string[] = ["inferno_tower", "scattershot", "air_defense", "eagle_artillery"];

export interface Point {
  x: number;
  y: number;
}

export interface Detection {
  id: string;
  type: DetectionType;
  x: number;
  y: number;
  level?: number | null;
  confidence: number;
  status: Status;
  source: Source;
}

export interface BaseMap {
  image_ok: boolean;
  detections: Detection[];
  missing_info: string[];
  assumptions: string[];
  scout_mode?: ScoutMode | null;
  grid?: GridCalibration | null;
}

export interface ArmyInput {
  town_hall: number;
  troops: Record<string, number>;
  spells: Record<string, number>;
  heroes_available: string[];
  army_capacity: number;
  spell_capacity: number;
  cc_troops: Record<string, number>;
  cc_spells: Record<string, number>;
  cc_troop_capacity: number;
  cc_spell_capacity: number;
  siege?: { type: string; level?: number | null } | null;
  has_workshop?: boolean;
  troop_levels?: Record<string, number>;
  spell_levels?: Record<string, number>;
  player_levels?: Record<string, number>;
  hero_loadout?: {
    name: string;
    level?: number | null;
    equipment: string[];
    pet?: string | null;
    upgrading: boolean;
  }[];
  unlocked_equipment?: Record<string, string[]>;
}

export interface DeploymentStep {
  order: number;
  action: string;
  x?: number | null;
  y?: number | null;
  target_id?: string | null;
}
export interface EntryPoint {
  point: Point;
  label: string;
}
export interface TrapZone {
  polygon: Point[];
  label: string;
  uncertain: true;
}
export interface ThreatResponse {
  detection_id: string;
  response: string;
  deployment_orders: number[];
  explanation: string;
}

export interface AttackPlan {
  summary: string;
  entry: EntryPoint;
  funnel: string;
  funnel_points: Point[];
  priority_targets: string[];
  threat_responses: ThreatResponse[];
  deployment: DeploymentStep[];
  spell_timings: string[];
  possible_trap_zones: TrapZone[];
  troops_used: Record<string, number>;
  spells_used: Record<string, number>;
  cc_troops_used: Record<string, number>;
  cc_spells_used: Record<string, number>;
  heroes_used: string[];
  risks: string[];
  assumptions: string[];
  missing_info: string[];
  mode?: string;
  star_goal?: number;
  star_reasoning?: string;
  attack_style?: string;
  siege_used?: string | null;
  phases?: Phase[];
  live_calls?: LiveCall[];
  objection_responses?: ObjectionResponse[];
}

export interface UserRule {
  id: string;
  kind:
    | "hold_hero_for_war"
    | "never_use_troop"
    | "max_run_cost_usd"
    | "no_hero_upgrade_during_cwl"
    | "max_builders_on_category"
    | "farming_only"
    | "allowed_attack_styles";
  hero?: string | null;
  troop?: string | null;
  value?: number | null;
  enabled: boolean;
  category?: string | null;
  styles?: string[];
}

export interface RuleViolation {
  rule_id: string;
  message: string;
}

export interface CostSummary {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  usd: number;
  budget_usd: number;
  exceeded: boolean;
  includes_scout: boolean;
}

export type ReportStatus = "approved" | "rejected" | "needs_info" | "budget_exceeded";

export interface FinalReport {
  status: ReportStatus;
  plan?: AttackPlan | null;
  confidence: number;
  risks: string[];
  missing_info: string[];
  rule_violations: RuleViolation[];
  similar_past_runs: Record<string, unknown>[];
  cost?: CostSummary | null;
  explanation: string;
  labels: string[];
  game_data_verified: boolean;
  game_data_version?: string | null;
  validation_provisional: boolean;
  mode?: string | null;
  verifier?: VerifierReport | null;
  objections?: Objection[];
  critic_score?: number | null;
  rounds_used?: number;
  stop_reason?: string;
  hard_failures?: string[];
  human_decision?: "approved" | "rejected" | null;
}

export interface AgentEvent {
  run_id: string;
  agent: string;
  status: "started" | "completed" | "passed" | "failed" | "revision_requested" | "info";
  summary: string;
  payload?: Record<string, unknown> | null;
  ts: number;
}

export interface OverrideRecord {
  run_id?: string | null;
  action: string;
  detail: Record<string, unknown>;
  ts: number;
}

export interface HealthResponse {
  status: "ok";
  llm_provider: "mock" | "anthropic";
  llm_configured: boolean;
  config_error?: string | null;
  llm_model?: string | null;
  scout_mode: "llm" | "yolo" | "hybrid";
  yolo_available: boolean;
  scout_model?: Record<string, unknown> | null;
  game_data_verified: boolean;
  game_data_version?: string | null;
}

export interface ScoutResponse {
  scan_id: string;
  base_map: BaseMap;
  image_width: number;
  image_height: number;
  cost: CostSummary;
}

export interface VideoScoutResponse extends ScoutResponse {
  frame_t_s: number;
  duration_s: number;
  frames_sampled: number;
  frames_distinct: number;
  frame_sharpness: number;
  candidates: { t_s: number; sharpness: number }[];
}

export type RunState = "running" | "done" | "error";
export interface RunStatusResponse {
  run_id: string;
  state: RunState;
  report?: FinalReport | null;
  error?: string | null;
}

export type RunOverrideRequest =
  | { action: "reject_plan"; detail: { reason: string } }
  | { action: "edit_army"; detail: { army: ArmyInput } }
  | { action: "edit_detection"; detail: { detection?: Detection; delete_id?: string; rerun?: boolean } }
  | { action: "rerun_critic"; detail?: Record<string, never> }
  | { action: "budget_override"; detail?: Record<string, never> }
  | { action: "approve_plan"; detail?: { note?: string } }
  | { action: "edit_drop"; detail: { phase: number; drop: number; at: Point } }
  | { action: "edit_grid"; detail: { grid: GridCalibration } };

// Village
export interface Builder {
  name: string;
  minutes_remaining?: number | null;
  locked: boolean;
  source?: Source;
}
export interface Lab {
  minutes_remaining?: number | null;
  source?: Source;
}
export interface Hero {
  name: string;
  available: boolean;
  upgrading_minutes_remaining?: number | null;
  source?: Source;
}
export type CandidateCategory = "lab" | "hero" | "defense" | "economy" | "other" | "pet" | "equipment" | "wall";
export interface Candidate {
  id: string;
  name: string;
  category: CandidateCategory;
  hero?: string | null;
  uses?: "builder" | "lab" | "pet_house" | "blacksmith" | "none" | null;
  duration_minutes: number;
  cost: number;
  resource: string;
  priority?: number | null;
  source?: Source;
  target_level?: number | null;
  use_book?: boolean;
}
export interface VillageInput {
  builders: Builder[];
  lab: Lab;
  heroes: Hero[];
  war_start_in_minutes?: number | null;
  war_end_in_minutes?: number | null;
  war_source?: Source;
  candidates: Candidate[];
  resources: Record<string, number>;
  resources_source?: Source;
  horizon_minutes: number;
  rules: UserRule[];
  pet_house?: Lab | null;
  blacksmith?: Lab | null;
  town_hall?: number | null;
  war_windows?: TimeWindow[];
  cwl_windows?: TimeWindow[];
  raid_windows?: TimeWindow[];
  allow_hero_upgrade_during_war?: boolean;
  storage_caps?: Record<string, number>;
  income_per_hour?: Record<string, number>;
  magic_items?: Record<string, number>;
}
export interface ScheduleItem {
  candidate_id: string;
  name: string;
  category: string;
  slot: string;
  start_minute: number;
  finish_minute: number;
  reason: string;
  used_item?: string | null;
}
export interface SkippedItem {
  candidate_id: string;
  name: string;
  reason_code: string;
  reason: string;
}
export interface HeroDowntime {
  hero: string;
  start_minute: number;
  finish_minute: number;
  source: "in_progress" | "scheduled";
}
export interface VillagePlan {
  schedule: ScheduleItem[];
  skipped: SkippedItem[];
  hero_downtime: HeroDowntime[];
  warnings: string[];
  ledger?: LedgerRow[];
  conflicts?: string[];
  items_spent?: Record<string, number>;
}
export interface VillageReview {
  approved: boolean;
  problems: string[];
  risks: string[];
  missing_info: string[];
  explanation: string;
  labels: string[];
}
export interface VillageResponse {
  plan: VillagePlan;
  review: VillageReview;
  cost?: CostSummary | null;
}

// Advisor (D-17)
export interface CheckedStrategy {
  name: string;
  summary: string;
  entry_label: string;
  troops_used: Record<string, number>;
  spells_used: Record<string, number>;
  heroes_used: string[];
  counters: string[];
  risks: string[];
  valid: boolean;
  errors: string[];
  threat_coverage: number;
}
export interface CheckedArmy {
  name: string;
  troops: Record<string, number>;
  spells: Record<string, number>;
  rationale: string;
  counters: string[];
  tradeoffs: string[];
  valid: boolean;
  errors: string[];
  threat_coverage: number;
  housing_used: number;
  spell_space_used: number;
}
export interface AdviceReport {
  run_id: string;
  strategies: CheckedStrategy[];
  alternative_armies: CheckedArmy[];
  threats_total: number;
  assumptions: string[];
  labels: string[];
  game_data_verified: boolean;
  note: string;
  cost?: CostSummary | null;
}

export interface CachedDemo {
  cached: true;
  simulated?: boolean;
  base_map: BaseMap;
  army: ArmyInput;
  report: FinalReport;
  events: AgentEvent[];
  cost: CostSummary;
  provider: string;
  image_width?: number;
  image_height?: number;
}

// ---------------------------------------------------------------- WARROOM_RULES additions
export const BATTLE_MODES = [
  "farming",
  "ranked",
  "legend",
  "war",
  "cwl",
  "friendly",
  "builder_base",
  "capital_raid",
] as const;
export type BattleMode = (typeof BATTLE_MODES)[number];
export interface GridCalibration {
  top: Point;
  right: Point;
  bottom: Point;
  left: Point;
  source?: Source;
}
export interface Drop {
  unit: string;
  kind: "troop" | "hero" | "cc" | "siege";
  count: number;
  action: string;
  at: Point;
  to?: Point | null;
  /** Exact elapsed "m:ss" for the voice coach (verified inside the phase, R4.1). */
  at_time?: string | null;
}
export interface SpellCast {
  spell: string;
  at: Point;
  trigger: string;
  at_time?: string | null;
}
export interface Phase {
  name: string;
  start: string;
  end: string;
  drops: Drop[];
  spells: SpellCast[];
  abilities: { hero: string; trigger: string; at_time?: string | null }[];
}
export interface LiveCall {
  at: string;
  metric: string;
  op: string;
  value: number | boolean;
  target_id?: string | null;
  hero?: string | null;
  then: string;
}
export interface ObjectionResponse {
  objection_id: string;
  action: "fixed" | "justified";
  note: string;
}
export interface VerifierCheck {
  rule_id: string;
  title: string;
  status: "pass" | "fail" | "not_checked";
  detail: string;
}
export interface VerifierReport {
  passed: boolean;
  checks: VerifierCheck[];
}
export interface Objection {
  id: string;
  rule_id: string;
  severity: "major" | "minor";
  reason: string;
  required_change: string;
  past_run_id?: string | null;
}
export interface PlanExtras {
  mode: BattleMode;
  star_goal: number;
  star_reasoning: string;
  attack_style: string;
  siege_used?: string | null;
  phases: Phase[];
  live_calls: LiveCall[];
  objection_responses: ObjectionResponse[];
}
export interface ReportExtras {
  mode?: string | null;
  verifier?: VerifierReport | null;
  objections: Objection[];
  critic_score?: number | null;
  rounds_used: number;
  stop_reason: string;
  hard_failures: string[];
  human_decision?: "approved" | "rejected" | null;
}
export interface LiveCallResponse {
  elapsed_s: number;
  remaining_s: number;
  stars_now: number;
  calls: { at: string; fired: boolean; due: boolean; then: string; reason: string }[];
  advice: string[];
}
export interface HistoryItem {
  run_id: string;
  ts: number;
  th: number;
  entry_label: string;
  status: string;
  outcome?: string | null;
}
export interface RuleEntry {
  id: string;
  section: string;
  kind: string;
  text: string;
  enforced_by: string;
  status: string;
  note: string;
}
export interface GridOverlay {
  n: number;
  matrix: number[];
  footprints: { id: string; type: string; x: number; y: number; w: number; h: number; category: string }[];
  blocked: number[][];
  ranges: { id: string; type: string; cx: number; cy: number; range_max: number; range_min: number; targets: string }[];
  drops: { phase: number; drop: number; valid: boolean; reason: string }[];
  spell_radius: Record<string, number>;
}
export interface LayoutCheckResponse {
  slot: string;
  editable_now: boolean;
  applies: string;
  hard: VerifierCheck[];
  soft: VerifierCheck[];
  passed_hard: boolean;
}
export interface LedgerRow {
  resource: string;
  stock: number;
  income_per_hour: number;
  storage_cap?: number | null;
  total_cost: number;
  projected_end_balance: number;
  min_balance: number;
  notes: string[];
}
export interface TimeWindow {
  start: number;
  end: number;
  label?: string;
}
export interface WarScoreResponse {
  stars: Record<string, number>;
  destruction: Record<string, number>;
  winner: string;
  best_per_base: Record<string, { stars: number; destruction: number; attacker: string }>;
}
export interface LootResponse {
  available: boolean;
  estimate: Record<string, number>;
  notes: string[];
}

/* ---------------- Clash of Clans API auto-fill (R14; backend/app/coc_sync.py) */
export type HeroLoadout = NonNullable<ArmyInput["hero_loadout"]>[number];
export interface CocPlayerProfile {
  exp_level: number | null;
  trophies: number | null;
  best_trophies: number | null;
  war_stars: number | null;
  league: string | null;
  role: string | null;
  war_preference: string | null;
  clan: { tag: string; name: string; level: number | null } | null;
}
export interface CocArmyFill {
  source: "api";
  tag: string;
  name: string;
  town_hall: number;
  profile?: CocPlayerProfile;
  heroes_available: string[];
  hero_display_names: string[];
  hero_loadout: HeroLoadout[];
  player_levels: Record<string, number>;
  unlocked_equipment: Record<string, string[]>;
  notes: string[];
}
export interface CocWindow {
  start: number;
  end: number;
  label: string;
}
export interface CocVillageFill {
  source: "api";
  war_state: "none" | "preparation" | "battle";
  war_start_in_minutes: number | null;
  war_end_in_minutes: number | null;
  cwl_windows: CocWindow[];
  raid_windows: CocWindow[];
  gold_pass_ends_in_minutes: number | null;
  notes: string[];
}
export interface CocRosterMember {
  tag: string;
  name: string;
  town_hall: number;
  map_position: number;
  attacks_used: number;
  best_attack_against: { stars: number; destruction: number } | null;
}
export interface CocRosterSide {
  tag: string;
  name: string;
  stars: number;
  destruction: number;
  attacks: number;
}
export interface CocWarAttack {
  attacker: string;
  side: "us" | "them";
  target_base: string;
  stars: number;
  destruction: number;
}
export interface CocRoster {
  source: "api";
  kind: "war" | "cwl" | null;
  state: string;
  team_size?: number;
  attacks_per_member?: number;
  us?: CocRosterSide;
  them?: CocRosterSide;
  our_members?: CocRosterMember[];
  opponents?: CocRosterMember[];
  attacks?: CocWarAttack[];
  notes: string[];
}

export interface ScanLogItem {
  scan_id: string;
  ts: number;
  kind: "image" | "video";
  image_ok: boolean;
  detections: number;
  threats: number;
  unknown: number;
  scout_mode: string | null;
  width: number;
  height: number;
  image_available: boolean;
}

/* ---------------- Judges' demo kit (backend/app/demo_kit.py, D-43) */
export interface DemoKit {
  label: string;
  player: { name: string; town_hall: number; clan: string; note: string };
  army: ArmyInput;
  mode: string;
  village: VillageInput;
  live_states: {
    elapsed: string;
    destruction: number;
    th_alive: boolean;
    stars?: number;
    hero_hp?: Record<string, number>;
    defenses_alive?: string[];
  }[];
  war: { bases_per_side: number; attacks: CocWarAttack[] };
}
