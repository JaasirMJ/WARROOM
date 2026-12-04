import { Badge, ReportStatusBadge } from "../components/Badges";
import { CostCard } from "../components/ResultView";
import { Link } from "../lib/router";
import { loadJSON, useSession } from "../lib/session";
import type { VillageInput } from "../types/api";

interface SavedVillage {
  input: VillageInput;
  savedAt: number;
}

/** Informational alerts computed client-side from the last saved village input (no scheduler). */
function alertsFrom(saved: SavedVillage | null, now: number): string[] {
  if (!saved?.input) return [];
  const elapsed = Math.floor((now - saved.savedAt) / 60000);
  const left = (m: number | null | undefined) => (m == null ? 0 : Math.max(0, m - elapsed));
  const out: string[] = [];
  for (const b of saved.input.builders ?? []) {
    if (!b.locked && left(b.minutes_remaining) <= 180) out.push(`Builder ${b.name} is free within 3 hours.`);
  }
  if (left(saved.input.lab?.minutes_remaining) <= 180) out.push("The lab is free within 3 hours.");
  const ws = saved.input.war_start_in_minutes;
  if (ws != null && ws - elapsed >= 0 && ws - elapsed <= 1440) out.push("War starts within 24 hours.");
  return out;
}

export function Overview() {
  const { health, healthError, runs, lastCost, selectRun } = useSession();
  const alerts = alertsFrom(loadJSON<SavedVillage | null>("warroom.village", null), Date.now());
  return (
    <div className="page">
      <h1 className="page-title">Command Overview</h1>
      <div className="grid-3 overview-grid">
        <section className="card">
          <h2>System status</h2>
          {healthError && <p className="danger-text">Backend offline</p>}
          {!health && !healthError && <p className="loading">Checking backend…</p>}
          {health && (
            <ul className="status-list">
              <li>
                Provider <Badge tone={health.llm_provider === "mock" ? "special" : "info"}>{health.llm_provider}</Badge>
              </li>
              <li>
                LLM configured{" "}
                <Badge tone={health.llm_configured ? "success" : "danger"}>
                  {health.llm_configured ? "✔ yes" : "✖ no"}
                </Badge>
              </li>
              {health.llm_model && (
                <li>
                  Model <code>{health.llm_model}</code>
                </li>
              )}
              <li>
                Scout mode <Badge tone="special">{health.scout_mode}</Badge>
              </li>
              <li>
                Game data{" "}
                <Badge tone={health.game_data_verified ? "success" : "warning"}>
                  {health.game_data_verified ? "✔ verified" : "▲ unverified"}
                </Badge>
              </li>
            </ul>
          )}
        </section>
        <section className="card">
          <h2>Alerts</h2>
          {alerts.length === 0 ? (
            <p className="empty">No alerts. Plan your village to get builder, lab and war reminders.</p>
          ) : (
            <ul className="alert-list">
              {alerts.map((a) => (
                <li key={a}>
                  <Badge tone="warning">▲</Badge> {a}
                </li>
              ))}
            </ul>
          )}
          <p className="muted small">Informational only, from your last saved village input.</p>
        </section>
        <section className="card">
          <h2>Last cost</h2>
          {lastCost ? <CostCard cost={lastCost} /> : <p className="empty">No runs yet this session.</p>}
        </section>
      </div>
      <section className="card">
        <h2>Runs this session</h2>
        {runs.length === 0 ? (
          <p className="empty">
            No runs yet. <Link to="/battle">Plan an attack</Link> or <Link to="/village">plan upgrades</Link>.
          </p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Run</th>
                  <th>Status</th>
                  <th>Entry</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.run_id}>
                    <td>{new Date(r.ts).toLocaleTimeString()}</td>
                    <td>
                      <code>{r.run_id.slice(0, 8)}</code>
                    </td>
                    <td>
                      <ReportStatusBadge status={r.status} />
                    </td>
                    <td>{r.label}</td>
                    <td>
                      <Link to="/war-room" className="btn btn-secondary btn-sm" onNavigate={() => selectRun(r.run_id)}>
                        View events
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
