import { describe, expect, it } from "vitest";
import { ApiError } from "../services/api";
import { friendlyError, MSG_LOST, MSG_OFFLINE, pollRun } from "./polling";

type Reply = { status: number; body: unknown } | "network";

function fakeFetch(replies: Reply[]) {
  let i = 0;
  globalThis.fetch = (async () => {
    const r = replies[Math.min(i++, replies.length - 1)];
    if (r === "network") throw new TypeError("Failed to fetch");
    return { ok: r.status < 400, status: r.status, json: async () => r.body } as Response;
  }) as typeof fetch;
}

describe("polling rules (F-23)", () => {
  it("stops when the run leaves running", async () => {
    fakeFetch([
      { status: 200, body: { run_id: "r", state: "done", report: null } },
      { status: 200, body: [] },
    ]);
    const end = await pollRun("r", () => undefined, new AbortController().signal);
    expect(end.kind).toBe("finished");
  });
  it("UC-B21 stops on 404 with the restart message", async () => {
    fakeFetch([{ status: 404, body: { error: "Run not found" } }]);
    const end = await pollRun("r", () => undefined, new AbortController().signal);
    expect(end).toEqual({ kind: "lost", message: MSG_LOST });
  });
  it("gives up after three network errors", async () => {
    fakeFetch(["network"]);
    const end = await pollRun("r", () => undefined, new AbortController().signal);
    expect(end).toEqual({ kind: "offline", message: MSG_OFFLINE });
  }, 10000);
  it("stops immediately when aborted", async () => {
    fakeFetch([{ status: 200, body: { run_id: "r", state: "running" } }]);
    const ctrl = new AbortController();
    ctrl.abort();
    expect((await pollRun("r", () => undefined, ctrl.signal)).kind).toBe("aborted");
  });
  it("explains 429 and offline errors in plain words", () => {
    expect(friendlyError(new ApiError(429, "x"))).toContain("Too many runs");
    expect(friendlyError(new ApiError(0, "x"))).toBe(MSG_OFFLINE);
    expect(friendlyError(new Error("boom"))).toContain("Something went wrong");
  });
});
