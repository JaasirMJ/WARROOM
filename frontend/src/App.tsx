import { useEffect } from "react";
import { SystemBanners } from "./components/Banners";
import { Battle } from "./pages/Battle";
import { Overview } from "./pages/Overview";
import { Village } from "./pages/Village";
import { WarRoom } from "./pages/WarRoom";
import { History, Intel } from "./pages/Intel";
import { Rules } from "./pages/Rules";
import { friendlyError } from "./lib/polling";
import { Link, usePath } from "./lib/router";
import { useSession } from "./lib/session";
import { api } from "./services/api";

const ROUTES: { path: string; label: string; icon: string }[] = [
  { path: "/", label: "Overview", icon: "⌂" },
  { path: "/battle", label: "Battle", icon: "⚔" },
  { path: "/village", label: "Village", icon: "⚒" },
  { path: "/war-room", label: "War Room", icon: "◈" },
  { path: "/history", label: "History", icon: "⌛" },
  { path: "/rules", label: "Rules", icon: "§" },
  { path: "/intel", label: "Intel", icon: "◎" },
];

export function App() {
  const path = usePath();
  const { setHealth } = useSession();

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
    ) : path === "/" ? (
      <Overview />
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
          {ROUTES.map((r) => (
            <Link
              key={r.path}
              to={r.path}
              className={`nav-link ${path === r.path ? "active" : ""}`}
              ariaCurrent={path === r.path}
            >
              <span aria-hidden="true">{r.icon}</span> {r.label}
            </Link>
          ))}
        </nav>
      </header>
      <main className="main">
        <SystemBanners />
        {page ?? (
          <div className="page">
            <section className="card">
              <h2>Page not found</h2>
              <Link to="/">Back to the overview</Link>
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
