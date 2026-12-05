import { useState } from "react";
import { SourceBadge } from "../components/Badges";
import { VillageCocFill } from "../components/CocFill";
import { VillageResult } from "../components/VillageResult";
import { friendlyError } from "../lib/polling";
import { applyVillageFill } from "../lib/cocFill";
import { windowsNow } from "../lib/profile";
import { loadJSON, saveJSON, useSession } from "../lib/session";
import { api, ApiError } from "../services/api";
import type { CandidateCategory, VillageInput, VillageResponse } from "../types/api";
import { draftToInput, EMPTY, norm, SAMPLE, type CandRow, type RuleKind, type VillageDraft } from "../lib/villageDraft";

export function Village() {
  const { profile } = useSession();
  const [d, setD] = useState<VillageDraft>(() => {
    const saved = loadJSON<{ draft: VillageDraft } | null>("warroom.village", null)?.draft;
    if (saved) return norm(saved);
    // first visit after signing in: start from the player's Town Hall, heroes and clan schedule (R14)
    if (profile && !profile.guest) {
      const v = profile.village ? windowsNow(profile.village, profile.loadedAt, Date.now()) : null;
      return applyVillageFill(EMPTY, v, profile.player);
    }
    return EMPTY;
  });
  const [res, setRes] = useState<VillageResponse | null>(null);
  const [sentInput, setSentInput] = useState<VillageInput | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [lockMsg, setLockMsg] = useState<string | null>(null);
  const set = (patch: Partial<VillageDraft>) => setD((p) => ({ ...p, ...patch }));
  const upd = <K extends "builders" | "heroes" | "candidates" | "resources" | "rules">(
    key: K,
    i: number,
    patch: Partial<VillageDraft[K][number]>,
  ) =>
    setD((p) => ({
      ...p,
      [key]: (p[key] as VillageDraft[K][number][]).map((r, j) => (j === i ? { ...r, ...patch } : r)),
    }));
  const del = (key: "builders" | "heroes" | "candidates" | "resources" | "rules", i: number) =>
    setD((p) => ({ ...p, [key]: (p[key] as unknown[]).filter((_, j) => j !== i) }));

  async function toggleLock(i: number, locked: boolean) {
    upd("builders", i, { locked });
    try {
      await api.logOverride(d.builders[i].name || `B${i + 1}`, locked);
      setLockMsg(`Builder ${d.builders[i].name} ${locked ? "locked" : "unlocked"} (logged).`);
    } catch (e) {
      setLockMsg(`Lock changed locally, but logging failed: ${friendlyError(e)}`);
    }
  }

  async function plan() {
    setBusy(true);
    setErr(null);
    const input = draftToInput(d);
    saveJSON("warroom.village", { draft: d, input, savedAt: Date.now() });
    try {
      const out = await api.village(input);
      setRes(out);
      setSentInput(input);
      saveJSON("warroom.villagePlan", { response: out, savedAt: Date.now() });
    } catch (e) {
      setRes(null);
      if (e instanceof ApiError && e.status === 422 && e.details) {
        const msgs = (e.details as { msg?: string }[]).map((x) => x.msg).filter(Boolean);
        setErr(`Invalid input: ${msgs.join("; ") || e.message}`);
      } else setErr(friendlyError(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1 className="page-title">Village Intelligence</h1>
      <div className="battle-layout">
        <section className="card">
          <div className="card-title-row">
            <h2>
              Your village <SourceBadge source="manual" />
            </h2>
            <div className="actions">
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setD(norm(SAMPLE))}>
                Load sample
              </button>
              <button type="button" className="btn btn-ghost btn-sm" onClick={() => setD(EMPTY)}>
                Clear
              </button>
            </div>
          </div>
          <p className="muted small">All times are in hours from now.</p>
          <VillageCocFill onFill={(update) => setD((p) => update(norm(p)))} />

          <fieldset className="fieldset">
            <legend>Builders</legend>
            {d.builders.map((b, i) => (
              <div className="row-inputs" key={i}>
                <input
                  className="input"
                  value={b.name}
                  aria-label={`Builder ${i + 1} name`}
                  onChange={(e) => upd("builders", i, { name: e.target.value })}
                />
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  step="0.1"
                  placeholder="busy h (blank = idle)"
                  value={b.hours}
                  aria-label={`Builder ${i + 1} busy hours`}
                  onChange={(e) => upd("builders", i, { hours: e.target.value })}
                />
                <button
                  type="button"
                  className={`btn btn-sm ${b.locked ? "btn-danger" : "btn-ghost"}`}
                  aria-pressed={b.locked}
                  onClick={() => toggleLock(i, !b.locked)}
                >
                  {b.locked ? "🔒 Locked" : "Lock"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Remove builder ${i + 1}`}
                  onClick={() => del("builders", i)}
                >
                  ✕
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() =>
                set({ builders: [...d.builders, { name: `B${d.builders.length + 1}`, hours: "", locked: false }] })
              }
            >
              + Builder
            </button>
            {lockMsg && (
              <p className="small muted" role="status">
                {lockMsg}
              </p>
            )}
          </fieldset>

          <div className="grid-3">
            <label className="field">
              <span>Lab busy (h, blank = idle)</span>
              <input
                className="input input-num"
                type="number"
                min={0}
                step="0.1"
                value={d.labHours}
                onChange={(e) => set({ labHours: e.target.value })}
              />
            </label>
            <label className="field">
              <span>War starts in (h)</span>
              <input
                className="input input-num"
                type="number"
                min={0}
                step="0.1"
                value={d.warStart}
                onChange={(e) => set({ warStart: e.target.value })}
              />
            </label>
            <label className="field">
              <span>War ends in (h)</span>
              <input
                className="input input-num"
                type="number"
                min={0}
                step="0.1"
                value={d.warEnd}
                onChange={(e) => set({ warEnd: e.target.value })}
              />
            </label>
          </div>

          <div className="grid-3">
            <label className="field">
              <span>Town Hall</span>
              <input
                className="input input-num"
                type="number"
                min={1}
                value={d.th ?? ""}
                onChange={(e) => set({ th: e.target.value })}
              />
            </label>
            {(["petHouse", "blacksmith"] as const).map((k) => (
              <label className="field" key={k}>
                <span>
                  <input
                    type="checkbox"
                    checked={!!d[k]?.has}
                    onChange={(e) => set({ [k]: { has: e.target.checked, hours: d[k]?.hours ?? "" } })}
                  />{" "}
                  {k === "petHouse" ? "Pet House" : "Blacksmith"} (busy h)
                </span>
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  step="0.1"
                  disabled={!d[k]?.has}
                  value={d[k]?.hours ?? ""}
                  onChange={(e) => set({ [k]: { has: true, hours: e.target.value } })}
                />
              </label>
            ))}
          </div>
          <div className="grid-2">
            {(["cwl", "raid"] as const).map((k) => (
              <fieldset className="fieldset" key={k}>
                <legend>{k === "cwl" ? "CWL battle windows (h)" : "Raid Weekend (h)"}</legend>
                {(d[k] ?? []).map((w, i) => (
                  <div className="row-inputs" key={i}>
                    <input
                      className="input input-num"
                      type="number"
                      min={0}
                      placeholder="start"
                      value={w.start}
                      aria-label={`${k} ${i + 1} start`}
                      onChange={(e) =>
                        set({ [k]: (d[k] ?? []).map((x, j) => (j === i ? { ...x, start: e.target.value } : x)) })
                      }
                    />
                    <input
                      className="input input-num"
                      type="number"
                      min={0}
                      placeholder="end"
                      value={w.end}
                      aria-label={`${k} ${i + 1} end`}
                      onChange={(e) =>
                        set({ [k]: (d[k] ?? []).map((x, j) => (j === i ? { ...x, end: e.target.value } : x)) })
                      }
                    />
                    <button
                      type="button"
                      className="btn btn-ghost btn-sm"
                      aria-label={`Remove ${k} ${i + 1}`}
                      onClick={() => set({ [k]: (d[k] ?? []).filter((_, j) => j !== i) })}
                    >
                      ✕
                    </button>
                  </div>
                ))}
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => set({ [k]: [...(d[k] ?? []), { start: "", end: "" }] })}
                >
                  + Window
                </button>
              </fieldset>
            ))}
          </div>
          <label className="field-inline">
            <input
              type="checkbox"
              checked={!!d.allowHeroWar}
              onChange={(e) => set({ allowHeroWar: e.target.checked })}
            />
            Allow hero upgrades during war/CWL (user override of R9.5)
          </label>

          <fieldset className="fieldset">
            <legend>Heroes</legend>
            {d.heroes.map((x, i) => (
              <div className="row-inputs" key={i}>
                <input
                  className="input"
                  value={x.name}
                  placeholder="name"
                  aria-label={`Hero ${i + 1} name`}
                  onChange={(e) => upd("heroes", i, { name: e.target.value })}
                />
                <label className="field-inline">
                  <input
                    type="checkbox"
                    checked={x.available}
                    onChange={(e) => upd("heroes", i, { available: e.target.checked })}
                  />{" "}
                  available
                </label>
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  step="0.1"
                  placeholder="upgrading h"
                  value={x.hours}
                  aria-label={`Hero ${i + 1} upgrading hours`}
                  onChange={(e) => upd("heroes", i, { hours: e.target.value })}
                />
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Remove hero ${i + 1}`}
                  onClick={() => del("heroes", i)}
                >
                  ✕
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => set({ heroes: [...d.heroes, { name: "", available: true, hours: "" }] })}
            >
              + Hero
            </button>
          </fieldset>

          <fieldset className="fieldset">
            <legend>Upgrade candidates</legend>
            {d.candidates.length === 0 && <p className="empty">No candidates yet.</p>}
            {d.candidates.map((c, i) => (
              <div className="cand-row" key={i}>
                <input
                  className="input"
                  value={c.name}
                  placeholder="name"
                  aria-label={`Candidate ${i + 1} name`}
                  onChange={(e) => upd("candidates", i, { name: e.target.value })}
                />
                <select
                  className="input"
                  value={c.category}
                  aria-label={`Candidate ${i + 1} category`}
                  onChange={(e) => upd("candidates", i, { category: e.target.value as CandidateCategory })}
                >
                  {(["lab", "hero", "pet", "equipment", "defense", "economy", "wall", "other"] as const).map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
                {c.category === "hero" && (
                  <input
                    className="input"
                    value={c.hero}
                    placeholder="hero name"
                    aria-label={`Candidate ${i + 1} hero`}
                    onChange={(e) => upd("candidates", i, { hero: e.target.value })}
                  />
                )}
                <select
                  className="input"
                  value={c.uses}
                  aria-label={`Candidate ${i + 1} slot`}
                  onChange={(e) => upd("candidates", i, { uses: e.target.value as CandRow["uses"] })}
                >
                  <option value="">default slot</option>
                  <option value="builder">builder</option>
                  <option value="lab">lab</option>
                  <option value="pet_house">pet house</option>
                  <option value="blacksmith">blacksmith</option>
                  <option value="none">no slot</option>
                </select>
                <input
                  className="input input-num"
                  type="number"
                  min={0.1}
                  step="0.1"
                  placeholder="hours"
                  value={c.hours}
                  aria-label={`Candidate ${i + 1} hours`}
                  onChange={(e) => upd("candidates", i, { hours: e.target.value })}
                />
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  placeholder="cost"
                  value={c.cost}
                  aria-label={`Candidate ${i + 1} cost`}
                  onChange={(e) => upd("candidates", i, { cost: e.target.value })}
                />
                <input
                  className="input"
                  value={c.resource}
                  placeholder="resource"
                  aria-label={`Candidate ${i + 1} resource`}
                  onChange={(e) => upd("candidates", i, { resource: e.target.value })}
                />
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  placeholder="priority"
                  value={c.priority}
                  aria-label={`Candidate ${i + 1} priority`}
                  onChange={(e) => upd("candidates", i, { priority: e.target.value })}
                />
                <input
                  className="input input-num"
                  type="number"
                  min={1}
                  placeholder="to level"
                  value={c.targetLevel ?? ""}
                  aria-label={`Candidate ${i + 1} target level`}
                  onChange={(e) => upd("candidates", i, { targetLevel: e.target.value })}
                />
                <label className="field-inline small">
                  <input
                    type="checkbox"
                    checked={!!c.useBook}
                    onChange={(e) => upd("candidates", i, { useBook: e.target.checked })}
                  />{" "}
                  use book
                </label>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Remove candidate ${i + 1}`}
                  onClick={() => del("candidates", i)}
                >
                  ✕
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() =>
                set({
                  candidates: [
                    ...d.candidates,
                    {
                      name: "",
                      category: "defense",
                      hero: "",
                      uses: "",
                      hours: "",
                      cost: "",
                      resource: "gold",
                      priority: "",
                    },
                  ],
                })
              }
            >
              + Candidate
            </button>
          </fieldset>

          <div className="grid-2">
            <fieldset className="fieldset">
              <legend>Resources</legend>
              {d.resources.map((r, i) => (
                <div className="row-inputs" key={i}>
                  <input
                    className="input"
                    value={r.name}
                    aria-label={`Resource ${i + 1} name`}
                    onChange={(e) => upd("resources", i, { name: e.target.value })}
                  />
                  <input
                    className="input input-num"
                    type="number"
                    min={0}
                    placeholder="stock"
                    value={r.amount}
                    aria-label={`Resource ${i + 1} amount`}
                    onChange={(e) => upd("resources", i, { amount: e.target.value })}
                  />
                  <input
                    className="input input-num"
                    type="number"
                    min={0}
                    placeholder="cap"
                    value={r.cap ?? ""}
                    aria-label={`Resource ${i + 1} storage cap`}
                    onChange={(e) => upd("resources", i, { cap: e.target.value })}
                  />
                  <input
                    className="input input-num"
                    type="number"
                    min={0}
                    placeholder="/h"
                    value={r.income ?? ""}
                    aria-label={`Resource ${i + 1} income per hour`}
                    onChange={(e) => upd("resources", i, { income: e.target.value })}
                  />
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Remove resource ${i + 1}`}
                    onClick={() => del("resources", i)}
                  >
                    ✕
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => set({ resources: [...d.resources, { name: "", amount: "" }] })}
              >
                + Resource
              </button>
            </fieldset>
            <fieldset className="fieldset">
              <legend>Rules</legend>
              {d.rules.map((r, i) => (
                <div className="cand-row" key={i}>
                  <select
                    className="input"
                    value={r.kind ?? "hold_hero_for_war"}
                    aria-label={`Rule ${i + 1} kind`}
                    onChange={(e) => upd("rules", i, { kind: e.target.value as RuleKind })}
                  >
                    <option value="hold_hero_for_war">hold hero for war</option>
                    <option value="no_hero_upgrade_during_cwl">no hero upgrade in CWL</option>
                    <option value="max_builders_on_category">max builders on category</option>
                  </select>
                  {r.kind === "max_builders_on_category" && (
                    <input
                      className="input"
                      value={r.category ?? ""}
                      placeholder="category (e.g. wall)"
                      aria-label={`Rule ${i + 1} category`}
                      onChange={(e) => upd("rules", i, { category: e.target.value })}
                    />
                  )}
                  <input
                    className="input"
                    value={r.hero}
                    placeholder="hero (blank = all)"
                    aria-label={`Rule ${i + 1} hero`}
                    onChange={(e) => upd("rules", i, { hero: e.target.value })}
                  />
                  <input
                    className="input input-num"
                    type="number"
                    min={0}
                    placeholder="buffer min"
                    value={r.buffer}
                    aria-label={`Rule ${i + 1} buffer minutes`}
                    onChange={(e) => upd("rules", i, { buffer: e.target.value })}
                  />
                  <label className="field-inline">
                    <input
                      type="checkbox"
                      checked={r.enabled}
                      onChange={(e) => upd("rules", i, { enabled: e.target.checked })}
                    />{" "}
                    on
                  </label>
                  <button
                    type="button"
                    className="btn btn-ghost btn-sm"
                    aria-label={`Remove rule ${i + 1}`}
                    onClick={() => del("rules", i)}
                  >
                    ✕
                  </button>
                </div>
              ))}
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() =>
                  set({ rules: [...d.rules, { hero: "", buffer: "0", enabled: true, kind: "hold_hero_for_war" }] })
                }
              >
                + Rule
              </button>
              <p className="muted small">For “max builders”, the number box is the maximum.</p>
            </fieldset>
          </div>
          <fieldset className="fieldset">
            <legend>Magic items in stock</legend>
            {(d.items ?? []).map((it, i) => (
              <div className="row-inputs" key={i}>
                <input
                  className="input"
                  value={it.name}
                  placeholder="e.g. book_of_building"
                  aria-label={`Item ${i + 1} name`}
                  onChange={(e) =>
                    set({ items: (d.items ?? []).map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })
                  }
                />
                <input
                  className="input input-num"
                  type="number"
                  min={0}
                  value={it.count}
                  aria-label={`Item ${i + 1} count`}
                  onChange={(e) =>
                    set({ items: (d.items ?? []).map((x, j) => (j === i ? { ...x, count: e.target.value } : x)) })
                  }
                />
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  aria-label={`Remove item ${i + 1}`}
                  onClick={() => set({ items: (d.items ?? []).filter((_, j) => j !== i) })}
                >
                  ✕
                </button>
              </div>
            ))}
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => set({ items: [...(d.items ?? []), { name: "", count: "1" }] })}
            >
              + Item
            </button>
          </fieldset>
          <label className="field">
            <span>Plan horizon (h)</span>
            <input
              className="input input-num"
              type="number"
              min={1}
              value={d.horizonHours}
              onChange={(e) => set({ horizonHours: e.target.value })}
            />
          </label>
          <button type="button" className="btn btn-primary btn-lg" onClick={plan} disabled={busy}>
            {busy ? "Planning…" : "Plan upgrades"}
          </button>
          {err && (
            <div className="banner banner-danger" role="alert">
              {err}
            </div>
          )}
        </section>

        <VillageResult res={res} sentInput={sentInput} busy={busy} />
      </div>
    </div>
  );
}
