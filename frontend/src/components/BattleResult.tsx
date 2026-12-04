import type { ArmyInput, BaseMap, FinalReport, RunOverrideRequest, RunStatusResponse } from "../types/api";
import { CalloutView } from "./CalloutView";
import { OverrideBar } from "./OverrideBar";
import { ResultView } from "./ResultView";
import { CriticPanel, PhasesView, RunLog, VerifierPanel } from "./RulesPanels";

interface PastRun {
  th: number;
  entry_label: string;
  outcome?: string | null;
}

interface Props {
  report: FinalReport | null;
  status: RunStatusResponse | null;
  base: BaseMap | null;
  army: ArmyInput;
  runId: string | null;
  cached: boolean;
  running: boolean;
  busy: boolean;
  onOverride: (body: RunOverrideRequest) => void;
}

/** Result card: run log, plan, phases, Verifier checklist, Critic objections, approve and override controls. */
export function BattleResult({ report, status, base, army, runId, cached, running, busy, onOverride }: Props) {
  const past = (report?.similar_past_runs ?? []) as unknown as PastRun[];
  const canAct = !!runId && !!report && !cached;
  return (
    <section className="card">
      <h2>Result</h2>
      {running && !report && <p className="loading">Agents are working…</p>}
      {status?.state === "error" && (
        <div className="banner banner-danger" role="alert">
          {status.error}
        </div>
      )}
      {report?.status === "needs_info" && (
        <div className="banner banner-info" role="status">
          Needs information: {report.missing_info.join(" ")} Add the missing item or upload a clearer image.
        </div>
      )}
      {report && <RunLog report={report} />}
      {report && !report.plan && (report.hard_failures ?? []).length > 0 && (
        <div className="banner banner-danger" role="alert">
          No plan shown: it still broke HARD rules (R12.2-a). See the Verifier list.
        </div>
      )}
      {past.length > 0 && (
        <p className="note">
          {past
            .map(
              (p) =>
                `Last time on a base with similar defense counts (TH${p.th}, entry: ${p.entry_label || "n/a"}, ` +
                `outcome: ${p.outcome ?? "not reported"})`,
            )
            .join(" · ")}
        </p>
      )}
      {report && <ResultView report={report} base={base} />}
      {report?.plan && <PhasesView plan={report.plan} />}
      {report?.plan && <CalloutView plan={report.plan} />}
      {report && <VerifierPanel report={report} />}
      {report && <CriticPanel report={report} />}
      {canAct && report?.plan && report.human_decision !== "approved" && (
        <div className="actions">
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy || running}
            onClick={() => onOverride({ action: "approve_plan", detail: { note: "approved in dashboard" } })}
          >
            ✔ Approve plan
          </button>
        </div>
      )}
      {canAct && report && (
        <OverrideBar
          busy={busy || running}
          hasPlan={!!report.plan}
          onReject={(reason) => onOverride({ action: "reject_plan", detail: { reason } })}
          onEditArmy={() => onOverride({ action: "edit_army", detail: { army } })}
          onRerunCritic={() => onOverride({ action: "rerun_critic" })}
        />
      )}
    </section>
  );
}
