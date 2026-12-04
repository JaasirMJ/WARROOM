import { useEffect, useState } from "react";
import { Badge } from "../components/Badges";
import { Timeline } from "../components/Timeline";
import { friendlyError } from "../lib/polling";
import { useSession } from "../lib/session";
import { api, ApiError } from "../services/api";
import type { AgentEvent, OverrideRecord } from "../types/api";

export function WarRoom() {
  const { runs, selectedRun, selectRun } = useSession();
  const [manualId, setManualId] = useState("");
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [overrides, setOverrides] = useState<OverrideRecord[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const runId = selectedRun;

  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function load() {
      try {
        const [ev, ov] = await Promise.all([
          runId ? api.events(runId) : Promise.resolve([] as AgentEvent[]),
          api.overrides(runId ?? undefined),
        ]);
        if (stop) return;
        setEvents(ev);
        setOverrides(ov);
        setErr(null);
        if (runId) {
          const st = await api.run(runId);
          if (!stop && st.state === "running") timer = setTimeout(load, 2000);
        }
      } catch (e) {
        if (stop) return;
        setErr(
          e instanceof ApiError && e.status === 404
            ? "This run is no longer available (the backend restarted)."
            : friendlyError(e),
        );
      }
    }
    void load();
    return () => {
      stop = true;
      if (timer) clearTimeout(timer);
    };
  }, [runId]);

  return (
    <div className="page">
      <h1 className="page-title">Agent War Room</h1>
      <section className="card">
        <div className="runpick">
          <label className="field">
            <span>Run</span>
            <select className="input" value={runId ?? ""} onChange={(e) => selectRun(e.target.value || null)}>
              <option value="">All overrides (no run)</option>
              {runs.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.run_id.slice(0, 8)} · {r.status}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>…or paste a run id</span>
            <div className="row-inputs">
              <input className="input" value={manualId} onChange={(e) => setManualId(e.target.value)} />
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={!manualId.trim()}
                onClick={() => selectRun(manualId.trim())}
              >
                Open
              </button>
            </div>
          </label>
        </div>
        {err && (
          <div className="banner banner-danger" role="alert">
            {err}
          </div>
        )}
      </section>
      <div className="battle-layout">
        <section className="card">
          <h2>Event timeline</h2>
          {runId ? <Timeline events={events} /> : <p className="empty">Pick a run to see its agents' real outputs.</p>}
        </section>
        <section className="card">
          <h2>Override log</h2>
          {overrides.length === 0 ? (
            <p className="empty">No overrides logged{runId ? " for this run" : ""}.</p>
          ) : (
            <ol className="timeline">
              {[...overrides].reverse().map((o, i) => (
                <li key={`${o.ts}-${i}`} className="tl-item tl-info">
                  <div className="tl-head">
                    <Badge tone="special">◆ {o.action.replace(/_/g, " ")}</Badge>
                    <time className="muted small">{new Date(o.ts * 1000).toLocaleString()}</time>
                    {o.run_id ? (
                      <code className="small">{o.run_id.slice(0, 8)}</code>
                    ) : (
                      <span className="muted small">village</span>
                    )}
                  </div>
                  <details className="tl-payload">
                    <summary>detail</summary>
                    <pre>{JSON.stringify(o.detail, null, 2)}</pre>
                  </details>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    </div>
  );
}
