import { z } from "zod";
import { Check, Evidence } from "../types/contracts";

export const ReplayCommand = z.enum(["start", "pause", "step", "reset"]);
export type ReplayCommand = z.infer<typeof ReplayCommand>;
export const ReplayCapabilities = z.object({
  protocol_version: z.literal(1),
  simulated: z.literal(true),
  replay: z.boolean(),
  commands: z.array(z.string()),
  memory_isolation: z.literal("session_local_synthetic"),
  provider_bank_verified: z.literal(false),
  cold_learning: z.literal(false),
  blocker: z.string(),
});
const Memory = z.object({
  source_incident: z.string(),
  source_event: z.string(),
  candidate_action: z.literal("disable-new-checkout"),
  outcome: z.literal("historical_simulated_success"),
  provenance: z.literal("synthetic_fixture"),
  trust: z.literal("unverified"),
});
const Gate = z.object({
  status: z.enum(["blocked", "needs_review"]),
  policy_version: z.string(),
  input_revision: z.number().int(),
  checks: z.array(Check),
});
export const ReplayState = z
  .object({
    session_id: z.string().min(1),
    seed: z.number().int(),
    profile: z.literal("synthetic_history"),
    revision: z.number().int().positive(),
    generation: z.number().int().positive(),
    status: z.enum(["ready", "running", "paused", "completed"]),
    cursor: z.number().int().min(0).max(3),
    total_events: z.literal(3),
    acknowledged_command: z.enum([
      "create",
      "start",
      "pause",
      "step",
      "reset",
      "retrieve",
    ]),
    capabilities: ReplayCapabilities,
    memory: z.array(Memory),
    provider_traces: z.array(z.never()),
    simulated: z.literal(true),
    executed: z.literal(false),
    events: z.array(
      z.object({
        event_id: z.string(),
        sequence: z.number().int(),
        simulated_at: z.string(),
        kind: z.enum([
          "historical_simulated_success",
          "environment_change",
          "blocked_historical_remediation",
        ]),
        incident: z.object({
          incident_id: z.string(),
          service: z.string(),
          environment: z.string(),
          version: z.string(),
          flag: z.enum(["on", "absent"]),
          revision: z.number().int(),
          evidence: z.array(Evidence),
        }),
        description: z.string(),
        simulated: z.literal(true),
        executed: z.literal(false),
        comparison: z.array(
          z.object({
            mode: z.enum(["memory_on", "memory_off"]),
            input_revision: z.number().int(),
            memory_status: z.enum(["off", "synthetic_history"]),
            memory: z.array(Memory),
            gate: Gate,
            action_id: z.literal("read-only-diagnostic"),
            recommended_next_step: z.string(),
            executed: z.literal(false),
          }),
        ),
      }),
    ),
  })
  .superRefine((s, ctx) => {
    const invalid =
      s.cursor !== s.events.length ||
      (s.status === "completed") !== (s.cursor === 3) ||
      s.events.some(
        (e, i) =>
          e.sequence !== i + 1 ||
          e.comparison.length !== 2 ||
          e.comparison[0]?.mode !== "memory_off" ||
          e.comparison[1]?.mode !== "memory_on" ||
          JSON.stringify(e.comparison[0]?.gate) !==
            JSON.stringify(e.comparison[1]?.gate) ||
          e.comparison.some(
            (c) =>
              c.input_revision !== e.incident.revision ||
              c.gate.input_revision !== e.incident.revision ||
              (c.mode === "memory_off" &&
                (c.memory.length > 0 || c.memory_status !== "off")) ||
              (c.gate.status !== "blocked" &&
                c.gate.checks.some((check) => check.status === "fail")),
          ),
      );
    if (invalid)
      ctx.addIssue({ code: "custom", message: "Inconsistent replay snapshot" });
  });
export type ReplayState = z.infer<typeof ReplayState>;
export type ReplayCapabilities = z.infer<typeof ReplayCapabilities>;

export function canControl(
  s: ReplayState | undefined,
  c: ReplayCommand,
  busy = false,
  error = false,
) {
  if (
    !s ||
    busy ||
    error ||
    !s.capabilities.replay ||
    !s.capabilities.commands.includes(c)
  )
    return false;
  return (
    {
      start: ["ready", "paused"],
      pause: ["running"],
      step: ["ready", "paused"],
      reset: ["ready", "running", "paused", "completed"],
    } as Record<ReplayCommand, string[]>
  )[c].includes(s.status);
}

export function replayClient(base: string) {
  async function request<T>(
    path: string,
    schema: z.ZodType<T>,
    body?: unknown,
    signal?: AbortSignal,
  ): Promise<T> {
    const response = await fetch(`${base}/replay${path}`, {
      method: body ? "POST" : "GET",
      headers: { "Content-Type": "application/json" },
      ...(body ? { body: JSON.stringify(body) } : {}),
      signal: signal
        ? AbortSignal.any([signal, AbortSignal.timeout(15000)])
        : AbortSignal.timeout(15000),
    });
    if (!response.ok)
      throw Error(
        response.status === 409
          ? "Replay changed or command unavailable. Refresh state before continuing."
          : `Replay request failed (${response.status}). Refresh state; no success was confirmed.`,
      );
    const parsed = schema.safeParse(await response.json());
    if (!parsed.success)
      throw Error(
        "Inconsistent replay response; refresh state before continuing.",
      );
    return parsed.data;
  }
  function match(s: ReplayState, id: string, command: string) {
    if (s.session_id !== id || s.acknowledged_command !== command)
      throw Error("Replay acknowledgement does not match request.");
    return s;
  }
  return {
    capabilities: (signal?: AbortSignal) =>
      request("/capabilities", ReplayCapabilities, undefined, signal),
    create: async (seed: number) => {
      const s = await request("/sessions", ReplayState, {
        seed,
        profile: "synthetic_history",
      });
      if (
        s.seed !== seed ||
        s.acknowledged_command !== "create" ||
        s.status !== "ready" ||
        s.revision !== 1 ||
        s.cursor !== 0
      )
        throw Error("Replay creation acknowledgement does not match request.");
      return s;
    },
    get: async (id: string, signal?: AbortSignal) =>
      match(
        await request(
          `/sessions/${encodeURIComponent(id)}`,
          ReplayState,
          undefined,
          signal,
        ),
        id,
        "retrieve",
      ),
    control: async (previous: ReplayState, command: ReplayCommand) => {
      const s = match(
        await request(
          `/sessions/${encodeURIComponent(previous.session_id)}/control`,
          ReplayState,
          { command, expected_revision: previous.revision },
        ),
        previous.session_id,
        command,
      );
      const status =
        command === "start"
          ? "running"
          : command === "reset"
            ? "ready"
            : command === "step" && previous.cursor === 2
              ? "completed"
              : "paused";
      if (
        s.revision !== previous.revision + 1 ||
        s.seed !== previous.seed ||
        s.status !== status ||
        s.generation !== previous.generation + (command === "reset" ? 1 : 0) ||
        s.cursor !==
          (command === "reset"
            ? 0
            : previous.cursor + (command === "step" ? 1 : 0))
      )
        throw Error("Replay acknowledgement does not match transition.");
      return s;
    },
  };
}
export const replayApi = replayClient(
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000",
);
