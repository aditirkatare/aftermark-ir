import { useEffect, useState } from "react";
import { api } from "../api/client";
import {
  canControl,
  replayApi,
  type ReplayState,
  type ReplayCapabilities,
  type ReplayCommand,
} from "../api/replay";
import type { Incident } from "../types/contracts";
import { FixtureReplayPreview } from "./FixtureReplayPreview";

const STORAGE_KEY = "aftermark-replay-session-v1";
export function ReplayLab({ incidents }: { incidents: Incident[] }) {
  if (api.kind === "simulation")
    return <FixtureReplayPreview incidents={incidents} />;
  return <BackendReplay />;
}

function BackendReplay() {
  const [capabilities, setCapabilities] = useState<ReplayCapabilities>();
  const [state, setState] = useState<ReplayState>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");
  const [selection, setSelection] = useState(0);
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setBusy(true);
    setError("");
    (async () => {
      const cap = await replayApi.capabilities(controller.signal);
      if (!active) return;
      setCapabilities(cap);
      const id = sessionStorage.getItem(STORAGE_KEY);
      if (id) {
        const snapshot = await replayApi.get(id, controller.signal);
        if (active) {
          setState(snapshot);
          setSelection(Math.max(0, snapshot.cursor - 1));
        }
      }
    })()
      .catch((e) => {
        if (active) setError(String(e.message));
      })
      .finally(() => {
        if (active) setBusy(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [retry]);

  useEffect(() => {
    if (!state || state.status !== "running" || busy || error) return;
    const controller = new AbortController();
    let active = true;
    const timer = window.setTimeout(() => {
      replayApi
        .get(state.session_id, controller.signal)
        .then((snapshot) => {
          if (!active) return;
          if (
            snapshot.revision < state.revision ||
            snapshot.seed !== state.seed ||
            snapshot.generation < state.generation
          )
            throw Error("Stale replay snapshot; refresh state.");
          setState(snapshot);
          setSelection(Math.max(0, snapshot.cursor - 1));
        })
        .catch((e) => {
          if (active) setError(String(e.message));
        });
    }, 500);
    return () => {
      active = false;
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [state, busy, error]);

  async function create() {
    setBusy(true);
    setError("");
    try {
      const snapshot = await replayApi.create(42);
      sessionStorage.setItem(STORAGE_KEY, snapshot.session_id);
      setState(snapshot);
      setSelection(0);
    } catch (e) {
      setError(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  }
  async function control(command: ReplayCommand) {
    if (!canControl(state, command, busy, !!error) || !state) return;
    setBusy(true);
    setError("");
    try {
      const snapshot = await replayApi.control(state, command);
      setState(snapshot);
      setSelection(Math.max(0, snapshot.cursor - 1));
    } catch (e) {
      setError(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  }
  const event = state?.events[selection];
  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">BACKEND REPLAY / SYNTHETIC SCENARIOS</div>
          <h1 tabIndex={-1}>Replay Lab</h1>
          <p>
            SIMULATED · seed {state?.seed ?? 42} · no operational action
            executes
          </p>
        </div>
      </div>
      <section className="panel">
        <h2>Guided replay</h2>
        <p>
          Start advances the backend clock. Pause stops it. Step advances one
          incident. Reset clears only this session’s synthetic history.
        </p>
        {busy && <p role="status">Waiting for backend acknowledgement…</p>}
        {error && (
          <p role="alert">
            {error} Displayed state is the last acknowledged snapshot.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {!state && (
            <button
              disabled={
                busy ||
                !!error ||
                !capabilities?.replay ||
                !capabilities.commands.includes("create")
              }
              onClick={create}
            >
              Create session
            </button>
          )}
          {(["start", "pause", "step", "reset"] as const).map((command) => (
            <button
              key={command}
              disabled={!canControl(state, command, busy, !!error)}
              onClick={() => control(command)}
            >
              {command === "reset"
                ? "Reset demo"
                : command[0].toUpperCase() + command.slice(1)}
            </button>
          ))}
          <button disabled={busy} onClick={() => setRetry((n) => n + 1)}>
            Refresh state
          </button>
          {error && (
            <button
              disabled={busy}
              onClick={() => {
                sessionStorage.removeItem(STORAGE_KEY);
                setState(undefined);
                setRetry((n) => n + 1);
              }}
            >
              Forget local session reference
            </button>
          )}
        </div>
        <p className="notice">
          {capabilities?.blocker ??
            "Checking backend capabilities. Controls remain disabled until confirmed."}
        </p>
        {state && (
          <p role="status">
            Backend state: {state.status} · revision {state.revision} ·
            generation {state.generation} · {state.cursor}/3 events ·
            acknowledgement: {state.acknowledged_command}
          </p>
        )}
        {state && (
          <p className="muted" style={{ overflowWrap: "anywhere" }}>
            Session: {state.session_id}
          </p>
        )}
        <p>
          Memory isolation:{" "}
          {capabilities ? "session-local synthetic history" : "not confirmed"}.
          Cold learning: disabled. No provider traces or model measurements.
        </p>
      </section>
      <section className="panel">
        <h2>Backend replay events</h2>
        {!state?.events.length && <p>No events acknowledged yet.</p>}
        <div className="flex flex-wrap gap-2">
          {state?.events.map((e, index) => (
            <button
              key={e.event_id}
              aria-pressed={selection === index}
              onClick={() => setSelection(index)}
            >
              {e.incident.incident_id}
            </button>
          ))}
        </div>
        {event && (
          <>
            <h3>
              {event.incident.incident_id} · {event.kind.replaceAll("_", " ")}
            </h3>
            <p>{event.description}</p>
            <p>Logical simulation time: {event.simulated_at}</p>
            <ul>
              {event.incident.evidence.map((e) => (
                <li key={e.id}>
                  {e.label}: {e.value} <small>({e.id})</small>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      <h2>Memory ON / OFF comparison</h2>
      <p>
        Same backend evidence snapshot, synthetic history only. No Hindsight
        recall, cold learning, provider latency or model performance is claimed.
      </p>
      {event && (
        <div className="comparison">
          {event.comparison.map((c) => (
            <section key={c.mode} className="comparison-mode">
              <h3>
                {c.mode === "memory_off"
                  ? "M0 · Current evidence only"
                  : "M2 · Memory + validity gate"}
              </h3>
              <p>
                Evidence: {event.incident.incident_id} / revision{" "}
                {c.input_revision}. Historical remediation:{" "}
                <strong>{c.gate.status}</strong>.
              </p>
              <p>
                {c.mode === "memory_off"
                  ? "Memory OFF: no historical context."
                  : "Memory ON: unverified synthetic history, not provider recall."}
              </p>
              {c.memory.map((m) => (
                <p key={m.source_event}>
                  SYNTHETIC {m.source_incident}: historical simulated success ·{" "}
                  {m.candidate_action} · source event {m.source_event}
                </p>
              ))}
              <ul>
                {c.gate.checks.map((check) => (
                  <li key={check.code}>
                    <strong>
                      {check.code}: {check.status}
                    </strong>{" "}
                    · {check.current}
                    <p>{check.explanation}</p>
                  </li>
                ))}
              </ul>
              <p>
                SIMULATED recommendation: {c.recommended_next_step} No
                diagnostic executes.
              </p>
            </section>
          ))}
        </div>
      )}
    </>
  );
}
