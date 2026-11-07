import { afterEach, describe, expect, it, vi } from "vitest";
import { canControl, replayClient, ReplayState } from "../src/api/replay";

const cap = {
  protocol_version: 1,
  simulated: true,
  replay: true,
  commands: ["create", "start", "pause", "step", "reset", "retrieve"],
  memory_isolation: "session_local_synthetic",
  provider_bank_verified: false,
  cold_learning: false,
  blocker: "Cold learning disabled",
};
const ready = () =>
  ReplayState.parse({
    session_id: "test-session",
    seed: 42,
    profile: "synthetic_history",
    revision: 1,
    generation: 1,
    status: "ready",
    cursor: 0,
    total_events: 3,
    acknowledged_command: "create",
    capabilities: cap,
    memory: [],
    events: [],
    provider_traces: [],
    simulated: true,
    executed: false,
  });
afterEach(() => vi.unstubAllGlobals());
describe("backend replay contract", () => {
  it("requires confirmed capabilities, lifecycle, and an acknowledged session", () => {
    expect(canControl(undefined, "start")).toBe(false);
    const s = ready();
    expect(canControl(s, "start")).toBe(true);
    expect(canControl(s, "pause")).toBe(false);
    expect(canControl(s, "step", true)).toBe(false);
    expect(canControl(s, "reset", false, true)).toBe(false);
    s.capabilities.commands = [];
    expect(canControl(s, "start")).toBe(false);
  });
  it("sends explicit session and revision and accepts only matching acknowledgement", async () => {
    const fetch = vi
      .fn()
      .mockResolvedValue(
        new Response(
          JSON.stringify({
            ...ready(),
            revision: 2,
            status: "running",
            acknowledged_command: "start",
          }),
        ),
      );
    vi.stubGlobal("fetch", fetch);
    const result = await replayClient("http://test").control(ready(), "start");
    expect(result.status).toBe("running");
    expect(fetch.mock.calls[0][0]).toBe(
      "http://test/replay/sessions/test-session/control",
    );
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({
      command: "start",
      expected_revision: 1,
    });
  });
  it.each([
    {},
    { ...ready(), session_id: "wrong" },
    { ...ready(), acknowledged_command: "pause" },
    { ...ready(), executed: true },
    { ...ready(), provider_traces: [{ provider: "invented" }] },
  ])("rejects malformed, unsafe or mismatched responses", async (response) => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify(response))),
    );
    await expect(
      replayClient("http://test").control(ready(), "start"),
    ).rejects.toThrow();
  });
  it("rejects stale transitions and mismatched retrieve/create", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation(async () => new Response(JSON.stringify(ready()))),
    );
    await expect(replayClient("").get("other")).rejects.toThrow(
      "acknowledgement",
    );
    await expect(replayClient("").create(43)).rejects.toThrow(
      "acknowledgement",
    );
  });
  it.each([409, 503])(
    "does not invent an acknowledgement on HTTP %s",
    async (status) => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(new Response("", { status })),
      );
      await expect(replayClient("").control(ready(), "reset")).rejects.toThrow(
        /Refresh state/,
      );
    },
  );
});
