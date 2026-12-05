import { useEffect, useState } from "react";
import { Badge, ReportStatusBadge } from "../components/Badges";
import { CostCard } from "../components/ResultView";
import { friendlyError } from "../lib/polling";
import { scheduleLines, upgradeHints, windowsNow } from "../lib/profile";
import { Link } from "../lib/router";
import { loadJSON, useSession } from "../lib/session";
import { api } from "../services/api";
import type { AgentEvent, HistoryItem, ScanLogItem, VillageInput, VillageResponse } from "../types/api";
import { Login } from "./Login";

interface SavedVillage {
  input: VillageInput;
  savedAt: number;
}

/** Informational alerts computed client-side from the last saved village input (no scheduler). */
export function alertsFrom(saved: SavedVillage | null, now: number): string[] {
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

function PlayerCard() {
  const { profile, setProfile } = useSession();
  const p = profile?.player;
  return (
    <section className="card">
      <h2>{p ? p.name : "Guest"}</h2>
      {p ? (
        <>
          <p>
            <Badge tone="info">src: api</Badge> <code>{p.tag}</code> · Town Hall <strong>{p.town_hall}</strong>
            {p.profile?.league ? ` · ${p.profile.league}` : ""}
          </p>
          <ul className="status-list">
            {p.profile?.clan && (
              <li>
                Clan <strong>{p.profile.clan.name}</strong> <code>{p.profile.clan.tag}</code>
              </li>
            )}
            {p.profile?.trophies != null && <li>Trophies {p.profile.trophies}</li>}
            {p.profile?.war_stars != null && <li>War stars {p.profile.war_stars}</li>}
            <li>
              Heroes:{" "}
              {p.hero_loadout.length
                ? p.hero_loadout
                    .map(
                      (h) =>
                        `${h.name.replace(/_/g, " ")} ${h.level ?? ""}${h.equipment.length ? ` (${h.equipment.join(", ").replace(/_/g, " ")})` : ""}`,
                    )
                    .join(" · ")
                : "none yet"}
            </li>
          </ul>
          {profile?.warnings.map((w) => (
            <p key={w} className="note">
              {w}
            </p>
          ))}
          <p className="muted small">Loaded {new Date(profile!.loadedAt).toLocaleString()}.</p>
        </>
      ) : (
        <p className="empty">You are using WARROOM as a guest: type your army and village in yourself.</p>
      )}
      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setProfile(null)}>
        {p ? "Switch player / reload" : "Sign in with a player tag"}
      </button>
    </section>
  );
}

function LayoutCard() {
  return (
    <section className="card">
      <h2>Your base layout</h2>
      <p>
        The Clash of Clans API does not share base layouts, so WARROOM reads yours from a screenshot or a short screen
        recording, the same way it reads enemy bases.
      </p>
      <ol className="small">
        <li>
          Open <Link to="/battle">Scout &amp; Plan</Link> and upload a screenshot of <em>your own</em> village.
        </li>
        <li>
          Check the markers, then use &ldquo;Review this as my own base&rdquo; for coverage, Town Hall and trap-path
          checks (R8).
        </li>
      </ol>
    </section>
  );
}

function EconomyCard() {
  const { profile } = useSession();
  const now = Date.now();
  const v = profile?.village ? windowsNow(profile.village, profile.loadedAt, now) : null;
  const plan = loadJSON<{ response: VillageResponse; savedAt: number } | null>("warroom.villagePlan", null);
  const alerts = alertsFrom(loadJSON<SavedVillage | null>("warroom.village", null), now);
  return (
    <section className="card">
      <h2>Upgrade &amp; Economy Planning</h2>
      {v ? (
        <ul className="status-list">
          {scheduleLines(v).map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      ) : (
        <p className="muted small">Sign in to load your clan&apos;s war, CWL and Raid Weekend schedule.</p>
      )}
      {upgradeHints(v).map((h) => (
        <p key={h} className="note">
          {h}
        </p>
      ))}
      <h3>Alerts</h3>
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
      {plan && (
        <p className="small">
          Last plan ({new Date(plan.savedAt).toLocaleString()}): {plan.response.plan.schedule.length} scheduled,{" "}
          {plan.response.plan.skipped.length} held or skipped, reviewer{" "}
          {plan.response.review.approved ? "approved" : "rejected"}.
        </p>
      )}
      <Link to="/village" className="btn btn-secondary btn-sm">
        Open Village Mode
      </Link>
    </section>
  );
}

function WarRoomGlimpse() {
  const { runs, selectedRun, selectRun } = useSession();
  const runId = selectedRun ?? runs[0]?.run_id ?? null;
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!runId) return;
    let live = true;
    api
      .events(runId)
      .then((e) => {
        if (!live) return;
        setEvents(e);
        setErr(null);
      })
      .catch((e) => {
        if (live) setErr(friendlyError(e));
      });
    return () => {
      live = false;
    };
  }, [runId]);
  return (
    <section className="card">
      <h2>War Room glimpse</h2>
      {!runId ? (
        <p className="empty">No battle run yet this session.</p>
      ) : err ? (
        <p className="note">{err}</p>
      ) : (
        <ol className="glimpse">
          {events.slice(-6).map((e, i) => (
            <li key={`${e.ts}-${i}`}>
              <strong>{e.agent}</strong>{" "}
              <Badge tone={e.status.includes("fail") || e.status.includes("reject") ? "danger" : "info"}>
                {e.status.replace(/_/g, " ")}
              </Badge>{" "}
              <span className="muted small">{e.summary}</span>
            </li>
          ))}
        </ol>
      )}
      <Link to="/war-room" className="btn btn-secondary btn-sm" onNavigate={() => runId && selectRun(runId)}>
        Open the War Room
      </Link>
    </section>
  );
}

function BattleHistoryCard() {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  useEffect(() => {
    api
      .history()
      .then(setItems)
      .catch(() => setItems([]));
  }, []);
  return (
    <section className="card">
      <h2>Battle history</h2>
      {items === null ? (
        <p className="loading">Loading…</p>
      ) : items.length === 0 ? (
        <p className="empty">No saved battle runs yet.</p>
      ) : (
        <ul className="history-list">
          {items.slice(0, 5).map((h) => (
            <li key={h.run_id}>
              <ReportStatusBadge status={h.status} /> TH{h.th} · {h.entry_label || "no plan"} ·{" "}
              <span className="muted small">{h.outcome ?? "outcome not reported"}</span>
            </li>
          ))}
        </ul>
      )}
      <Link to="/history" className="btn btn-ghost btn-sm">
        Full history
      </Link>
    </section>
  );
}

function ScanHistoryCard() {
  const [items, setItems] = useState<ScanLogItem[] | null>(null);
  useEffect(() => {
    api
      .scans(5)
      .then(setItems)
      .catch(() => setItems([]));
  }, []);
  return (
    <section className="card">
      <h2>Scan history</h2>
      {items === null ? (
        <p className="loading">Loading…</p>
      ) : items.length === 0 ? (
        <p className="empty">No scans yet. Upload a base in Battle Mode.</p>
      ) : (
        <ul className="history-list">
          {items.map((s) => (
            <li key={s.scan_id}>
              {new Date(s.ts * 1000).toLocaleString()} · {s.kind} · {s.detections} buildings, {s.threats} threats
              {s.unknown ? `, ${s.unknown} unsure` : ""}{" "}
              {!s.image_ok && <Badge tone="warning">needs a clearer image</Badge>}
              {!s.image_available && <span className="muted small"> (image cleared on restart)</span>}
            </li>
          ))}
        </ul>
      )}
      <p className="muted small">Only scan details are saved; screenshots are never written to disk.</p>
    </section>
  );
}

function StatusCard() {
  const { health, healthError, lastCost } = useSession();
  return (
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
          <li>
            Game data{" "}
            <Badge tone={health.game_data_verified ? "success" : "warning"}>
              {health.game_data_verified ? "✔ verified" : "▲ unverified"}
            </Badge>
          </li>
        </ul>
      )}
      <h3>Last cost</h3>
      {lastCost ? <CostCard cost={lastCost} /> : <p className="empty">No runs yet this session.</p>}
    </section>
  );
}

function SessionRuns() {
  const { runs, selectRun } = useSession();
  return (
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
  );
}

/** Main dashboard: the signed-in player, their economy plan, and a glimpse of everything Battle Mode did. */
export function Home() {
  const { profile } = useSession();
  if (!profile) return <Login />;
  return (
    <div className="page">
      <h1 className="page-title">{profile.player ? `Commander ${profile.player.name}` : "Command dashboard"}</h1>
      <div className="grid-3 overview-grid">
        <PlayerCard />
        <EconomyCard />
        <LayoutCard />
      </div>
      <div className="grid-3 overview-grid">
        <WarRoomGlimpse />
        <BattleHistoryCard />
        <ScanHistoryCard />
      </div>
      <div className="grid-3 overview-grid">
        <StatusCard />
      </div>
      <SessionRuns />
    </div>
  );
}
