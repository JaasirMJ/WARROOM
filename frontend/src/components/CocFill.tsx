import { useState } from "react";
import { applyArmyFill, applyVillageFill } from "../lib/cocFill";
import { friendlyError } from "../lib/polling";
import { loadJSON, saveJSON } from "../lib/session";
import { api } from "../services/api";
import type { ArmyDraft } from "./ArmyForm";
import type { CocArmyFill, CocVillageFill } from "../types/api";
import type { VillageDraft } from "../lib/villageDraft";

const PLAYER_KEY = "warroom.playerTag";
const CLAN_KEY = "warroom.clanTag";

function Status({ ok, err, notes }: { ok: string | null; err: string | null; notes: string[] }) {
  return (
    <>
      {err && (
        <div className="banner banner-warning" role="alert">
          {err}
        </div>
      )}
      {ok && (
        <p className="note" role="status">
          {ok}
        </p>
      )}
      {notes.length > 0 && (
        <ul className="muted small coc-notes">
          {notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
    </>
  );
}

/** Battle: fill Town Hall, heroes, levels and worn equipment from the player's tag (R14). */
export function ArmyCocFill({ onFill }: { onFill: (update: (d: ArmyDraft) => ArmyDraft) => void }) {
  const [tag, setTag] = useState(() => loadJSON(PLAYER_KEY, ""));
  const [busy, setBusy] = useState(false);
  const [ok, setOk] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const fill = () => {
    setBusy(true);
    saveJSON(PLAYER_KEY, tag);
    api
      .cocArmy(tag)
      .then((f: CocArmyFill) => {
        onFill((d) => applyArmyFill(d, f));
        setOk(
          `Filled from the Clash of Clans API: ${f.name}, TH${f.town_hall}, ${f.heroes_available.length} hero(es).`,
        );
        setNotes(f.notes);
        setErr(null);
      })
      .catch((e) => {
        setErr(friendlyError(e));
        setOk(null);
      })
      .finally(() => setBusy(false));
  };
  return (
    <details className="cc-details coc-fill">
      <summary>Fill from Clash of Clans (player tag)</summary>
      <div className="coc-row">
        <label className="field">
          <span>Your player tag</span>
          <input className="input" value={tag} placeholder="#2PP" onChange={(e) => setTag(e.target.value)} />
        </label>
        <button type="button" className="btn btn-secondary btn-sm" disabled={!tag.trim() || busy} onClick={fill}>
          {busy ? "Asking the API…" : "Fill army"}
        </button>
      </div>
      <Status ok={ok} err={err} notes={notes} />
    </details>
  );
}

/** Village: Town Hall and heroes from the player, war / CWL / raid windows from the clan (R14). */
export function VillageCocFill({ onFill }: { onFill: (update: (d: VillageDraft) => VillageDraft) => void }) {
  const [player, setPlayer] = useState(() => loadJSON(PLAYER_KEY, ""));
  const [clan, setClan] = useState(() => loadJSON(CLAN_KEY, ""));
  const [busy, setBusy] = useState(false);
  const [ok, setOk] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const fill = async () => {
    setBusy(true);
    saveJSON(PLAYER_KEY, player);
    saveJSON(CLAN_KEY, clan);
    const [a, v] = await Promise.allSettled([
      player.trim() ? api.cocArmy(player) : Promise.resolve(null),
      clan.trim() ? api.cocVillage(clan) : Promise.resolve(null),
    ]);
    const army: CocArmyFill | null = a.status === "fulfilled" ? a.value : null;
    const village: CocVillageFill | null = v.status === "fulfilled" ? v.value : null;
    const errors = [a, v].filter((r) => r.status === "rejected").map((r) => friendlyError(r.reason));
    if (army || village) onFill((d) => applyVillageFill(d, village, army));
    const parts = [
      army && `TH${army.town_hall} and ${army.hero_display_names.length} hero(es)`,
      village &&
        `war ${village.war_state}, ${village.cwl_windows.length} CWL day(s), ${village.raid_windows.length} raid window(s)`,
      village?.gold_pass_ends_in_minutes != null &&
        `gold pass season ends in ${(village.gold_pass_ends_in_minutes / 1440).toFixed(1)} days`,
    ].filter(Boolean);
    setOk(parts.length ? `Filled from the Clash of Clans API: ${parts.join("; ")}.` : null);
    setNotes([...(army?.notes ?? []), ...(village?.notes ?? [])]);
    setErr(errors.length ? errors.join(" ") : null);
    setBusy(false);
  };
  return (
    <details className="cc-details coc-fill">
      <summary>Fill from Clash of Clans (player and clan tag)</summary>
      <div className="coc-row">
        <label className="field">
          <span>Your player tag</span>
          <input className="input" value={player} placeholder="#2PP" onChange={(e) => setPlayer(e.target.value)} />
        </label>
        <label className="field">
          <span>Your clan tag</span>
          <input className="input" value={clan} placeholder="#CLAN" onChange={(e) => setClan(e.target.value)} />
        </label>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          disabled={(!player.trim() && !clan.trim()) || busy}
          onClick={() => void fill()}
        >
          {busy ? "Asking the API…" : "Fill village"}
        </button>
      </div>
      <p className="muted small">Builder timers, lab time and resources are not in the API: enter those yourself.</p>
      <Status ok={ok} err={err} notes={notes} />
    </details>
  );
}
