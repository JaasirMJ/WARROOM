import { useEffect, useMemo, useState, type ChangeEvent } from "react";
import { AdvisorPanel } from "../components/AdvisorPanel";
import { ArmyForm, armyToDraft, draftToArmy, EMPTY_ARMY, type ArmyDraft } from "../components/ArmyForm";
import { Badge, SourceBadge } from "../components/Badges";
import { AskBox } from "../components/AskBox";
import { Blueprint, DEFAULT_LAYERS, type Layers } from "../components/Blueprint";
import { BattleCoach } from "../components/BattleCoach";
import { BattleResult } from "../components/BattleResult";
import { ArmyCocFill } from "../components/CocFill";
import { applyArmyFill } from "../lib/cocFill";
import { LayoutReviewPanel, LiveCallPanel, OutcomePanel } from "../components/RulesPanels";
import { useGridOverlay } from "../hooks/useGridOverlay";
import { useRunPoller } from "../hooks/useRunPoller";
import { CORNERS } from "../lib/geometry";
import { BudgetDialog } from "../components/BudgetDialog";
import { DetectionList } from "../components/DetectionList";
import { CostCard } from "../components/ResultView";
import { Timeline } from "../components/Timeline";
import { intakeQuestions } from "../lib/intake";
import { friendlyError } from "../lib/polling";
import { loadJSON, saveJSON, useSession } from "../lib/session";
import { api, ApiError } from "../services/api";
import {
  BATTLE_MODES,
  DETECTION_TYPES,
  type BattleMode,
  type GridCalibration,
  type AdviceReport,
  type ArmyInput,
  type BaseMap,
  type CachedDemo,
  type CostSummary,
  type Detection,
  type DetectionType,
  type RunOverrideRequest,
  type UserRule,
  type VideoScoutResponse,
} from "../types/api";

const VIDEO_EXT = /\.(mp4|mov|m4v|webm|mkv|avi)$/i;
const DEMO_ARMY: ArmyInput = {
  town_hall: 10,
  troops: { dragon: 8, balloon: 4 },
  spells: { rage: 2, freeze: 1 },
  heroes_available: ["barbarian_king", "archer_queen"],
  army_capacity: 200,
  spell_capacity: 5,
  cc_troops: {},
  cc_spells: {},
  cc_troop_capacity: 0,
  cc_spell_capacity: 0,
};

interface Scan {
  scan_id: string;
  width: number;
  height: number;
  cost: CostSummary;
  video?: VideoScoutResponse;
}

export function Battle() {
  const session = useSession();
  const { profile } = session;
  const [draft, setDraft] = useState<ArmyDraft>(() => {
    const saved = loadJSON<ArmyDraft | null>("warroom.army", null);
    if (saved) return saved;
    // first visit after signing in: Town Hall, heroes, levels and worn equipment from the API (R14)
    return profile?.player ? applyArmyFill(EMPTY_ARMY, profile.player) : EMPTY_ARMY;
  });
  const [neverTroop, setNeverTroop] = useState("");
  const [maxCost, setMaxCost] = useState("");
  const [scan, setScan] = useState<Scan | null>(null);
  const [base, setBase] = useState<BaseMap | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [highlightType, setHighlightType] = useState<string | null>(null);
  const [addType, setAddType] = useState<DetectionType>("inferno_tower");
  const [addMode, setAddMode] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [runId, setRunId] = useState<string | null>(null);
  const poller = useRunPoller();
  const { status, events, setEvents, polling, pollMsg } = poller;
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [budgetDismissed, setBudgetDismissed] = useState(false);
  const [cached, setCached] = useState<CachedDemo | null>(null);
  const [demoName, setDemoName] = useState("mock_demo_01");
  const [advice, setAdvice] = useState<AdviceReport | null>(null);
  const [adviceBusy, setAdviceBusy] = useState(false);
  const [adviceError, setAdviceError] = useState<string | null>(null);
  const [mode, setMode] = useState<BattleMode>("war");
  const [layers, setLayers] = useState<Layers>(DEFAULT_LAYERS);
  const [calMode, setCalMode] = useState(false);
  const [cal, setCal] = useState<Partial<GridCalibration>>({});
  const [selectedDrop, setSelectedDrop] = useState<{ phase: number; drop: number } | null>(null);

  const army = useMemo(() => draftToArmy(draft), [draft]);
  const questions = intakeQuestions(army, base);
  const report = cached ? cached.report : (status?.report ?? null);

  useEffect(() => {
    saveJSON("warroom.army", draft);
  }, [draft]);
  const overlay = useGridOverlay(base, cached ? cached.report.plan : status?.report?.plan);

  function rules(): UserRule[] | null {
    const out: UserRule[] = [];
    if (neverTroop.trim())
      out.push({ id: "never_" + neverTroop.trim(), kind: "never_use_troop", troop: neverTroop.trim(), enabled: true });
    if (maxCost.trim() && Number(maxCost) >= 0)
      out.push({ id: "max_cost", kind: "max_run_cost_usd", value: Number(maxCost), enabled: true });
    return out.length ? out : null; // null = use the rules stored on the server
  }

  function resetRun() {
    poller.reset();
    setRunId(null);
    setActionError(null);
    setAdvice(null);
    setAdviceError(null);
    setCached(null);
    setBudgetDismissed(false);
  }

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    resetRun();
    setUploading(true);
    setUploadError(null);
    setScan(null);
    setBase(null);
    setSelectedId(null);
    try {
      const isVideo = file.type.startsWith("video/") || VIDEO_EXT.test(file.name);
      const r = isVideo ? await api.scoutVideo(file) : await api.scout(file);
      setScan({
        scan_id: r.scan_id,
        width: r.image_width,
        height: r.image_height,
        cost: r.cost,
        video: isVideo ? (r as VideoScoutResponse) : undefined,
      });
      setBase(r.base_map);
      session.setLastCost(r.cost);
    } catch (err) {
      const status = err instanceof ApiError ? err.status : -1;
      const prefix =
        status === 415
          ? "Unsupported file. "
          : status === 413
            ? "File too large. "
            : status === 422
              ? "Unreadable file. "
              : "";
      setUploadError(prefix + friendlyError(err));
    } finally {
      setUploading(false);
    }
  }

  async function startPolling(id: string) {
    setBudgetDismissed(false);
    await poller.start(id);
  }

  async function analyze() {
    if (!base || questions.length) return;
    resetRun();
    setBusy(true);
    try {
      const { run_id } = await api.analyze({
        scan_id: scan?.scan_id ?? null,
        base_map: base,
        army,
        mode,
        rules: rules(),
      });
      setRunId(run_id);
      session.recordRun({ run_id, status: "running", ts: Date.now(), label: "analysing" });
      void startPolling(run_id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setActionError("This scan is no longer available (the backend restarted). Upload the image again.");
        setScan(null);
      } else {
        setActionError(friendlyError(err));
      }
    } finally {
      setBusy(false);
    }
  }

  async function override(body: RunOverrideRequest) {
    if (!runId) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.override(runId, body);
      setAdvice(null);
      void startPolling(runId);
    } catch (err) {
      setActionError(
        err instanceof ApiError && err.status === 404
          ? "This run is no longer available (the backend restarted)."
          : friendlyError(err),
      );
    } finally {
      setBusy(false);
    }
  }

  async function runAdvisor() {
    if (!runId) return;
    setAdviceBusy(true);
    setAdviceError(null);
    try {
      const a = await api.advise(runId);
      setAdvice(a);
      if (a.cost) session.setLastCost(a.cost);
      setEvents(await api.events(runId));
    } catch (err) {
      setAdviceError(err instanceof ApiError && err.status === 402 ? err.message : friendlyError(err));
    } finally {
      setAdviceBusy(false);
    }
  }

  async function loadDemo() {
    resetRun();
    setUploadError(null);
    try {
      const d = await api.demo(demoName.trim());
      setCached(d);
      setScan(null);
      setBase(d.base_map);
      setEvents(d.events);
      setDraft(armyToDraft(d.army));
    } catch (err) {
      setUploadError(friendlyError(err));
    }
  }

  function clickCorner(p: { x: number; y: number }) {
    const next = CORNERS.find((k) => !cal[k]);
    if (!next) return;
    const done = { ...cal, [next]: p };
    setCal(done);
    if (CORNERS.every((k) => done[k])) {
      const grid = { ...(done as GridCalibration), source: "manual" as const };
      setCalMode(false);
      setCal({});
      if (runId && status?.report) void override({ action: "edit_grid", detail: { grid } });
      setBase((b) => (b ? { ...b, grid } : b));
    }
  }

  function moveDrop(p: { x: number; y: number }) {
    if (!selectedDrop || !runId) return;
    void override({ action: "edit_drop", detail: { ...selectedDrop, at: p } });
    setSelectedDrop(null);
  }

  function changeDetection(d: Detection) {
    setBase((b) => (b ? { ...b, detections: b.detections.map((x) => (x.id === d.id ? d : x)) } : b));
  }
  function deleteDetection(id: string) {
    setBase((b) => (b ? { ...b, detections: b.detections.filter((x) => x.id !== id) } : b));
    if (selectedId === id) setSelectedId(null);
  }
  function addAt(p: { x: number; y: number }) {
    setBase((b) => {
      const cur = b ?? {
        image_ok: true,
        detections: [],
        missing_info: [],
        assumptions: [],
        scout_mode: "manual" as const,
      };
      let n = 1;
      while (cur.detections.some((d) => d.id === `manual_${n}`)) n += 1;
      const d: Detection = {
        id: `manual_${n}`,
        type: addType,
        x: p.x,
        y: p.y,
        level: null,
        confidence: 1,
        status: "confirmed",
        source: "manual",
      };
      setSelectedId(d.id);
      return { ...cur, image_ok: true, detections: [...cur.detections, d] }; // a human tag makes the map usable
    });
  }

  const running = polling || status?.state === "running";
  const showBudget = !cached && report?.status === "budget_exceeded" && !budgetDismissed && !running;
  const imageUrl = scan ? api.scanImageUrl(scan.scan_id) : null;
  const width = scan?.width ?? cached?.image_width ?? 4;
  const height = scan?.height ?? cached?.image_height ?? 3;

  return (
    <div className="page">
      <h1 className="page-title">Battle Intelligence</h1>
      <div className="battle-layout">
        <section className="card">
          <h2>1 · Your army</h2>
          <label className="field">
            <span>Battle mode (RULES 1)</span>
            <select className="input" value={mode} onChange={(e) => setMode(e.target.value as BattleMode)}>
              {BATTLE_MODES.map((m) => (
                <option key={m} value={m}>
                  {m.replace("_", " ")}
                </option>
              ))}
            </select>
          </label>
          <ArmyCocFill onFill={setDraft} />
          <ArmyForm value={draft} onChange={setDraft} />
          <div className="actions">
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(armyToDraft(DEMO_ARMY))}>
              Use demo army
            </button>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setDraft(EMPTY_ARMY)}>
              Clear
            </button>
          </div>
          <details className="cc-details">
            <summary>Rules for this run (optional)</summary>
            <div className="grid-2">
              <label className="field">
                <span>Never use troop</span>
                <input
                  className="input"
                  value={neverTroop}
                  onChange={(e) => setNeverTroop(e.target.value)}
                  placeholder="e.g. balloon"
                />
              </label>
              <label className="field">
                <span>Max run cost (USD)</span>
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  step="0.01"
                  value={maxCost}
                  onChange={(e) => setMaxCost(e.target.value)}
                />
              </label>
            </div>
            <p className="muted small">Leave empty to use the rules saved on the server.</p>
          </details>
        </section>

        <section className="card">
          <h2>2 · Enemy base</h2>
          <div className="upload-row">
            <label className={`btn btn-primary ${uploading ? "is-disabled" : ""}`}>
              {uploading ? "Scouting…" : "Upload screenshot or video"}
              <input
                type="file"
                className="visually-hidden"
                disabled={uploading}
                accept="image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm,video/x-matroska,video/x-msvideo"
                onChange={onFile}
              />
            </label>
            <div className="demo-load">
              <input
                className="input input-sm"
                value={demoName}
                aria-label="Cached demo name"
                onChange={(e) => setDemoName(e.target.value)}
              />
              <button type="button" className="btn btn-secondary btn-sm" onClick={loadDemo}>
                Load cached demo
              </button>
            </div>
          </div>
          {uploading && <p className="loading">Reading the base…</p>}
          {uploadError && (
            <div className="banner banner-danger" role="alert">
              {uploadError}
            </div>
          )}
          {cached && (
            <div className="banner banner-info" role="status">
              ◆ Cached run{cached.simulated ? " (simulated)" : ""}: image not stored. Served from the demo cache.
            </div>
          )}
          {scan?.video && (
            <div className="banner banner-special" role="status">
              ▶ Video scouted: used the sharpest frame at {scan.video.frame_t_s.toFixed(1)}s of{" "}
              {scan.video.duration_s.toFixed(1)}s ({scan.video.frames_distinct} distinct of {scan.video.frames_sampled}{" "}
              sampled frames). Buildings outside that frame are not included.
            </div>
          )}
          {base && (
            <>
              <div className="badge-row">
                {base.scout_mode && <Badge tone="special">scout: {base.scout_mode}</Badge>}
                {base.detections[0] && <SourceBadge source={base.detections[0].source} />}
                {!base.image_ok && <Badge tone="danger">image not readable</Badge>}
              </div>
              {base.missing_info.length > 0 && (
                <div className="banner banner-warning" role="status">
                  {base.missing_info.join(" ")}
                </div>
              )}
              <div className="add-row">
                <button
                  type="button"
                  className={`btn btn-sm ${calMode ? "btn-danger" : "btn-secondary"}`}
                  disabled={!!cached}
                  onClick={() => {
                    setCalMode(!calMode);
                    setCal({});
                    setAddMode(false);
                  }}
                >
                  {calMode
                    ? `Click the ${CORNERS.find((k) => !cal[k])} corner… (cancel)`
                    : base.grid
                      ? "Re-calibrate grid"
                      : "Calibrate grid (4 corners)"}
                </button>
                {base.grid ? (
                  <Badge tone="success">grid: {base.grid.source ?? "manual"}</Badge>
                ) : (
                  <Badge tone="danger">grid not calibrated: deploy zones can't be verified</Badge>
                )}
                {selectedDrop && <Badge tone="special">click the map to move the selected drop</Badge>}
                <label className="field-inline">
                  <input type="checkbox" checked={addMode} onChange={(e) => setAddMode(e.target.checked)} /> Tag by
                  clicking the image
                </label>
                <select
                  className="input input-sm"
                  value={addType}
                  aria-label="Type to tag"
                  onChange={(e) => setAddType(e.target.value as DetectionType)}
                  disabled={!addMode}
                >
                  {DETECTION_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </div>
              {overlay && (
                <div className="layer-toggles" aria-label="Map layers">
                  {(Object.keys(layers) as (keyof Layers)[]).map((k) => (
                    <label key={k} className="field-inline small">
                      <input
                        type="checkbox"
                        checked={layers[k]}
                        onChange={(e) => setLayers({ ...layers, [k]: e.target.checked })}
                      />{" "}
                      {k}
                    </label>
                  ))}
                </div>
              )}
              <Blueprint
                imageUrl={imageUrl}
                width={width}
                height={height}
                detections={base.detections}
                plan={report?.plan ?? null}
                selectedId={selectedId}
                highlightType={highlightType}
                onSelect={setSelectedId}
                onAddAt={
                  cached
                    ? undefined
                    : calMode
                      ? clickCorner
                      : selectedDrop && runId
                        ? moveDrop
                        : addMode
                          ? addAt
                          : undefined
                }
                noImageNote="Cached run: image not stored"
                overlay={overlay}
                layers={layers}
                calibration={calMode ? cal : null}
                selectedDrop={selectedDrop}
                onSelectDrop={(d) =>
                  setSelectedDrop(
                    selectedDrop && selectedDrop.phase === d.phase && selectedDrop.drop === d.drop ? null : d,
                  )
                }
              />
              <AskBox detections={base.detections} plan={report?.plan ?? null} onHighlight={setHighlightType} />
              {!cached && (
                <DetectionList
                  detections={base.detections}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                  onChange={changeDetection}
                  onDelete={deleteDetection}
                />
              )}
              {scan && <p className="muted small">Scout cost so far:</p>}
              {scan && <CostCard cost={scan.cost} />}
            </>
          )}
          {!base && !uploading && (
            <p className="empty">Upload a screenshot or a short screen recording of the enemy base.</p>
          )}
        </section>
      </div>

      {!cached && (
        <section className="card analyze-card">
          {questions.length > 0 ? (
            <p className="intake-q" role="status">
              <Badge tone="info">? question</Badge> {questions[0]}
            </p>
          ) : (
            <p className="muted">
              Ready. The Tactician, validator and Critic will run; the Critic can force revisions.
            </p>
          )}
          <button
            type="button"
            className="btn btn-primary btn-lg"
            disabled={!!questions.length || busy || running}
            onClick={analyze}
          >
            {running ? "Analysing…" : "Confirm and analyze"}
          </button>
        </section>
      )}

      {actionError && (
        <div className="banner banner-danger" role="alert">
          {actionError}
        </div>
      )}
      {pollMsg && (
        <div className="banner banner-warning" role="alert">
          {pollMsg}
        </div>
      )}

      {(runId || cached) && (
        <div className="battle-layout">
          <section className="card">
            <h2>Agent war room {running && <span className="live-dot" aria-label="live" />}</h2>
            <Timeline events={events} live={running} />
          </section>
          <BattleResult
            report={report}
            status={status}
            base={base}
            army={army}
            runId={runId}
            cached={!!cached}
            running={running}
            busy={busy}
            onOverride={(b) => void override(b)}
          />
        </div>
      )}

      {report?.plan && !running && base && <BattleCoach plan={report.plan} detections={base.detections} />}

      {runId && report?.plan && !running && !cached && (
        <div className="battle-layout">
          <LiveCallPanel runId={runId} plan={report.plan} base={base} />
          <OutcomePanel runId={runId} />
        </div>
      )}
      {base?.grid && !cached && <LayoutReviewPanel base={base} th={army.town_hall || null} />}

      {runId && report?.plan && !running && !cached && (
        <AdvisorPanel advice={advice} busy={adviceBusy} error={adviceError} onRun={runAdvisor} />
      )}

      {showBudget && (
        <BudgetDialog
          cost={report?.cost ?? null}
          explanation={report?.explanation ?? ""}
          busy={busy}
          onCancel={() => setBudgetDismissed(true)}
          onConfirm={() => override({ action: "budget_override" })}
        />
      )}
    </div>
  );
}
