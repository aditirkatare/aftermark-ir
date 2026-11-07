# Dynamic validity gate

The pure evaluator in app/validity_gate.py uses normalized current service,
version and flag fields, with references to actual environment fingerprint
evidence. It does not use incident identifiers or recalled prose as policy.
The existing single flag field means new_checkout.

The explicit synthetic historical policy allows applicability only for
checkout-api 1.3 (1.3.0 is an explicit equivalent), with new_checkout on.
Absent or off flags, other known services, and incompatible versions block.
Missing/unknown prerequisites or missing supporting evidence require review.
Even all matching prerequisites yield needs_review, never authorization.
Free-text evidence is displayed/cited, not interpreted as executable policy.
An ingestion boundary must normalize and reconcile configuration evidence
before this demo can accept external telemetry.

Database utilization is only a current observation. No historical database
baseline is asserted and the evaluator never infers its cause or contradiction.

Memory OFF performs no provider calls but enforces the same local policy.
Memory ON retains the existing real recall/reflect integration; provider output
is advisory. Hindsight outages cannot grant authorization. All actions remain
simulated and executed=false. The historical disable-new-checkout action cannot
be authorized by this API, even when compatible. A separate allowlisted
read-only-diagnostic intent may be recorded despite a blocked historical gate.

Analysis snapshots are copied before provider awaits and checked afterwards.
Decisions check current evidence, revision, analysis ownership, action scope,
and idempotency payload before recording. Exact retries return the same ledger
entry only while evidence remains current; changed payloads or stale retries
return 409. Keys are scoped to incident. No diagnostic is actually executed.

## Verification boundary and remaining risks

Client actor, verified_at and ledger_ref are claims, not authentication.
Retention explicitly labels them synthetic unverified attestations. Recall
never upgrades metadata to verified, including legacy trust=verified records.
The existing JSON trust enum is preserved; verified_at and actor are null for
unverified recalled hits. The optional verification_basis describes the boundary.

To enable independent verification, add authenticated server-derived actors,
authorization to attest outcomes, a durable trusted ledger with incident/action/
outcome binding, server timestamps and provenance validation against that ledger
(or authenticated signatures with managed trust roots). Keep synthetic records
isolated from verified sources; migrate/quarantine legacy claimed-verification
records. A nonempty ledger reference is insufficient.

The demo stores decisions, snapshots and idempotency in process memory. Production
needs durable transactional storage, cross-worker uniqueness, authenticated
request scopes, access control for retention, and evidence freshness/provenance
checks. Reflection text remains untrusted advisory prose. Real Hindsight
persistence is preserved but not exercised by this offline suite.

## Tests

From backend:
    .venv/Scripts/python.exe -m unittest discover -s tests -v

Tests use stdlib unittest, actual FastAPI ASGI routing and provider doubles.
The contract test validates serialized responses against the existing frontend
Zod schemas using installed Node/TypeScript dependencies without editing them.
No cloud calls are made.

## Phase 2 replay caller

The replay router calls this same evaluator on session-local synthetic evidence.
Historical success is a fixture label, never authorization. Memory ON/OFF use the
same policy and evidence. INC-102 changes the replay environment; Phase 1 fixtures
remain unchanged. See ../docs/PHASE2_REPLAY.md for isolation and lifecycle details.
