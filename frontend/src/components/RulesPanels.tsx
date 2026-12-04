import { useEffect, useRef, useState } from "react";
import { friendlyError } from "../lib/polling";
import { api } from "../services/api";
import type {
  AttackPlan,
  BaseMap,
  FinalReport,
  LayoutCheckResponse,
  LiveCallResponse,
  VerifierCheck,
} from "../types/api";
import { Badge, type Tone } from "./Badges";

const STATUS_TONE: Record<VerifierCheck["status"], Tone> = { pass: "success", fail: "danger", not_checked: "muted" };
const STATUS_ICON: Record<VerifierCheck["status"], string> = { pass: "✔", fail: "✖", not_checked: "–" };

export function Checklist({ checks }: { checks: VerifierCheck[] }) {
  return (
    <ul className="checklist">
      {checks.map((c, i) => (
        <li key={`${c.rule_id}-${i}`}>
          <Badge tone={STATUS_TONE[c.status]}>
            {STATUS_ICON[c.status]} {c.status.replace("_", " ")}
          </Badge>
          <code>{c.rule_id}</code>
          <span>
            <strong>{c.title}.</strong> <span className="muted small">{c.detail}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function RunLog({ report }: { report: FinalReport }) {
  return (
    <div className="runlog" aria-label="Run log">
      <span>Rounds: {report.rounds_used ?? 0}</span>
      {report.critic_score != null && <span>Critic score: {report.critic_score}/100</span>}
      {report.cost && (
        <span>
          Cost: ${report.cost.usd.toFixed(4)} · {report.cost.calls} calls
        </span>
      )}
      <span>
        Stop reason:{" "}
        <Badge tone={report.status === "approved" ? "success" : "warning"}>{report.stop_reason || report.status}</Badge>
      </span>
      {report.mode && <Badge tone="info">mode: {report.mode}</Badge>}
      {report.human_decision && <Badge tone="success">✔ human {report.human_decision}</Badge>}
    </div>
  );
}

export function VerifierPanel({ report }: { report: FinalReport }) {
  if (!report.verifier) return null;
  const fails = report.verifier.checks.filter((c) => c.status === "fail").length;
  return (
    <section className="list-block">
      <h4>
        Verifier: HARD rules{" "}
        {fails ? <Badge tone="danger">✖ {fails} failed</Badge> : <Badge tone="success">✔ all passed</Badge>}
      </h4>
      <Checklist checks={report.verifier.checks} />
    </section>
  );
}

export function CriticPanel({ report }: { report: FinalReport }) {
  const objs = report.objections ?? [];
  const replies = new Map((report.plan?.objection_responses ?? []).map((r) => [r.objection_id, r]));
  if (!objs.length && !replies.size) return null;
  return (
    <section className="list-block">
      <h4>Critic objections &amp; Planner replies</h4>
      {objs.length === 0 && (
        <p className="empty">No open objections. The planner answered {replies.size} from earlier rounds.</p>
      )}
      {objs.map((o) => (
        <div className="objection" key={o.id}>
          <div className="badge-row">
            <Badge tone={o.severity === "major" ? "danger" : "warning"}>{o.severity}</Badge>
            <code>{o.rule_id}</code>
            {o.past_run_id && <Badge tone="special">past run {o.past_run_id.slice(0, 8)}</Badge>}
          </div>
          <div>{o.reason}</div>
          {o.required_change && <div className="muted small">Required: {o.required_change}</div>}
          {replies.get(o.id) && (
            <div className="reply">
              Planner ({replies.get(o.id)!.action}): {replies.get(o.id)!.note}
            </div>
          )}
        </div>
      ))}
      {[...replies.values()]
        .filter((r) => !objs.some((o) => o.id === r.objection_id))
        .map((r) => (
          <div className="objection" key={`r-${r.objection_id}`}>
            <code>{r.objection_id}</code> <Badge tone="success">{r.action}</Badge>
            <div className="reply">Planner: {r.note}</div>
          </div>
        ))}
    </section>
  );
}

export function PhasesView({ plan }: { plan: AttackPlan }) {
  const phases = plan.phases ?? [];
  if (!phases.length) return null;
  return (
    <section className="list-block">
      <h4>
        Timed phases · goal {plan.star_goal ?? 3}★ {plan.attack_style ? `· ${plan.attack_style}` : ""}
      </h4>
      {plan.star_reasoning && <p className="small">Why: {plan.star_reasoning}</p>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Phase</th>
              <th>Time</th>
              <th>Drops</th>
              <th>Spells / abilities</th>
            </tr>
          </thead>
          <tbody>
            {phases.map((ph, i) => (
              <tr key={i}>
                <td>
                  <strong>{ph.name}</strong>
                </td>
                <td>
                  {ph.start}–{ph.end}
                </td>
                <td className="small">
                  {ph.drops.map((d) => `${d.count}× ${d.unit} (${d.action})`).join(", ") || "–"}
                </td>
                <td className="small">
                  {[
                    ...ph.spells.map((s) => `${s.spell}: ${s.trigger}`),
                    ...ph.abilities.map((a) => `${a.hero} ability: ${a.trigger}`),
                  ].join("; ") || "–"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(plan.live_calls ?? []).length > 0 && (
        <ul className="small">
          {(plan.live_calls ?? []).map((c, i) => (
            <li key={i}>
              At {c.at}: if {c.metric}
              {c.target_id ? ` (${c.target_id})` : ""}
              {c.hero ? ` (${c.hero})` : ""} {c.op} {String(c.value)} → {c.then}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

/** Live raid calls (R10.2): the player starts the clock at first deploy and taps the state. Advice only. */
export function LiveCallPanel({ runId, plan, base }: { runId: string; plan: AttackPlan; base: BaseMap | null }) {
  const [elapsed, setElapsed] = useState(0);
  const [running, setRunning] = useState(false);
  const [destruction, setDestruction] = useState(0);
  const [thAlive, setThAlive] = useState(true);
  const [heroHp, setHeroHp] = useState<Record<string, number>>({});
  const keyDefs = (base?.detections ?? []).filter((d) =>
    ["inferno_tower", "eagle_artillery", "scattershot", "air_defense"].includes(d.type),
  );
  const [alive, setAlive] = useState<string[]>(keyDefs.map((d) => d.id));
  const [res, setRes] = useState<LiveCallResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    if (!running) return;
    timer.current = setInterval(() => setElapsed((e) => Math.min(180, e + 1)), 1000);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [running]);
  useEffect(() => {
    if (elapsed >= 180) setRunning(false);
  }, [elapsed]);
  useEffect(() => {
    if (elapsed === 0 && !running) return;
    if (elapsed % 5 !== 0 && running) return;
    api
      .liveCall(runId, {
        elapsed: fmt(elapsed),
        destruction,
        th_alive: thAlive,
        hero_hp: heroHp,
        defenses_alive: alive,
      })
      .then((r) => {
        setRes(r);
        setErr(null);
      })
      .catch((e) => setErr(friendlyError(e)));
  }, [elapsed, destruction, thAlive, heroHp, alive, running, runId]);

  return (
    <section className="card">
      <div className="card-title-row">
        <h3>Live raid calls</h3>
        <span className="clock" aria-live="off">
          {fmt(Math.max(0, 180 - elapsed))}
        </span>
      </div>
      <p className="muted small">
        Start the clock when your first troop or spell lands, then tap what you see. WARROOM never reads or touches the
        game.
      </p>
      <div className="actions" style={{ justifyContent: "flex-start" }}>
        <button type="button" className="btn btn-primary btn-sm" onClick={() => setRunning((r) => !r)}>
          {running ? "Pause" : elapsed ? "Resume" : "Start battle clock"}
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={() => {
            setRunning(false);
            setElapsed(0);
            setRes(null);
          }}
        >
          Reset
        </button>
      </div>
      <div className="grid-2">
        <label className="field">
          <span>Destruction {destruction}%</span>
          <input
            type="range"
            min={0}
            max={100}
            value={destruction}
            onChange={(e) => setDestruction(Number(e.target.value))}
          />
        </label>
        <label className="field-inline">
          <input type="checkbox" checked={thAlive} onChange={(e) => setThAlive(e.target.checked)} /> Town Hall still
          standing
        </label>
      </div>
      {(plan.heroes_used ?? []).map((h) => (
        <label className="field" key={h}>
          <span>{h} HP %</span>
          <input
            className="input input-num"
            type="number"
            min={0}
            max={100}
            value={heroHp[h] ?? ""}
            onChange={(e) => setHeroHp({ ...heroHp, [h]: Number(e.target.value) })}
          />
        </label>
      ))}
      {keyDefs.length > 0 && (
        <fieldset className="fieldset">
          <legend>Key defenses still standing</legend>
          <div className="layer-toggles">
            {keyDefs.map((d) => (
              <label className="field-inline" key={d.id}>
                <input
                  type="checkbox"
                  checked={alive.includes(d.id)}
                  onChange={(e) => setAlive(e.target.checked ? [...alive, d.id] : alive.filter((x) => x !== d.id))}
                />{" "}
                {d.id}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {err && (
        <div className="banner banner-danger" role="alert">
          {err}
        </div>
      )}
      {res && (
        <>
          <p aria-live="polite">
            <Badge tone="gold">{res.stars_now}★ now</Badge>{" "}
            {res.advice.map((a, i) => (
              <strong key={i} className="block">
                {a}
              </strong>
            ))}
          </p>
          <ul className="checklist">
            {res.calls.map((c, i) => (
              <li key={i} className={c.fired ? "call-fired" : ""}>
                <Badge tone={c.fired ? "danger" : c.due ? "muted" : "info"}>
                  {c.fired ? "CALL" : c.due ? "checked" : "upcoming"}
                </Badge>
                <code>{c.at}</code>
                <span>
                  {c.then} <span className="muted small">({c.reason})</span>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

export function OutcomePanel({ runId }: { runId: string }) {
  const [stars, setStars] = useState("");
  const [dest, setDest] = useState("");
  const [failed, setFailed] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const save = () =>
    api
      .outcome(runId, {
        stars: stars === "" ? null : Number(stars),
        destruction: dest === "" ? null : Number(dest),
        what_failed: failed,
      })
      .then(() => setMsg("Outcome saved to memory. Future runs on similar bases will cite it."))
      .catch((e) => setMsg(friendlyError(e)));
  return (
    <section className="card">
      <h3>Log the real result (memory)</h3>
      <div className="grid-3">
        <label className="field">
          <span>Stars</span>
          <select className="input" value={stars} onChange={(e) => setStars(e.target.value)}>
            <option value="">–</option>
            {[0, 1, 2, 3].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Destruction %</span>
          <input
            className="input input-num"
            type="number"
            min={0}
            max={100}
            value={dest}
            onChange={(e) => setDest(e.target.value)}
          />
        </label>
        <label className="field">
          <span>What failed</span>
          <input
            className="input"
            value={failed}
            maxLength={500}
            onChange={(e) => setFailed(e.target.value)}
            placeholder="e.g. funnel collapsed"
          />
        </label>
      </div>
      <div className="actions">
        <button type="button" className="btn btn-secondary" disabled={!stars && !dest && !failed} onClick={save}>
          Save outcome
        </button>
      </div>
      {msg && (
        <p className="small" role="status">
          {msg}
        </p>
      )}
    </section>
  );
}

export function LayoutReviewPanel({ base, th }: { base: BaseMap; th: number | null }) {
  const [slot, setSlot] = useState("home");
  const [warState, setWarState] = useState("none");
  const [farming, setFarming] = useState(false);
  const [res, setRes] = useState<LayoutCheckResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const run = () =>
    api
      .layoutCheckBase({ base_map: base, town_hall: th, slot, war_state: warState, farming })
      .then((r) => {
        setRes(r);
        setErr(null);
      })
      .catch((e) => setErr(friendlyError(e)));
  return (
    <section className="card">
      <h3>Review this as my own base (layout rules)</h3>
      <div className="grid-3">
        <label className="field">
          <span>Layout slot</span>
          <select className="input" value={slot} onChange={(e) => setSlot(e.target.value)}>
            {["home", "war", "cwl", "ranked"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>War state</span>
          <select className="input" value={warState} onChange={(e) => setWarState(e.target.value)}>
            {["none", "preparation", "battle"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="field-inline">
          <input type="checkbox" checked={farming} onChange={(e) => setFarming(e.target.checked)} /> farming layout
        </label>
      </div>
      <div className="actions">
        <button type="button" className="btn btn-secondary" onClick={run}>
          Check layout
        </button>
      </div>
      {err && (
        <div className="banner banner-danger" role="alert">
          {err}
        </div>
      )}
      {res && (
        <>
          <p>
            <Badge tone={res.editable_now ? "success" : "danger"}>{res.editable_now ? "editable now" : "locked"}</Badge>{" "}
            {res.applies}
          </p>
          <h4>HARD (placement & slot)</h4>
          <Checklist checks={res.hard} />
          <h4>SOFT (enhancement)</h4>
          <Checklist checks={res.soft} />
          <p className="muted small">
            Only detected/tagged buildings are known; walls and traps must be tagged for the checks that need them.
          </p>
        </>
      )}
    </section>
  );
}
