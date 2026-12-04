import { useSession } from "../lib/session";

export function SystemBanners() {
  const { health, healthError } = useSession();
  if (healthError) {
    return (
      <div className="banner banner-danger" role="alert">
        ⚠ Backend offline: {healthError}
      </div>
    );
  }
  if (!health) return null;
  return (
    <div className="banner-stack">
      {health.llm_provider === "mock" && (
        <div className="banner banner-special" role="status">
          ◆ Mock mode: agent outputs are simulated, not real analysis.
        </div>
      )}
      {!health.llm_configured && (
        <div className="banner banner-danger" role="alert">
          ✖ LLM not configured: {health.config_error}. Village mode still works.
        </div>
      )}
      {!health.game_data_verified && (
        <div className="banner banner-warning" role="status">
          ▲ Unverified game data{health.game_data_version ? ` (${health.game_data_version})` : ""}: every approval is
          provisional until the team verifies troop, spell and hero values.
        </div>
      )}
    </div>
  );
}
