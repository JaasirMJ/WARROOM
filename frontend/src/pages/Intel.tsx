import { useEffect, useState } from "react";
import { Badge, ReportStatusBadge } from "../components/Badges";
import { friendlyError } from "../lib/polling";
import { api } from "../services/api";
import { rosterToAttackLines } from "../lib/cocFill";
import type { CocRoster, HistoryItem, LootResponse, WarScoreResponse } from "../types/api";

export function History() {
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api
      .history()
      .then(setItems)
      .catch((e) => setErr(friendlyError(e)));
  }, []);
  return (
    <div className="page">
      <h1 className="page-title">Battle History</h1>
      <section className="card">
        <p className="muted small">
          Saved runs and the results you reported. Agents cite runs on bases with similar defense counts (R12.3).
        </p>
        {err && (
          <div className="banner banner-danger" role="alert">
            {err}
          </div>
        )}
        {!items && !err && <p className="loading">Loading…</p>}
        {items && items.length === 0 && <p className="empty">No runs saved yet.</p>}
        {items && items.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>TH</th>
                  <th>Entry</th>
                  <th>Status</th>
                  <th>Outcome</th>
                  <th>Run</th>
                </tr>
              </thead>
              <tbody>
                {items.map((h) => (
                  <tr key={h.run_id}>
                    <td>{new Date(h.ts * 1000).toLocaleString()}</td>
                    <td>{h.th}</td>
                    <td>{h.entry_label || "–"}</td>
                    <td>
                      <ReportStatusBadge status={h.status} />
                    </td>
                    <td>{h.outcome ?? <span className="muted">not reported</span>}</td>
                    <td>
                      <code>{h.run_id.slice(0, 8)}</code>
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

function RosterView({ roster }: { roster: CocRoster }) {
  if (!roster.kind || !roster.us || !roster.them) {
    return <p className="note">{roster.notes.join(" ") || "No war right now."}</p>;
  }
  return (
    <div className="roster">
      <p className="note">
        {roster.kind === "cwl" ? "CWL round" : "War"} ({roster.state}): {roster.us.name} {roster.us.stars}★{" "}
        {roster.us.destruction}% vs {roster.them.name} {roster.them.stars}★ {roster.them.destruction}%{" "}
        <Badge tone="info">src: api</Badge>
      </p>
      <table className="table small">
        <caption className="muted small">
          Enemy line-up: pick a target, then scout its base on the Battle page. Real attacks were copied into War score.
        </caption>
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col">Enemy</th>
            <th scope="col">TH</th>
            <th scope="col">Best hit on it</th>
          </tr>
        </thead>
        <tbody>
          {(roster.opponents ?? []).map((m) => (
            <tr key={m.tag}>
              <td>{m.map_position}</td>
              <td>{m.name}</td>
              <td>{m.town_hall}</td>
              <td>
                {m.best_attack_against
                  ? `${m.best_attack_against.stars}★ ${m.best_attack_against.destruction}%`
                  : "not attacked"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Intel() {
  const [tag, setTag] = useState("");
  const [clan, setClan] = useState("");
  const [cocOut, setCocOut] = useState<string | null>(null);
  const [cocErr, setCocErr] = useState<string | null>(null);
  const [roster, setRoster] = useState<CocRoster | null>(null);
  const [attacks, setAttacks] = useState("us,1,3,100\nthem,1,2,85\nthem,2,1,60");
  const [bases, setBases] = useState("2");
  const [score, setScore] = useState<WarScoreResponse | null>(null);
  const [loot, setLoot] = useState({ defender_th: "12", attacker_th: "12", gold: "", elixir: "", dark_elixir: "" });
  const [lootRes, setLootRes] = useState<LootResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const coc = (kind: "player" | "war" | "cwl", t: string) =>
    api
      .coc(kind, t)
      .then((r) => {
        setCocOut(JSON.stringify(r, null, 2));
        setCocErr(null);
      })
      .catch((e) => setCocErr(friendlyError(e)));

  function loadRoster() {
    api
      .cocRoster(clan)
      .then((r) => {
        setRoster(r);
        setCocErr(null);
        if (r.kind && r.team_size) {
          // real attacks so far go straight into the war-score box (R11)
          setAttacks(rosterToAttackLines(r));
          setBases(String(r.team_size));
        }
      })
      .catch((e) => setCocErr(friendlyError(e)));
  }

  function scoreWar() {
    const rows = attacks
      .split("\n")
      .map((l) => l.split(",").map((x) => x.trim()))
      .filter((r) => r.length >= 4);
    api
      .warScore({
        bases_per_side: Number(bases) || 1,
        attacks: rows.map((r, i) => ({
          attacker: `a${i + 1}`,
          side: r[0],
          target_base: r[1],
          stars: Number(r[2]),
          destruction: Number(r[3]),
        })),
      })
      .then((r) => {
        setScore(r);
        setErr(null);
      })
      .catch((e) => setErr(friendlyError(e)));
  }
  function estimate() {
    const storages = Object.fromEntries(
      (["gold", "elixir", "dark_elixir"] as const).filter((k) => loot[k]).map((k) => [k, Number(loot[k])]),
    );
    api
      .loot({ defender_th: Number(loot.defender_th), attacker_th: Number(loot.attacker_th), storages })
      .then((r) => {
        setLootRes(r);
        setErr(null);
      })
      .catch((e) => setErr(friendlyError(e)));
  }

  return (
    <div className="page">
      <h1 className="page-title">Intel</h1>
      {err && (
        <div className="banner banner-danger" role="alert">
          {err}
        </div>
      )}
      <div className="grid-3 overview-grid">
        <section className="card">
          <h2>Clash of Clans API</h2>
          <p className="muted small">
            Official API (needs COC_API_TOKEN on the backend). Fills player levels and war windows; it does not give
            enemy layouts.
          </p>
          <label className="field">
            <span>Player tag</span>
            <input className="input" value={tag} placeholder="#2PP" onChange={(e) => setTag(e.target.value)} />
          </label>
          <div className="actions">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!tag}
              onClick={() => coc("player", tag)}
            >
              Get player levels
            </button>
          </div>
          <label className="field">
            <span>Clan tag</span>
            <input className="input" value={clan} placeholder="#CLAN" onChange={(e) => setClan(e.target.value)} />
          </label>
          <div className="actions">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!clan}
              onClick={() => coc("war", clan)}
            >
              Current war
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!clan}
              onClick={() => coc("cwl", clan)}
            >
              CWL state
            </button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={!clan} onClick={loadRoster}>
              War roster
            </button>
          </div>
          {roster && <RosterView roster={roster} />}
          {cocErr && (
            <div className="banner banner-warning" role="alert">
              {cocErr}
            </div>
          )}
          {cocOut && (
            <details className="tl-payload" open>
              <summary>
                API result <Badge tone="info">src: api</Badge>
              </summary>
              <pre>{cocOut}</pre>
            </details>
          )}
        </section>
        <section className="card">
          <h2>War score (R11)</h2>
          <p className="muted small">
            One attack per line: side (us/them), base, stars, destruction %. Only the best attack per base counts.
          </p>
          <textarea
            className="input"
            rows={5}
            value={attacks}
            onChange={(e) => setAttacks(e.target.value)}
            aria-label="War attacks"
          />
          <label className="field">
            <span>Bases per side</span>
            <input
              className="input input-num"
              type="number"
              min={1}
              value={bases}
              onChange={(e) => setBases(e.target.value)}
            />
          </label>
          <div className="actions">
            <button type="button" className="btn btn-primary btn-sm" onClick={scoreWar}>
              Score war
            </button>
          </div>
          {score && (
            <p>
              <Badge tone={score.winner === "us" ? "success" : score.winner === "them" ? "danger" : "warning"}>
                winner: {score.winner}
              </Badge>{" "}
              us {score.stars.us}★ / {score.destruction.us}% · them {score.stars.them}★ / {score.destruction.them}%
            </p>
          )}
        </section>
        <section className="card">
          <h2>Loot estimate (R6)</h2>
          <div className="grid-2">
            <label className="field">
              <span>Defender TH</span>
              <input
                className="input input-num"
                type="number"
                value={loot.defender_th}
                onChange={(e) => setLoot({ ...loot, defender_th: e.target.value })}
              />
            </label>
            <label className="field">
              <span>Your TH</span>
              <input
                className="input input-num"
                type="number"
                value={loot.attacker_th}
                onChange={(e) => setLoot({ ...loot, attacker_th: e.target.value })}
              />
            </label>
          </div>
          {(["gold", "elixir", "dark_elixir"] as const).map((k) => (
            <label className="field" key={k}>
              <span>{k.replace("_", " ")} in storages</span>
              <input
                className="input input-num"
                type="number"
                min={0}
                value={loot[k]}
                onChange={(e) => setLoot({ ...loot, [k]: e.target.value })}
              />
            </label>
          ))}
          <div className="actions">
            <button type="button" className="btn btn-primary btn-sm" onClick={estimate}>
              Estimate
            </button>
          </div>
          {lootRes &&
            (lootRes.available ? (
              <p>
                {Object.entries(lootRes.estimate)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(" · ")}
              </p>
            ) : (
              <div className="banner banner-warning" role="status">
                {lootRes.notes.join(" ")}
              </div>
            ))}
        </section>
      </div>
    </div>
  );
}
