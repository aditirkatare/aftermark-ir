# aftermark-ir
Description A memory-aware incident-response copilot that detects stale remediations using Hindsight and infrastructure evidence.

## Phase 2 replay

See [deterministic replay setup, API, safety boundaries and limitations](docs/PHASE2_REPLAY.md).
The backend provides isolated synthetic replay sessions and a generated OpenAPI contract
at `backend/openapi.json`. Cold learning is disabled until a separate provider bank
is verified. All operational actions remain SIMULATED and non-executing.
