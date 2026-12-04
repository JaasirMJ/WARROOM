// Session state shared between pages, plus safe localStorage helpers.
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import type { CostSummary, HealthResponse } from "../types/api";

export interface SessionRun {
  run_id: string;
  status: string;
  ts: number;
  label: string;
}

interface Session {
  runs: SessionRun[];
  lastCost: CostSummary | null;
  health: HealthResponse | null;
  healthError: string | null;
  selectedRun: string | null;
  recordRun: (r: SessionRun) => void;
  setLastCost: (c: CostSummary | null) => void;
  setHealth: (h: HealthResponse | null, err: string | null) => void;
  selectRun: (id: string | null) => void;
}

const Ctx = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [runs, setRuns] = useState<SessionRun[]>([]);
  const [lastCost, setLastCost] = useState<CostSummary | null>(null);
  const [health, setH] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [selectedRun, selectRun] = useState<string | null>(null);
  const recordRun = useCallback((r: SessionRun) => {
    setRuns((prev) => [r, ...prev.filter((x) => x.run_id !== r.run_id)].slice(0, 20));
    selectRun(r.run_id);
  }, []);
  const setHealth = useCallback((h: HealthResponse | null, err: string | null) => {
    setH(h);
    setHealthError(err);
  }, []);
  const value = useMemo(
    () => ({ runs, lastCost, health, healthError, selectedRun, recordRun, setLastCost, setHealth, selectRun }),
    [runs, lastCost, health, healthError, selectedRun, recordRun, setHealth],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession must be used inside SessionProvider");
  return s;
}

export function loadJSON<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function saveJSON(key: string, value: unknown): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage unavailable: fine, it is only a convenience */
  }
}
