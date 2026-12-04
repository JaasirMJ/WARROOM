import { useEffect, useMemo, useState } from "react";
import { Badge, type Tone } from "../components/Badges";
import { friendlyError } from "../lib/polling";
import { api } from "../services/api";
import type { RuleEntry, UserRule } from "../types/api";

const KIND_TONE: Record<string, Tone> = { HARD: "danger", SOFT: "warning", CONFIG: "special", INFO: "muted" };
const STATUS_TONE: Record<string, Tone> = { enforced: "success", partial: "warning", config: "special", info: "muted" };
const KINDS: UserRule["kind"][] = [
  "never_use_troop",
  "max_run_cost_usd",
  "farming_only",
  "allowed_attack_styles",
  "hold_hero_for_war",
  "no_hero_upgrade_during_cwl",
  "max_builders_on_category",
];

export function Rules() {
  const [catalog, setCatalog] = useState<RuleEntry[]>([]);
  const [filter, setFilter] = useState("");
  const [userRules, setUserRules] = useState<UserRule[]>([]);
  const [draft, setDraft] = useState<UserRule>({
    id: "",
    kind: "never_use_troop",
    enabled: true,
    troop: "",
    styles: [],
  });
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api
      .catalog()
      .then(setCatalog)
      .catch((e) => setMsg(friendlyError(e)));
    api
      .getRules()
      .then(setUserRules)
      .catch((e) => setMsg(friendlyError(e)));
  }, []);
  const shown = useMemo(
    () =>
      catalog.filter(
        (r) => !filter || `${r.id} ${r.section} ${r.text} ${r.kind}`.toLowerCase().includes(filter.toLowerCase()),
      ),
    [catalog, filter],
  );

  async function save(next: UserRule[]) {
    try {
      setUserRules(await api.putRules(next));
      setMsg("Saved. User rules are HARD rules for the Verifier and the village planner (R12.4).");
    } catch (e) {
      setMsg(friendlyError(e));
    }
  }
  async function toggle(r: UserRule) {
    try {
      await api.toggleRule(r.id, !r.enabled);
      setUserRules(await api.getRules());
      setMsg(`Rule '${r.id}' ${r.enabled ? "disabled" : "enabled"} (override logged).`);
    } catch (e) {
      setMsg(friendlyError(e));
    }
  }
  function add() {
    const id = draft.id.trim() || `${draft.kind}_${userRules.length + 1}`;
    const rule: UserRule = {
      ...draft,
      id,
      troop: draft.troop || null,
      category: draft.category || null,
      styles: (draft.styles ?? []).filter(Boolean),
    };
    void save([...userRules.filter((r) => r.id !== id), rule]);
  }

  return (
    <div className="page">
      <h1 className="page-title">Rules</h1>
      <section className="card">
        <h2>Your rules (persistent, enforced as HARD)</h2>
        {userRules.length === 0 ? (
          <p className="empty">No saved rules yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>On</th>
                  <th>Id</th>
                  <th>Kind</th>
                  <th>Details</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {userRules.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <input
                        type="checkbox"
                        checked={r.enabled}
                        aria-label={`Toggle ${r.id}`}
                        onChange={() => toggle(r)}
                      />
                    </td>
                    <td>
                      <code>{r.id}</code>
                    </td>
                    <td>{r.kind.replace(/_/g, " ")}</td>
                    <td className="small">
                      {[
                        r.troop && `troop ${r.troop}`,
                        r.hero && `hero ${r.hero}`,
                        r.category && `category ${r.category}`,
                        r.value != null && `value ${r.value}`,
                        (r.styles ?? []).length > 0 && `styles ${(r.styles ?? []).join(", ")}`,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => save(userRules.filter((x) => x.id !== r.id))}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <fieldset className="fieldset">
          <legend>Add a rule</legend>
          <div className="cand-row">
            <select
              className="input"
              value={draft.kind}
              aria-label="Rule kind"
              onChange={(e) => setDraft({ ...draft, kind: e.target.value as UserRule["kind"] })}
            >
              {KINDS.map((k) => (
                <option key={k} value={k}>
                  {k.replace(/_/g, " ")}
                </option>
              ))}
            </select>
            <input
              className="input"
              aria-label="Rule id (optional)"
              placeholder="id (optional)"
              value={draft.id}
              onChange={(e) => setDraft({ ...draft, id: e.target.value })}
            />
            {draft.kind === "never_use_troop" && (
              <input
                className="input"
                aria-label="Troop name"
                placeholder="troop"
                value={draft.troop ?? ""}
                onChange={(e) => setDraft({ ...draft, troop: e.target.value })}
              />
            )}
            {(draft.kind === "hold_hero_for_war" || draft.kind === "no_hero_upgrade_during_cwl") && (
              <input
                className="input"
                aria-label="Hero (blank = all heroes)"
                placeholder="hero (blank = all)"
                value={draft.hero ?? ""}
                onChange={(e) => setDraft({ ...draft, hero: e.target.value || null })}
              />
            )}
            {draft.kind === "max_builders_on_category" && (
              <input
                className="input"
                aria-label="Upgrade category"
                placeholder="category (e.g. wall)"
                value={draft.category ?? ""}
                onChange={(e) => setDraft({ ...draft, category: e.target.value })}
              />
            )}
            {draft.kind === "allowed_attack_styles" && (
              <input
                className="input"
                aria-label="Allowed attack styles"
                placeholder="styles, comma separated (e.g. hybrid)"
                value={(draft.styles ?? []).join(",")}
                onChange={(e) =>
                  setDraft({ ...draft, styles: (e.target.value as string).split(",").map((x: string) => x.trim()) })
                }
              />
            )}
            {["max_run_cost_usd", "hold_hero_for_war", "max_builders_on_category"].includes(draft.kind) && (
              <input
                aria-label="Rule value"
                className="input input-num"
                type="number"
                min={0}
                step="0.01"
                placeholder={
                  draft.kind === "max_run_cost_usd"
                    ? "USD"
                    : draft.kind === "hold_hero_for_war"
                      ? "buffer min"
                      : "max builders"
                }
                value={draft.value ?? ""}
                onChange={(e) => setDraft({ ...draft, value: e.target.value === "" ? null : Number(e.target.value) })}
              />
            )}
            <button type="button" className="btn btn-primary btn-sm" onClick={add}>
              Add rule
            </button>
          </div>
        </fieldset>
        {msg && (
          <p className="small" role="status">
            {msg}
          </p>
        )}
      </section>

      <section className="card">
        <div className="card-title-row">
          <h2>WARROOM_RULES catalog ({catalog.length})</h2>
          <input
            className="input"
            style={{ maxWidth: "18rem" }}
            placeholder="Filter rules…"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Filter rules"
          />
        </div>
        <p className="muted small">
          Every rule from the rules spec, its type, and exactly what in WARROOM enforces it. Agents cite these ids.
        </p>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Id</th>
                <th>Type</th>
                <th>Rule</th>
                <th>Enforced by</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.id} className={`rule-row-${r.kind}`}>
                  <td>
                    <code>{r.id}</code>
                    <div className="muted small">{r.section}</div>
                  </td>
                  <td>
                    <Badge tone={KIND_TONE[r.kind] ?? "muted"}>{r.kind}</Badge>
                  </td>
                  <td>
                    {r.text}
                    {r.note && <div className="muted small">{r.note}</div>}
                  </td>
                  <td className="small">{r.enforced_by}</td>
                  <td>
                    <Badge tone={STATUS_TONE[r.status] ?? "muted"}>{r.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
