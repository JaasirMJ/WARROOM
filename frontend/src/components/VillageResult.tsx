import type { VillageInput, VillageResponse } from "../types/api";
import { Badge, SourceBadge } from "./Badges";

const h = (m: number) => `${(m / 60).toFixed(m % 60 ? 1 : 0)}h`;

export function Gantt({ res, input }: { res: VillageResponse; input: VillageInput }) {
  const horizon = input.horizon_minutes;
  const slots = Array.from(new Set(res.plan.schedule.map((s) => s.slot)));
  const war =
    input.war_start_in_minutes != null && input.war_end_in_minutes != null
      ? [input.war_start_in_minutes, input.war_end_in_minutes]
      : null;
  const pctOf = (m: number) => `${Math.min(100, (m / horizon) * 100)}%`;
  const band = (cls: string, a: number, b: number, t: string, k: string) => (
    <div key={k} className={cls} style={{ left: pctOf(a), width: `calc(${pctOf(b)} - ${pctOf(a)})` }} title={t} />
  );
  const warBand = (
    <>
      {war && band("gantt-war", war[0], war[1], "war Battle Day", "w0")}
      {(input.war_windows ?? []).map((w, i) => band("gantt-war", w.start, w.end, w.label ?? "war", `w${i + 1}`))}
      {(input.cwl_windows ?? []).map((w, i) => band("gantt-cwl", w.start, w.end, "CWL", `c${i}`))}
      {(input.raid_windows ?? []).map((w, i) => band("gantt-raid", w.start, w.end, "Raid Weekend", `r${i}`))}
    </>
  );
  const heroes = Array.from(new Set(res.plan.hero_downtime.map((d) => d.hero)));
  return (
    <div className="gantt" aria-label="Schedule timeline">
      <div className="gantt-scale">
        <span>now</span>
        <span>{h(horizon / 2)}</span>
        <span>{h(horizon)}</span>
      </div>
      {slots.map((slot) => (
        <div className="gantt-row" key={slot}>
          <span className="gantt-label">{slot}</span>
          <div className="gantt-track">
            {warBand}
            {res.plan.schedule
              .filter((s) => s.slot === slot)
              .map((s) => (
                <div
                  key={s.candidate_id}
                  className={`gantt-bar gantt-${s.category}`}
                  style={{
                    left: pctOf(s.start_minute),
                    width: `max(4px, calc(${pctOf(s.finish_minute)} - ${pctOf(s.start_minute)}))`,
                  }}
                  title={`${s.name}: ${h(s.start_minute)} → ${h(s.finish_minute)}`}
                >
                  {s.name}
                </div>
              ))}
          </div>
        </div>
      ))}
      {heroes.length > 0 && <h4>Hero downtime vs war</h4>}
      {heroes.map((hero) => (
        <div className="gantt-row" key={`hero-${hero}`}>
          <span className="gantt-label">⚔ {hero}</span>
          <div className="gantt-track">
            {warBand}
            {res.plan.hero_downtime
              .filter((d) => d.hero === hero)
              .map((d, i) => (
                <div
                  key={i}
                  className={`gantt-bar gantt-hero-${d.source}`}
                  style={{
                    left: pctOf(d.start_minute),
                    width: `max(4px, calc(${pctOf(d.finish_minute)} - ${pctOf(d.start_minute)}))`,
                  }}
                  title={`${hero} ${d.source}: ${h(d.start_minute)} → ${h(d.finish_minute)}`}
                >
                  {d.source === "in_progress" ? "upgrading" : "planned"}
                </div>
              ))}
          </div>
        </div>
      ))}
      <p className="muted small">
        {war && (
          <>
            <span className="lg lg-war" /> war {h(war[0])} → {h(war[1])} ·{" "}
          </>
        )}
        {(input.cwl_windows ?? []).map((w, i) => (
          <span key={i}>
            <span className="lg lg-war" style={{ borderColor: "var(--purple)" }} /> CWL {h(w.start)} → {h(w.end)} ·{" "}
          </span>
        ))}
        {(input.raid_windows ?? []).length > 0 && "Raid Weekend shaded blue"}
      </p>
    </div>
  );
}

/** Schedule, timeline, ledger, conflicts, skipped items and the independent reviewer's verdict. */
export function VillageResult({
  res,
  sentInput,
  busy,
}: {
  res: VillageResponse | null;
  sentInput: VillageInput | null;
  busy: boolean;
}) {
  return (
    <section className="card">
      <h2>Schedule</h2>
      {!res && !busy && <p className="empty">Enter your village and press “Plan upgrades”.</p>}
      {busy && <p className="loading">Planning…</p>}
      {res && sentInput && (
        <>
          <div className="result-head">
            <Badge tone={res.review.approved ? "success" : "danger"}>
              {res.review.approved ? "✔ reviewer approved" : "✖ reviewer found problems"}
            </Badge>
            {res.review.labels.map((l) => (
              <Badge key={l} tone="gold">
                ★ {l}
              </Badge>
            ))}
            <Badge tone="info">deterministic code</Badge>
          </div>
          <p className="explanation">{res.review.explanation}</p>
          <Gantt res={res} input={sentInput} />
          <h4>Scheduled</h4>
          {res.plan.schedule.length === 0 ? (
            <p className="empty">Nothing could be scheduled.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Upgrade</th>
                    <th>Slot</th>
                    <th>Start</th>
                    <th>Finish</th>
                    <th>Why</th>
                  </tr>
                </thead>
                <tbody>
                  {res.plan.schedule.map((s) => (
                    <tr key={s.candidate_id}>
                      <td>{s.name}</td>
                      <td>{s.slot}</td>
                      <td>{h(s.start_minute)}</td>
                      <td>{h(s.finish_minute)}</td>
                      <td className="small">{s.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {(res.plan.ledger ?? []).length > 0 && (
            <>
              <h4>Resource ledger</h4>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Resource</th>
                      <th>Stock</th>
                      <th>+/h</th>
                      <th>Cap</th>
                      <th>Spent</th>
                      <th>Lowest</th>
                      <th>End</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(res.plan.ledger ?? []).map((l) => (
                      <tr key={l.resource}>
                        <td>{l.resource}</td>
                        <td>{l.stock}</td>
                        <td>{l.income_per_hour}</td>
                        <td>{l.storage_cap ?? "–"}</td>
                        <td>{l.total_cost}</td>
                        <td>{l.min_balance}</td>
                        <td>
                          {l.projected_end_balance}
                          {l.notes.length > 0 && <div className="small danger-text">{l.notes.join("; ")}</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
          {(res.plan.conflicts ?? []).length > 0 && (
            <section className="list-block list-danger">
              <h4>Conflicts</h4>
              <ul>
                {(res.plan.conflicts ?? []).map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </section>
          )}
          {Object.keys(res.plan.items_spent ?? {}).length > 0 && (
            <p className="small">
              Magic items spent:{" "}
              {Object.entries(res.plan.items_spent ?? {})
                .map(([k, v]) => `${k} × ${v}`)
                .join(", ")}
            </p>
          )}
          <h4>Skipped</h4>
          {res.plan.skipped.length === 0 ? (
            <p className="empty">Nothing skipped.</p>
          ) : (
            <ul className="skipped">
              {res.plan.skipped.map((s) => (
                <li key={s.candidate_id}>
                  <Badge
                    tone={s.reason_code === "war_conflict" || s.reason_code === "user_rule" ? "danger" : "warning"}
                  >
                    {s.reason_code}
                  </Badge>{" "}
                  <strong>{s.name}</strong>: {s.reason}
                </li>
              ))}
            </ul>
          )}
          {res.review.problems.length > 0 && (
            <section className="list-block list-danger">
              <h4>Problems</h4>
              <ul>
                {res.review.problems.map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </section>
          )}
          {[...res.plan.warnings, ...res.review.risks].length > 0 && (
            <section className="list-block list-warning">
              <h4>Warnings &amp; risks</h4>
              <ul>
                {Array.from(new Set([...res.plan.warnings, ...res.review.risks])).map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </section>
          )}
          {res.review.missing_info.length > 0 && (
            <section className="list-block">
              <h4>Missing information</h4>
              <ul>
                {res.review.missing_info.map((p, i) => (
                  <li key={i}>{p}</li>
                ))}
              </ul>
            </section>
          )}
          <p className="muted small">
            Sources: builders, lab, heroes, war window and resources are all <SourceBadge source="manual" />
          </p>
        </>
      )}
    </section>
  );
}
