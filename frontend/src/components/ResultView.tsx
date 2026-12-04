import type { BaseMap, CostSummary, FinalReport } from "../types/api";
import { Badge, ConfidenceBadge, ReportStatusBadge } from "./Badges";

export function CostCard({ cost }: { cost: CostSummary }) {
  return (
    <div className="cost-card" aria-label="Run cost">
      <div>
        <span className="muted small">LLM calls</span>
        <strong>{cost.calls}</strong>
      </div>
      <div>
        <span className="muted small">Tokens in / out</span>
        <strong>
          {cost.input_tokens} / {cost.output_tokens}
        </strong>
      </div>
      <div>
        <span className="muted small">Cost</span>
        <strong>${cost.usd.toFixed(4)}</strong>
      </div>
      <div>
        <span className="muted small">Budget</span>
        <strong>${cost.budget_usd.toFixed(2)}</strong>
      </div>
      {cost.includes_scout && <Badge tone="info">includes scout</Badge>}
      {cost.exceeded && <Badge tone="danger">budget reached</Badge>}
    </div>
  );
}

function List({ title, items, tone }: { title: string; items: string[]; tone?: "danger" | "warning" }) {
  if (!items.length) return null;
  return (
    <section className={`list-block ${tone ? `list-${tone}` : ""}`}>
      <h4>{title}</h4>
      <ul>
        {items.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
      </ul>
    </section>
  );
}

export function ResultView({ report, base }: { report: FinalReport; base: BaseMap | null }) {
  const plan = report.plan;
  const typeOf = (id: string) => base?.detections.find((d) => d.id === id)?.type.replace(/_/g, " ") ?? "";
  return (
    <div className="result">
      <div className="result-head">
        <ReportStatusBadge status={report.status} />
        {report.labels.map((l) => (
          <Badge key={l} tone={l.startsWith("provisional") ? "warning" : "gold"}>
            {l.startsWith("provisional") ? "▲ " : "★ "}
            {l}
          </Badge>
        ))}
        {plan && <ConfidenceBadge value={report.confidence} />}
      </div>
      {report.explanation && <p className="explanation">{report.explanation}</p>}

      {report.rule_violations.length > 0 && (
        <List title="Rule violations" tone="danger" items={report.rule_violations.map((v) => v.message)} />
      )}

      {plan && (
        <>
          <section>
            <h4>Plan steps</h4>
            <ol className="steps">
              {[...plan.deployment]
                .sort((a, b) => a.order - b.order)
                .map((s) => (
                  <li key={s.order}>
                    <span className="step-num">{s.order}</span>
                    {s.action}
                    {s.target_id && <span className="muted small"> → {s.target_id}</span>}
                  </li>
                ))}
            </ol>
            <p className="muted small">Funnel: {plan.funnel}</p>
          </section>
          <section>
            <h4>Threat responses</h4>
            {plan.threat_responses.length === 0 ? (
              <p className="empty">None given.</p>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Threat</th>
                      <th>Response</th>
                      <th>Steps</th>
                    </tr>
                  </thead>
                  <tbody>
                    {plan.threat_responses.map((t) => (
                      <tr key={t.detection_id}>
                        <td>
                          <strong>{t.detection_id}</strong>
                          <div className="muted small">{typeOf(t.detection_id)}</div>
                        </td>
                        <td>{t.response}</td>
                        <td>{t.deployment_orders.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <List title="Spell timings" items={plan.spell_timings} />
          <div className="grid-2">
            <List title="Troops used" items={Object.entries(plan.troops_used).map(([k, v]) => `${k} × ${v}`)} />
            <List
              title="Spells / heroes / Clan Castle used"
              items={[
                ...Object.entries(plan.spells_used).map(([k, v]) => `${k} × ${v}`),
                ...plan.heroes_used.map((h) => `hero: ${h}`),
                ...Object.entries(plan.cc_troops_used).map(([k, v]) => `CC ${k} × ${v}`),
                ...Object.entries(plan.cc_spells_used).map(([k, v]) => `CC ${k} × ${v}`),
              ]}
            />
          </div>
        </>
      )}
      <List title="Risks" tone="warning" items={report.risks} />
      <List title="Missing information" items={report.missing_info} />
      {plan && <List title="Assumptions" items={plan.assumptions} />}
      {report.cost && <CostCard cost={report.cost} />}
    </div>
  );
}
