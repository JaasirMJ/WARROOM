import type { AdviceReport } from "../types/api";
import { Badge } from "./Badges";
import { CostCard } from "./ResultView";

const fmt = (rec: Record<string, number>) =>
  Object.entries(rec)
    .map(([k, v]) => `${k} × ${v}`)
    .join(", ") || "none";

export function AdvisorPanel({
  advice,
  busy,
  error,
  onRun,
}: {
  advice: AdviceReport | null;
  busy: boolean;
  error: string | null;
  onRun: () => void;
}) {
  return (
    <section className="card card-ai">
      <div className="card-title-row">
        <h3>Army &amp; strategy advisor</h3>
        <button type="button" className="btn btn-ai" onClick={onRun} disabled={busy}>
          {busy ? "Thinking…" : advice ? "Ask again" : "Suggest strategies and troop sets"}
        </button>
      </div>
      <p className="muted small">
        Other ways to attack with the troops you already have, plus alternative troop sets that fit your capacities.
        Every suggestion is checked in code against your army and the game data.
      </p>
      {error && (
        <div className="banner banner-danger" role="alert">
          {error}
        </div>
      )}
      {advice && (
        <>
          <div className="result-head">
            {advice.labels.map((l) => (
              <Badge key={l} tone={l.startsWith("provisional") ? "warning" : "special"}>
                {l}
              </Badge>
            ))}
          </div>
          <p className="note">{advice.note}</p>

          <h4>With your current army</h4>
          <div className="advice-grid">
            {advice.strategies.map((s, i) => (
              <article key={`${s.name}-${i}`} className={`advice ${s.valid ? "" : "advice-invalid"}`}>
                <header>
                  <strong>
                    {i === 0 && s.valid ? "★ " : ""}
                    {s.name}
                  </strong>
                  <Badge tone={s.valid ? "success" : "danger"}>{s.valid ? "✔ passes checks" : "✖ fails checks"}</Badge>
                </header>
                <p>{s.summary}</p>
                {s.entry_label && <p className="small">Entry: {s.entry_label}</p>}
                <p className="small">Troops: {fmt(s.troops_used)}</p>
                <p className="small">
                  Threat coverage: {s.threat_coverage}/{advice.threats_total}
                </p>
                {s.errors.length > 0 && (
                  <ul className="errors">
                    {s.errors.map((e, j) => (
                      <li key={j}>{e}</li>
                    ))}
                  </ul>
                )}
                {s.risks.length > 0 && <p className="small muted">Risks: {s.risks.join("; ")}</p>}
              </article>
            ))}
          </div>

          <h4>Other troop sets you could bring</h4>
          {advice.alternative_armies.length === 0 ? (
            <p className="empty">No alternatives suggested.</p>
          ) : (
            <div className="advice-grid">
              {advice.alternative_armies.map((a, i) => (
                <article key={`${a.name}-${i}`} className={`advice ${a.valid ? "" : "advice-invalid"}`}>
                  <header>
                    <strong>
                      {i === 0 && a.valid ? "★ " : ""}
                      {a.name}
                    </strong>
                    <Badge tone={a.valid ? "success" : "danger"}>
                      {a.valid ? "✔ fits your army" : "✖ fails checks"}
                    </Badge>
                  </header>
                  <p className="small">Troops: {fmt(a.troops)}</p>
                  <p className="small">Spells: {fmt(a.spells)}</p>
                  <p className="small">
                    Housing {a.housing_used} · spell space {a.spell_space_used} · coverage {a.threat_coverage}/
                    {advice.threats_total}
                  </p>
                  {a.rationale && <p>{a.rationale}</p>}
                  {a.tradeoffs.length > 0 && <p className="small muted">Tradeoffs: {a.tradeoffs.join("; ")}</p>}
                  {a.errors.length > 0 && (
                    <ul className="errors">
                      {a.errors.map((e, j) => (
                        <li key={j}>{e}</li>
                      ))}
                    </ul>
                  )}
                </article>
              ))}
            </div>
          )}
          {advice.assumptions.length > 0 && <p className="small muted">Assumptions: {advice.assumptions.join("; ")}</p>}
          {advice.cost && <CostCard cost={advice.cost} />}
        </>
      )}
    </section>
  );
}
