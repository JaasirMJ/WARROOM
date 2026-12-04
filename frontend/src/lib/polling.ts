// Run polling rules (spec 11, Battle step 3).
import { api, ApiError } from "../services/api";
import type { AgentEvent, RunStatusResponse } from "../types/api";

export const POLL_MS = 1000;
export const POLL_TIMEOUT_MS = 5 * 60 * 1000;
export const MAX_NETWORK_ERRORS = 3;

export type PollEnd =
  | { kind: "finished"; status: RunStatusResponse }
  | { kind: "lost"; message: string }
  | { kind: "offline"; message: string }
  | { kind: "timeout"; message: string }
  | { kind: "aborted" };

export const MSG_LOST = "This run is no longer available (the backend restarted). Upload the image again.";
export const MSG_OFFLINE = "The backend is not responding. Check that it is running, then try again.";
export const MSG_TIMEOUT = "The run took longer than 5 minutes. Check the War Room for its events.";

const sleep = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const t = setTimeout(resolve, ms);
    signal.addEventListener(
      "abort",
      () => {
        clearTimeout(t);
        resolve();
      },
      { once: true },
    );
  });

/** Polls /runs/{id} and /runs/{id}/events every second until the run leaves "running". */
export async function pollRun(
  runId: string,
  onUpdate: (status: RunStatusResponse | null, events: AgentEvent[]) => void,
  signal: AbortSignal,
): Promise<PollEnd> {
  const started = Date.now();
  let networkErrors = 0;
  while (!signal.aborted) {
    if (Date.now() - started > POLL_TIMEOUT_MS) return { kind: "timeout", message: MSG_TIMEOUT };
    try {
      const [status, events] = await Promise.all([api.run(runId, signal), api.events(runId, signal)]);
      networkErrors = 0;
      onUpdate(status, events);
      if (status.state !== "running") return { kind: "finished", status };
    } catch (e) {
      if (signal.aborted || (e as Error).name === "AbortError") return { kind: "aborted" };
      if (e instanceof ApiError && e.status === 404) return { kind: "lost", message: MSG_LOST };
      networkErrors += 1;
      if (networkErrors >= MAX_NETWORK_ERRORS) return { kind: "offline", message: MSG_OFFLINE };
    }
    await sleep(POLL_MS, signal);
  }
  return { kind: "aborted" };
}

export function friendlyError(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 429) return "Too many runs are in progress. Wait a few seconds and try again.";
    if (e.status === 0) return MSG_OFFLINE;
    return e.message;
  }
  return "Something went wrong. Please try again.";
}
