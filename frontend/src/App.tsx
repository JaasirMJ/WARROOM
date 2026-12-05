import { useEffect, useState } from "react";
import { SystemBanners } from "./components/Banners";
import { Battle } from "./pages/Battle";
import { Demo } from "./pages/Demo";
import { Home } from "./pages/Home";
import { MODES, modeOf, type Mode } from "./lib/modes";
import { Village } from "./pages/Village";
import { WarRoom } from "./pages/WarRoom";
import { History, Intel } from "./pages/Intel";
import { Rules } from "./pages/Rules";
import { friendlyError } from "./lib/polling";
import { Link, usePath } from "./lib/router";
import { useSession } from "./lib/session";
import { api } from "./services/api";

export function App() {
  const path = usePath();
  const { setHealth, profile, setProfile } = useSession();
  const [lastMode, setLastMode] = useState<Mode | null>(null);
  const mode = modeOf(path, lastMode);
  useEffect(() => {
    if (mode) setLastMode(mode);
  }, [mode]);

  useEffect(() => {
    let alive = true;
    const check = () =>
      api
        .health()
        .then((h) => alive && setHealth(h, null))
        .catch((e) => alive && setHealth(null, friendlyError(e)));
    void check();
    const t = setInterval(check, 15000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [setHealth]);

  const page =
    path === "/battle" ? (
      <Battle />
    ) : path === "/village" ? (
      <Village />
    ) : path === "/war-room" ? (
      <WarRoom />
    ) : path === "/history" ? (
      <History />
    ) : path === "/rules" ? (
      <Rules />
    ) : path === "/intel" ? (
      <Intel />
    ) : path === "/demo" ? (
      <Demo />
    ) : path === "/" ? (
      <Home />
    ) : null;

  return (
    <div className="app-root">
      <header className="nav">
        <Link to="/" className="brand">
          <span className="brand-mark" aria-hidden="true">
            ◆
          </span>{" "}
          WARROOM
        </Link>
        <nav aria-label="Main">
          <Link to="/" className={`nav-link ${path === "/" ? "active" : ""}`} ariaCurrent={path === "/"}>
            <span aria-hidden="true">⌂</span> Home
          </Link>
          {(Object.keys(MODES) as Mode[]).map((m) => (
            <Link
              key={m}
              to={MODES[m].home}
              className={`nav-link nav-mode ${mode === m ? "active" : ""}`}
              ariaCurrent={path === MODES[m].home}
            >
              <span aria-hidden="true">{MODES[m].icon}</span> {MODES[m].label}
            </Link>
          ))}
          <Link
            to="/demo"
            className={`nav-link nav-demo ${path === "/demo" ? "active" : ""}`}
            ariaCurrent={path === "/demo"}
          >
            <span aria-hidden="true">▶</span> Demo
          </Link>
        </nav>
        {profile && (
          <div className="player-chip">
            <span>{profile.player ? `${profile.player.name} · TH${profile.player.town_hall}` : "Guest"}</span>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setProfile(null)}>
              Switch player
            </button>
          </div>
        )}
      </header>
      {mode && (
        <div className="mode-bar">
          <nav aria-label={`${MODES[mode].label} pages`}>
            {MODES[mode].pages.map((r) => (
              <Link
                key={r.path}
                to={r.path}
                className={`mode-link ${path === r.path ? "active" : ""}`}
                ariaCurrent={path === r.path}
              >
                <span aria-hidden="true">{r.icon}</span> {r.label}
              </Link>
            ))}
          </nav>
          <ul className="mode-covers" aria-label={`${MODES[mode].label} covers`}>
            {MODES[mode].covers.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}
      <main className="main">
        <SystemBanners />
        {page ?? (
          <div className="page">
            <section className="card">
              <h2>Page not found</h2>
              <Link to="/">Back to the dashboard</Link>
            </section>
          </div>
        )}
      </main>
      <footer className="footer">
        Unofficial fan project. Not affiliated with or endorsed by Supercell. “Clash of Clans” is a trademark of
        Supercell. Advice only: WARROOM never plays for you.
      </footer>
    </div>
  );
}
