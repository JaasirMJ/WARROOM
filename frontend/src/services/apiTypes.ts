// Re-exports used by the API client, plus request bodies.
import type { ArmyInput, BaseMap, CachedDemo, UserRule } from "../types/api";

export type {
  AdviceReport,
  AgentEvent,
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
} from "../types/api";

export interface AnalyzeBody {
  scan_id?: string | null;
  base_map: BaseMap;
  army: ArmyInput;
  mode?: string;
  budget_override?: boolean;
  rules?: UserRule[] | null;
}

export type CachedDemoT = CachedDemo;
