import { useState, type FormEvent } from "react";
import { friendlyError } from "../lib/polling";
import { GUEST, PLAYER_TAG_KEY, type Profile } from "../lib/profile";
import { loadJSON, useSession } from "../lib/session";
import { api } from "../services/api";

/**
 * Sign-in by player tag: loads the player's profile from the official Clash of Clans API, then the war,
 * CWL and Raid Weekend schedule of their clan. No password: the tag only says whose public data to load.
 */
export function Login() {
  const { setProfile } = useSession();
  const [tag, setTag] = useState(() => loadJSON(PLAYER_TAG_KEY, ""));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      const player = await api.cocArmy(tag);
      const clanTag = player.profile?.clan?.tag;
      const warnings: string[] = [];
      let village = null;
      if (clanTag) {
        try {
          village = await api.cocVillage(clanTag);
        } catch (ve) {
          warnings.push(`Clan schedule not loaded: ${friendlyError(ve)}`);
        }
      } else {
        warnings.push("You are not in a clan, so there is no war or CWL schedule to load.");
      }
      const p: Profile = { guest: false, player, village, loadedAt: Date.now(), warnings };
      setProfile(p);
    } catch (pe) {
      setErr(friendlyError(pe));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page login-page">
      <section className="card login-card">
        <h1 className="page-title">Welcome to the War Room</h1>
        <p>
          Enter your player tag. WARROOM loads your Town Hall, heroes, equipment, levels and your clan&apos;s war
          schedule from the official Clash of Clans API.
        </p>
        <form onSubmit={(e: FormEvent) => void submit(e)} aria-label="Load your profile">
          <label className="field">
            <span>Player tag</span>
            <input
              className="input"
              value={tag}
              placeholder="#2PP"
              autoComplete="off"
              onChange={(e) => setTag(e.target.value)}
            />
          </label>
          <div className="actions">
            <button type="submit" className="btn btn-primary" disabled={!tag.trim() || busy}>
              {busy ? "Loading your profile…" : "Load my profile"}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => setProfile({ ...GUEST, loadedAt: Date.now() })}
            >
              Continue as guest
            </button>
          </div>
        </form>
        {err && (
          <div className="banner banner-warning" role="alert">
            {err} You can continue as a guest and type your details in.
          </div>
        )}
        <p className="muted small">
          Find your tag in the game under your profile. The API cannot see base layouts: you scan your base with a
          screenshot after signing in. Nothing is sent anywhere except the official API, through your own backend.
        </p>
      </section>
    </div>
  );
}
