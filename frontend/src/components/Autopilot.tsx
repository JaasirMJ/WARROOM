import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { AutopilotStopped, Pilot, type PilotControl } from "../lib/autopilot";
import { DEMO_STEPS, type DemoContext } from "../lib/demoScript";
import { friendlyError } from "../lib/polling";
import type { Profile } from "../lib/profile";
import { useSession } from "../lib/session";
import { speak, stopSpeaking } from "../lib/speech";
import { api } from "../services/api";
import type { DemoKit } from "../types/api";

type Phase = "idle" | "running" | "paused" | "error" | "done";

interface AutopilotState {
  phase: Phase;
  step: number;
  error: string | null;
  start: (speed: number, voice: boolean) => void;
}

const Ctx = createContext<AutopilotState | null>(null);

export function useAutopilot(): AutopilotState {
  const c = useContext(Ctx);
  if (!c) throw new Error("useAutopilot outside AutopilotProvider");
  return c;
}

/** The kit's sample commander as a profile, clearly marked as demo data (not from the API). */
export function demoProfile(kit: DemoKit): Profile {
  const heroes = kit.army.heroes_available ?? [];
  return {
    guest: false,
    loadedAt: Date.now(),
    village: null,
    warnings: ["Demo profile: sample data for the judges' demo, not loaded from the Clash of Clans API."],
    player: {
      source: "api",
      tag: "#DEMO",
      name: kit.player.name,
      town_hall: kit.player.town_hall,
      profile: {
        exp_level: null,
        trophies: null,
        best_trophies: null,
        war_stars: null,
        league: "Demo",
        role: null,
        war_preference: null,
        clan: { tag: "#DEMOCLAN", name: kit.player.clan, level: null },
      },
      heroes_available: heroes,
      hero_display_names: heroes.map((h) => h.replace(/_/g, " ")),
      hero_loadout: kit.army.hero_loadout ?? [],
      player_levels: kit.army.player_levels ?? {},
      unlocked_equipment: kit.army.unlocked_equipment ?? {},
      notes: [],
    },
  };
}

/**
 * Runs the judges' demo through the real app (D-44): a visible cursor, real inputs and buttons, real backend
 * calls. Lives above the routes so it keeps running while it navigates between pages.
 */
export function AutopilotProvider({ children }: { children: ReactNode }) {
  const { setProfile } = useSession();
  const [phase, setPhase] = useState<Phase>("idle");
  const [step, setStep] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const ctl = useRef<PilotControl>({ paused: false, stopped: false, speed: 1 });
  const voiceOn = useRef(true);
  const cursorRef = useRef<HTMLDivElement | null>(null);
  const ctxRef = useRef<DemoContext | null>(null);

  const runFrom = useCallback(async (from: number) => {
    const pilot = new Pilot(ctl.current, () => cursorRef.current);
    setError(null);
    setPhase("running");
    try {
      for (let i = from; i < DEMO_STEPS.length; i++) {
        setStep(i);
        if (voiceOn.current)
          speak(`Step ${i + 1}. ${DEMO_STEPS[i].title}. ${DEMO_STEPS[i].caption}`, { interrupt: true });
        await DEMO_STEPS[i].run(pilot, ctxRef.current!);
      }
      setPhase("done");
      if (voiceOn.current) speak("Demo complete. Every stage ran on the live app and backend.", { interrupt: true });
    } catch (e) {
      if (e instanceof AutopilotStopped) {
        setPhase("idle");
        return;
      }
      setError(friendlyError(e));
      setPhase("error");
    } finally {
      document.querySelectorAll(".ap-target").forEach((el) => el.classList.remove("ap-target"));
    }
  }, []);

  const start = useCallback(
    (speed: number, voice: boolean) => {
      ctl.current = { paused: false, stopped: false, speed };
      voiceOn.current = voice;
      setPhase("running");
      setStep(0);
      void (async () => {
        try {
          const kit = await api.demoKit();
          const blob = await (await fetch(api.demoBaseUrl)).blob();
          ctxRef.current = {
            kit,
            baseFile: new File([blob], "enemy-base.png", { type: "image/png" }),
            signInDemo: () => setProfile(demoProfile(kit)),
          };
          // start from a clean slate so the run is the same every time
          for (const k of ["warroom.army", "warroom.village", "warroom.villagePlan"]) localStorage.removeItem(k);
          await runFrom(0);
        } catch (e) {
          setError(friendlyError(e));
          setPhase("error");
        }
      })();
    },
    [runFrom, setProfile],
  );

  const togglePause = () => {
    ctl.current.paused = !ctl.current.paused;
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      if (ctl.current.paused) window.speechSynthesis.pause();
      else window.speechSynthesis.resume();
    }
    setPhase(ctl.current.paused ? "paused" : "running");
  };
  const stop = () => {
    ctl.current.stopped = true;
    ctl.current.paused = false;
    stopSpeaking();
    setPhase("idle");
  };
  const retry = () => {
    ctl.current = { ...ctl.current, paused: false, stopped: false };
    void runFrom(step);
  };

  const active = phase === "running" || phase === "paused" || phase === "error" || phase === "done";
  useEffect(() => {
    // room below the content so the caption bar never covers a control
    document.body.classList.toggle("ap-active", active);
  }, [active]);
  const s = DEMO_STEPS[step];
  return (
    <Ctx.Provider value={{ phase, step, error, start }}>
      {children}
      {(phase === "running" || phase === "paused") && <div ref={cursorRef} className="ap-cursor" aria-hidden="true" />}
      {active && (
        <div className="ap-bar" role="status" aria-live="polite">
          <div
            className="ap-progress"
            style={{ width: `${((step + (phase === "done" ? 1 : 0)) / DEMO_STEPS.length) * 100}%` }}
          />
          <div className="ap-text">
            <span className="ap-tag">AUTOPILOT DEMO</span>{" "}
            {phase === "done" ? (
              <strong>Demo complete: every stage ran on the live app and backend.</strong>
            ) : (
              <>
                <strong>
                  {step + 1}/{DEMO_STEPS.length} · {s.title}
                </strong>{" "}
                <span className="ap-crit">{s.criterion}</span>
                <br />
                <span>{phase === "error" ? `Stopped: ${error}` : s.caption}</span>
              </>
            )}
          </div>
          <div className="ap-actions">
            {(phase === "running" || phase === "paused") && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={togglePause}>
                {phase === "paused" ? "▶ Resume" : "❚❚ Pause"}
              </button>
            )}
            {phase === "error" && (
              <button type="button" className="btn btn-primary btn-sm" onClick={retry}>
                Retry this step
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={phase === "done" || phase === "error" ? () => setPhase("idle") : stop}
            >
              {phase === "done" || phase === "error" ? "Close" : "■ Stop"}
            </button>
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}
