import { useCallback, useEffect, useRef, useState } from "react";
import { pollRun } from "../lib/polling";
import { useSession } from "../lib/session";
import type { AgentEvent, RunStatusResponse } from "../types/api";

/** Polls a run per spec 11 (1 s, stop on 404 / 3 network errors / 5 min / unmount) and records it in the session. */
export function useRunPoller() {
  const session = useSession();
  const [status, setStatus] = useState<RunStatusResponse | null>(null);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [polling, setPolling] = useState(false);
  const [pollMsg, setPollMsg] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setStatus(null);
    setEvents([]);
    setPollMsg(null);
    setPolling(false);
  }, []);

  const start = useCallback(
    async (id: string) => {
      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      setPolling(true);
      setPollMsg(null);
      const end = await pollRun(
        id,
        (s, ev) => {
          if (s) setStatus(s);
          setEvents(ev);
        },
        ctrl.signal,
      );
      if (ctrl.signal.aborted) return;
      setPolling(false);
      if (end.kind === "finished") {
        const r = end.status.report;
        session.recordRun({
          run_id: id,
          status: r?.status ?? end.status.state,
          ts: Date.now(),
          label: r?.plan?.entry.label ?? "no plan",
        });
        if (r?.cost) session.setLastCost(r.cost);
      } else if (end.kind !== "aborted") {
        setPollMsg(end.message);
      }
    },
    [session],
  );

  return { status, events, setEvents, polling, pollMsg, start, reset };
}
