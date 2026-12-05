import { useCallback, useEffect, useRef, useState } from "react";
import { Badge, ConfidenceBadge, ReportStatusBadge } from "../components/Badges";
import { Blueprint, DEFAULT_LAYERS } from "../components/Blueprint";
import { CalloutView } from "../components/CalloutView";
import { CostCard } from "../components/ResultView";
import { CriticPanel, VerifierPanel } from "../components/RulesPanels";
import { Timeline } from "../components/Timeline";
import { VillageResult } from "../components/VillageResult";
import { useGridOverlay } from "../hooks/useGridOverlay";
import { DEMO_STEPS, DWELL_OPTIONS, nextIndex, type DemoStep } from "../lib/demoScript";
import { friendlyError } from "../lib/polling";
import { useSession } from "../lib/session";
import { api, ApiError } from "../services/api";
import type {
  AdviceReport,
  AgentEvent,
  CostSummary,
  DemoKit,
  FinalReport,
  HistoryItem,
  LiveCallResponse,
  OverrideRecord,
  ScanLogItem,
  ScoutResponse,
  VillageResponse,
  WarScoreResponse,
} from "../types/api";

type Status = "pending" | "running" | "done" | "error";

interface DemoData {
  kit?: DemoKit;
  scan?: ScoutResponse;
  runId?: string;
  report?: FinalReport;
  firstPlanEntry?: string;
  overrides?: OverrideRecord[];
  guardrail?: string;
  advice?: AdviceReport;
  adviceNote?: string;
  live?: LiveCallResponse[];
  village?: VillageResponse;
  war?: WarScoreResponse;
  history?: HistoryItem[];
  scans?: ScanLogItem[];
  cost?: CostSummary;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/**
 * Judges' demo (D-43): runs the whole product end to end with one button. Every stage calls the real backend
 * (scout, agents, override, advisor, live calls, village planner, war score, history). Data is the demo kit.
 */
export function Demo() {
  const session = useSession();
  const [statuses, setStatuses] = useState<Status[]>(() => DEMO_STEPS.map(() => "pending"));
  const [current, setCurrent] = useState(-1);
  const [autoplay, setAutoplay] = useState(false);
  const [dwell, setDwell] = useState<number>(DWELL_OPTIONS[1]);
  const [error, setError] = useState<string | null>(null);
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [, rerender] = useState(0);
  const data = useRef<DemoData>({});
  const busy = statuses.includes("running");
  const d = data.current;
  const overlay = useGridOverlay(d.scan?.base_map ?? null, current >= 4 ? (d.report?.plan ?? null) : null);

  const setStatus = (i: number, s: Status) => setStatuses((prev) => prev.map((x, j) => (j === i ? s : x)));

  /** Poll a run, streaming its agent events, until it stops running. */
  const waitRun = useCallback(async (runId: string) => {
    for (;;) {
      const [st, ev] = await Promise.all([api.run(runId), api.events(runId)]);
      setEvents(ev);
      if (st.state !== "running") {
        if (st.state === "error" || !st.report) throw new Error(st.error ?? "The run failed");
        return st.report;
      }
      await sleep(500);
    }
  }, []);

  const actions: Record<DemoStep["id"], () => Promise<void>> = {
    signin: async () => {
      data.current = {};
      setEvents([]);
      data.current.kit = await api.demoKit();
    },
    scan: async () => {
      const blob = await (await fetch(api.demoBaseUrl)).blob();
      data.current.scan = await api.scout(new File([blob], "demo-base.png", { type: "image/png" }));
    },
    plan: async () => {
      const { kit, scan } = data.current;
      if (!kit || !scan) throw new Error("Run the earlier stages first");
      const { run_id } = await api.analyze({
        scan_id: scan.scan_id,
        base_map: scan.base_map,
        army: kit.army,
        mode: kit.mode,
      });
      data.current.runId = run_id;
      session.recordRun({ run_id, status: "running", ts: Date.now(), label: "demo: analysing" });
      const report = await waitRun(run_id);
      data.current.report = report;
      data.current.firstPlanEntry = report.plan?.entry.label;
      session.recordRun({
        run_id,
        status: report.status,
        ts: Date.now(),
        label: `demo: ${report.plan?.entry.label ?? "-"}`,
      });
      if (report.cost) session.setLastCost(report.cost);
    },
    guardrails: async () => {},
    map: async () => {},
    override: async () => {
      const runId = data.current.runId!;
      await api.override(runId, { action: "reject_plan", detail: { reason: "Demo: judges asked for another entry" } });
      let report = await waitRun(runId);
      if (report.status === "budget_exceeded") {
        data.current.guardrail = `Cost guardrail: ${report.risks[0] ?? "the run reached its LLM call cap"}. A human approves more spend…`;
        rerender((n) => n + 1);
        await sleep(1500);
        await api.override(runId, { action: "budget_override" });
        report = await waitRun(runId);
      }
      data.current.report = report;
      data.current.overrides = await api.overrides(runId);
      session.recordRun({
        run_id: runId,
        status: report.status,
        ts: Date.now(),
        label: `demo: ${report.plan?.entry.label ?? "-"}`,
      });
    },
    advisor: async () => {
      try {
        data.current.advice = await api.advise(data.current.runId!);
      } catch (e) {
        if (e instanceof ApiError && e.status === 402)
          data.current.adviceNote = `${e.message} (the budget guardrail at work).`;
        else throw e;
      }
    },
    live: async () => {
      const out: LiveCallResponse[] = [];
      for (const s of data.current.kit!.live_states) out.push(await api.liveCall(data.current.runId!, s));
      data.current.live = out;
    },
    callout: async () => {},
    village: async () => {
      data.current.village = await api.village(data.current.kit!.village);
    },
    war: async () => {
      data.current.war = await api.warScore(data.current.kit!.war);
    },
    dashboard: async () => {
      const [history, scans, cost] = await Promise.all([api.history(), api.scans(5), api.cost(data.current.runId!)]);
      Object.assign(data.current, { history, scans, cost });
      session.setLastCost(cost);
    },
  };

  const runStep = async (i: number) => {
    setCurrent(i);
    setError(null);
    setStatus(i, "running");
    try {
      await actions[DEMO_STEPS[i].id]();
      setStatus(i, "done");
    } catch (e) {
      setStatus(i, "error");
      setAutoplay(false);
      setError(friendlyError(e));
    }
    rerender((n) => n + 1);
  };

  // auto-play: after a stage finishes, wait `dwell` seconds, then start the next one
  useEffect(() => {
    if (!autoplay || current < 0 || statuses[current] !== "done") return;
    const n = nextIndex(current, DEMO_STEPS.length);
    if (n === null) {
      setAutoplay(false);
      return;
    }
    const t = setTimeout(() => void runStep(n), dwell * 1000);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runStep is recreated each render; statuses drives this
  }, [autoplay, current, statuses, dwell]);

  const start = () => {
    setStatuses(DEMO_STEPS.map(() => "pending"));
    setAutoplay(true);
    void runStep(0);
  };
  const next = () => {
    const n = current < 0 ? 0 : statuses[current] === "error" ? current : nextIndex(current, DEMO_STEPS.length);
    if (n !== null) void runStep(n);
  };
  const step = current >= 0 ? DEMO_STEPS[current] : null;
  const finished = statuses.every((s) => s === "done");

  return (
    <div className="page demo-page">
      <h1 className="page-title">Live demo: WARROOM end to end</h1>
      <p className="muted">
        One button runs every stage against the real backend: scout, agents, guardrails, override, live calls, village
        planner, war score and history. Demo data: an illustrated base, a sample army and village.
      </p>
      <div className="demo-controls actions" role="group" aria-label="Demo controls">
        <button type="button" className="btn btn-primary" onClick={start} disabled={busy}>
          {current < 0 ? "▶ Start demo" : "↻ Restart demo"}
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setAutoplay((a) => !a)}
          disabled={current < 0 || finished}
        >
          {autoplay ? "❚❚ Pause" : "▶ Resume auto-play"}
        </button>
        <button type="button" className="btn btn-secondary" onClick={next} disabled={busy || finished}>
          {statuses[current] === "error" ? "Retry stage" : "Next stage ▸"}
        </button>
        <label className="field demo-dwell">
          <span>Seconds per stage</span>
          <select className="input" value={dwell} onChange={(e) => setDwell(Number(e.target.value))}>
            {DWELL_OPTIONS.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="demo-layout">
        <ol className="demo-steps" aria-label="Demo stages">
          {DEMO_STEPS.map((s, i) => (
            <li key={s.id} className={`demo-step demo-${statuses[i]} ${i === current ? "demo-current" : ""}`}>
              <span className="demo-icon" aria-hidden="true">
                {{ pending: "○", running: "◔", done: "✔", error: "✖" }[statuses[i]]}
              </span>
              <span>
                <strong>
                  {i + 1}. {s.title}
                </strong>
                <span className="sr-only"> ({statuses[i]})</span>
                <br />
                <span className="muted small">{s.criterion}</span>
              </span>
            </li>
          ))}
        </ol>

        <section className="card demo-stage" aria-live="polite">
          {!step ? (
            <p className="empty">Press “Start demo”. Each stage runs for real and then moves on by itself.</p>
          ) : (
            <>
              <h2>
                {current + 1}. {step.title} <Badge tone="info">{step.criterion}</Badge>
              </h2>
              <p className="demo-narration">{step.narration}</p>
              {statuses[current] === "running" && <p className="loading">Working…</p>}
              {error && (
                <div className="banner banner-warning" role="alert">
                  {error} Press “Retry stage”.
                </div>
              )}
              <StageView step={step} d={d} events={events} overlay={overlay} />
            </>
          )}
          {finished && (
            <p className="note">
              Demo complete: every stage ran against the live backend. Open Home to see this run in the dashboard.
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

function StageView({
  step,
  d,
  events,
  overlay,
}: {
  step: DemoStep;
  d: DemoData;
  events: AgentEvent[];
  overlay: ReturnType<typeof useGridOverlay>;
}) {
  const scan = d.scan;
  const map = scan && (
    <Blueprint
      imageUrl={api.scanImageUrl(scan.scan_id)}
      width={scan.image_width}
      height={scan.image_height}
      detections={scan.base_map.detections}
      plan={["map", "override", "advisor", "live", "callout"].includes(step.id) ? (d.report?.plan ?? null) : null}
      selectedId={null}
      highlightType={step.id === "map" ? "inferno_tower" : null}
      onSelect={() => {}}
      overlay={overlay}
      layers={DEFAULT_LAYERS}
    />
  );
  switch (step.id) {
    case "signin":
      return d.kit ? (
        <div className="demo-card-row">
          <p>
            <strong>{d.kit.player.name}</strong> · Town Hall {d.kit.player.town_hall} · {d.kit.player.clan}{" "}
            <Badge tone="special">demo profile</Badge>
          </p>
          <p className="muted small">{d.kit.player.note}</p>
          <p className="muted small">
            Army:{" "}
            {Object.entries(d.kit.army.troops)
              .map(([k, v]) => `${v} ${k}`)
              .join(", ")}
            ; heroes {(d.kit.army.heroes_available ?? []).join(", ")}.
          </p>
        </div>
      ) : null;
    case "scan":
      return scan ? (
        <>
          <p>
            {scan.base_map.detections.length} buildings marked:{" "}
            {scan.base_map.detections.map((x) => (
              <span key={x.id} className="demo-det">
                {x.type.replace(/_/g, " ")} <ConfidenceBadge value={x.confidence} />{" "}
              </span>
            ))}
          </p>
          {map}
        </>
      ) : null;
    case "plan":
      return <Timeline events={events} live />;
    case "guardrails":
      return d.report ? (
        <>
          <VerifierPanel report={d.report} />
          <CriticPanel report={d.report} />
        </>
      ) : null;
    case "map":
      return (
        <>
          {d.report?.plan && (
            <p>
              Entry: <strong>{d.report.plan.entry.label}</strong> · {d.report.plan.funnel} ·{" "}
              {d.report.plan.deployment.length} steps
            </p>
          )}
          {map}
        </>
      );
    case "override":
      return (
        <>
          {d.guardrail && <div className="banner banner-warning">{d.guardrail}</div>}
          {d.report && (
            <p>
              First plan: <strong>{d.firstPlanEntry ?? "-"}</strong> → after the human rejected it:{" "}
              <strong>{d.report.plan?.entry.label ?? "-"}</strong> <ReportStatusBadge status={d.report.status} />
            </p>
          )}
          {d.overrides && (
            <ul className="history-list">
              {d.overrides.map((o, i) => (
                <li key={i}>
                  Override logged: <strong>{o.action.replace(/_/g, " ")}</strong>
                </li>
              ))}
            </ul>
          )}
          <Timeline events={events.slice(-8)} live />
        </>
      );
    case "advisor":
      return d.advice ? (
        <ul className="history-list">
          {d.advice.strategies.map((s) => (
            <li key={s.name}>
              Same army: <strong>{s.name}</strong> ({s.entry_label}){" "}
              {s.valid ? <Badge tone="success">valid</Badge> : <Badge tone="warning">invalid</Badge>} {s.summary}
            </li>
          ))}
          {d.advice.alternative_armies.map((a) => (
            <li key={a.name}>
              Other army: <strong>{a.name}</strong>{" "}
              {a.valid ? <Badge tone="success">valid</Badge> : <Badge tone="warning">invalid</Badge>} {a.rationale}
            </li>
          ))}
        </ul>
      ) : d.adviceNote ? (
        <div className="banner banner-warning">{d.adviceNote}</div>
      ) : null;
    case "live":
      return d.live ? (
        <ol className="history-list">
          {d.live.map((l, i) => (
            <li key={i}>
              At {d.kit!.live_states[i].elapsed} ({d.kit!.live_states[i].destruction}%):{" "}
              <strong>{l.advice[0] ?? l.calls.find((c) => c.due)?.then ?? "keep going"}</strong>{" "}
              <span className="muted small">
                {l.remaining_s}s left, {l.stars_now}★ now
              </span>
            </li>
          ))}
        </ol>
      ) : null;
    case "callout":
      return d.report?.plan ? <CalloutView plan={d.report.plan} /> : null;
    case "village":
      return d.village && d.kit ? <VillageResult res={d.village} sentInput={d.kit.village} busy={false} /> : null;
    case "war":
      return d.war ? (
        <p>
          Stars us {d.war.stars.us} : {d.war.stars.them} them · destruction {d.war.destruction.us}% :{" "}
          {d.war.destruction.them}% →{" "}
          <strong>
            {d.war.winner === "us" ? "we are winning" : d.war.winner === "them" ? "they are winning" : "tied"}
          </strong>
        </p>
      ) : null;
    case "dashboard":
      return (
        <div className="grid-3">
          <div>
            <h3>History</h3>
            <ul className="history-list">
              {(d.history ?? []).slice(0, 4).map((h) => (
                <li key={h.run_id}>
                  <ReportStatusBadge status={h.status} /> {h.entry_label || "-"}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3>Scans</h3>
            <ul className="history-list">
              {(d.scans ?? []).slice(0, 4).map((s) => (
                <li key={s.scan_id}>
                  {s.kind}: {s.detections} buildings, {s.threats} threats
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3>Cost of this run</h3>
            {d.cost && <CostCard cost={d.cost} />}
          </div>
        </div>
      );
    default:
      return null;
  }
}
