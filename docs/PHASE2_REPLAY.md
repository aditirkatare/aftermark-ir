# Phase 2: deterministic incident replay

Replay is a backend-driven, non-executing simulator. Every event, observation,
historical outcome and comparison is explicitly synthetic. The existing Phase 1
validity gate and Hindsight recall/reflect/retain implementation remain intact.
The current user-requested sequence supersedes the earlier blueprint's
same-environment INC-102 story for this replay only; Phase 1 incident fixtures
are not modified.

## Run locally (PowerShell)

From `backend`, run:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From `frontend`, in another terminal:

```powershell
$env:VITE_ADAPTER = 'http'
$env:VITE_API_BASE_URL = 'http://127.0.0.1:8000'
npm run dev -- --port 5173
```

Open `http://127.0.0.1:5173/replay`. Create session, then Step three times,
or Start to let the backend advance automatically. No `.env` edit is needed.
The default simulation adapter continues to show a clearly labeled fixture
preview with disabled replay controls. It never fabricates backend acknowledgments.

## API and state

The checked-in `backend/openapi.json` is generated from FastAPI (`/openapi.json`,
interactive `/docs`). Replay request/response models are in `app/replay.py`;
frontend responses are runtime-validated in `src/api/replay.ts`.

| Operation | Endpoint | Request |
| --- | --- | --- |
| Capabilities | `GET /replay/capabilities` | None |
| Create | `POST /replay/sessions` | `{"seed":42,"profile":"synthetic_history"}` |
| State | `GET /replay/sessions/{session_id}` | None |
| Control | `POST /replay/sessions/{session_id}/control` | `{"command":"step","expected_revision":1}` |

Create returns 201 with an explicit UUID session ID. Other successful operations
return 200 and a complete snapshot, including `acknowledged_command`, revision,
generation, cursor, capabilities and events. Never infer success from button clicks.
Use the actual returned revision for the next command.

| Command | Allowed states | Result |
| --- | --- | --- |
| Start | ready, paused | running; backend asyncio clock emits one event every 1.5 seconds |
| Pause | running | paused; cancels the backend clock |
| Step | ready, paused | exactly one event; paused or completed |
| Reset | any | ready; clears only this session's events/history; increments generation |

Each accepted mutation/tick increments revision. Reset never rewinds revision.
Retrieval is read-only. Unknown sessions return 404. Stale revisions, duplicate
commands with the old revision, and invalid transitions return 409 with no
mutation. Unknown commands, extra fields (including bank IDs), invalid seeds and
cold-learning profiles return 422. Capacity is 256 sessions; further creation
returns 503. There is no arbitrary action/command execution endpoint.

Commands are not automatically retried. After a timeout or conflict, retrieve
the authoritative state before deciding what to do next. A lost create response
may leave an unreferenced bounded session; creation is not idempotent. Browser
session storage preserves a known session ID across reloads. Forgetting a local
reference does not stop or delete a backend session.

The frontend polls snapshots while running; it does not advance incidents locally.
The backend continues without an attached browser. Pause/reset cancel its clock.
Polling failures stop UI progression and disable commands until refresh. Leaving
Replay Lab does not stop a running session. App shutdown cancels its workers.

## Determinism and evidence

Seed (integer 0 through 2147483647) selects stable event IDs and logical timestamps
under fixture version `aftermark-replay-v1`. Identical seeds produce identical
events/history through manual steps, automatic ticks and resets. Session UUID,
generation and transport revision are intentionally distinct from event content.
Wall-clock pacing is not a performance measurement. Seeds do not randomize the
policy, introduce telemetry measurements or change the required narrative.

1. **INC-101:** a historical simulated success fixture for disabling
   `new_checkout` on checkout-api 1.3. Current compatibility still yields
   `needs_review`, never authorization. The synthetic record is appended to
   this session's local history after the event; it is not a provider retain.
2. **INC-102:** intermediate environment change to 2.0.0 with the flag absent.
   Current evidence blocks the historical remediation.
3. **INC-103:** the changed environment persists with a synthetic 98% pool
   observation and unconfirmed cause. The historical remediation stays blocked;
   the recommendation is read-only database/configuration diagnosis.

Memory ON sees only earlier session-local synthetic history, marked unverified
with a source event ID. Memory OFF gets no history. Both use the identical
evidence revision and the unchanged `evaluate_validity` evaluator. Incident IDs,
historical success labels and memory prose are never authorization inputs.
All recommendations/events carry `executed=false`; nothing executes.
No model evaluation, performance improvement or provider trace is invented.

## Isolation and cold-learning blocker

No separately provisioned Hindsight demo bank has been verified. Accordingly,
`cold_learning=false` and `provider_bank_verified=false`, with a visible blocker.
Replay's only memory store is a per-session Python list of synthetic records.
Replay does not import a provider client, accept a bank ID, call the Phase 1
analysis/retain endpoints, or clear/change any Phase 1 state. Its HTTP page also
skips the app-wide Hindsight health probe and incident queue dependency.
The existing provider integration remains available on the other screens.

No provider provisioning, retain, recall, reflect, deletion, bank reset or cold
learning has been verified for Phase 2. Enabling cold learning later requires
independently verified isolated-bank provisioning and scoped provider lifecycle
operations, with actual traces and failure handling. Do not reuse the existing
bank as a fallback.

## Verification and limits

From `backend`: `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
From `frontend`: `npm run typecheck`, `npm run build`, `npm test`,
`npm run test:e2e`, and `npm run test:replay`.

The replay browser suite starts a real local FastAPI server on 8011 and a Vite
test proxy on 5176. It tests actual backend progression plus intercepted failure
responses. It needs the existing Windows backend venv and installed Edge (or
Playwright Chromium when CI is set). The standard browser suite remains separate.
Unit/backend tests use provider doubles and require no cloud access.

Replay is process-local, single-worker and demo-only: restart loses sessions;
multiple Uvicorn workers are unsupported. There is no authentication, durable
session persistence, SSE event stream, provider-backed history or production
execution. Binding to localhost is the documented usage. Resets affect only a
single session, so Phase 1 analysis caches do not need invalidation.

Regenerate the OpenAPI snapshot from `backend` after changing API models:

```powershell
.\.venv\Scripts\python.exe -c "import json,pathlib; from app.main import app; pathlib.Path('openapi.json').write_text(json.dumps(app.openapi(),indent=2)+'\n',encoding='utf-8')"
```

The backend suite compares this snapshot against the live schema and validates
real replay responses with the actual frontend Zod schema.
