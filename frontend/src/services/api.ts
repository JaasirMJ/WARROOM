import type {
  AttackPlan,
  BaseMap,
  CocArmyFill,
  CocRoster,
  CocVillageFill,
  DemoKit,
  ScanLogItem,
  GridOverlay,
  HistoryItem,
  LayoutCheckResponse,
  LiveCallResponse,
  LootResponse,
  RuleEntry,
  WarScoreResponse,
} from "../types/api";
import type {
  AdviceReport,
  AgentEvent,
  AnalyzeBody,
  CachedDemoT,
  CostSummary,
  HealthResponse,
  OverrideRecord,
  RunOverrideRequest,
  RunStatusResponse,
  ScoutResponse,
  UserRule,
  VideoScoutResponse,
  VillageInput,
  VillageResponse,
} from "./apiTypes";

export interface LiveState {
  elapsed: string;
  destruction: number;
  th_alive: boolean;
  stars?: number | null;
  hero_hp?: Record<string, number>;
  defenses_alive?: string[];
}

export const API_URL: string = (import.meta.env?.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

/** Error carrying the HTTP status; status 0 means the backend could not be reached. */
export class ApiError extends Error {
  status: number;
  details?: unknown[];
  constructor(status: number, message: string, details?: unknown[]) {
    super(message);
    this.status = status;
    this.details = details;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(API_URL + path, init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the WARROOM backend. Is it running on " + API_URL + "?");
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let details: unknown[] | undefined;
    try {
      const body = await res.json();
      if (body && typeof body.error === "string") msg = body.error;
      if (body && Array.isArray(body.details)) details = body.details;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, msg, details);
  }
  return (await res.json()) as T;
}

function json(method: string, body: unknown, signal?: AbortSignal): RequestInit {
  return { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal };
}

function upload(file: File): RequestInit {
  const fd = new FormData();
  fd.append("file", file);
  return { method: "POST", body: fd };
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  scout: (file: File) => request<ScoutResponse>("/battle/scout", upload(file)),
  scoutVideo: (file: File) => request<VideoScoutResponse>("/battle/scout-video", upload(file)),
  scanImageUrl: (scanId: string) => `${API_URL}/scans/${encodeURIComponent(scanId)}/image`,
  analyze: (body: AnalyzeBody) => request<{ run_id: string }>("/battle/analyze", json("POST", body)),
  run: (id: string, signal?: AbortSignal) => request<RunStatusResponse>(`/runs/${encodeURIComponent(id)}`, { signal }),
  events: (id: string, signal?: AbortSignal) =>
    request<AgentEvent[]>(`/runs/${encodeURIComponent(id)}/events`, { signal }),
  cost: (id: string) => request<CostSummary>(`/runs/${encodeURIComponent(id)}/cost`),
  override: (id: string, body: RunOverrideRequest) =>
    request<{ run_id: string; state: string }>(`/runs/${encodeURIComponent(id)}/override`, json("POST", body)),
  advise: (id: string) => request<AdviceReport>(`/runs/${encodeURIComponent(id)}/advise`, { method: "POST" }),
  overrides: (runId?: string) =>
    request<OverrideRecord[]>("/overrides" + (runId ? `?run_id=${encodeURIComponent(runId)}` : "")),
  logOverride: (builder: string, locked: boolean) =>
    request<{ ok: true }>("/overrides/log", json("POST", { action: "lock_builder", detail: { builder, locked } })),
  getRules: () => request<UserRule[]>("/profile/rules"),
  putRules: (rules: UserRule[]) => request<UserRule[]>("/profile/rules", json("PUT", rules)),
  village: (v: VillageInput) => request<VillageResponse>("/village/plan", json("POST", v)),
  demo: (name: string) => request<CachedDemoT>(`/demo/${encodeURIComponent(name)}`),
  liveCall: (id: string, state: LiveState) =>
    request<LiveCallResponse>(`/runs/${encodeURIComponent(id)}/live-call`, json("POST", state)),
  outcome: (
    id: string,
    body: { text?: string; stars?: number | null; destruction?: number | null; what_failed?: string },
  ) => request<{ ok: true }>(`/runs/${encodeURIComponent(id)}/outcome`, json("POST", body)),
  history: () => request<HistoryItem[]>("/history"),
  catalog: () => request<RuleEntry[]>("/rules/catalog"),
  toggleRule: (rule_id: string, enabled: boolean) =>
    request<{ ok: true }>("/overrides/log", json("POST", { action: "toggle_rule", detail: { rule_id, enabled } })),
  gridOverlay: (base_map: BaseMap, plan?: AttackPlan | null) =>
    request<GridOverlay>("/grid/overlay", json("POST", { base_map, plan: plan ?? null })),
  layoutCheckBase: (body: {
    base_map: BaseMap;
    town_hall?: number | null;
    slot: string;
    war_state: string;
    farming: boolean;
  }) => request<LayoutCheckResponse>("/layout/check-base", json("POST", body)),
  loot: (body: unknown) => request<LootResponse>("/loot/estimate", json("POST", body)),
  warScore: (body: unknown) => request<WarScoreResponse>("/war/score", json("POST", body)),
  coc: (kind: "player" | "war" | "cwl", tag: string) =>
    request<Record<string, unknown>>(`/coc/${kind}/${encodeURIComponent(tag)}`),
  cocArmy: (playerTag: string) => request<CocArmyFill>(`/coc/army/${encodeURIComponent(playerTag)}`),
  cocVillage: (clanTag: string) => request<CocVillageFill>(`/coc/village/${encodeURIComponent(clanTag)}`),
  demoKit: () => request<DemoKit>("/demo-kit"),
  demoBaseUrl: `${API_URL}/demo-kit/base.png`,
  scans: (limit = 20) => request<ScanLogItem[]>(`/scans?limit=${limit}`),
  cocRoster: (clanTag: string) => request<CocRoster>(`/coc/roster/${encodeURIComponent(clanTag)}`),
};
