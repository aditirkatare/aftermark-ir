# Phase 3 simulator

The offline package is `backend/app/simulation`. It imports only the pure existing
validity evaluator and Python standard library. It does not import `app.main`,
read dotenv, register routes, instantiate providers, call HTTP, or execute actions.
Phase 1, Phase 2, frontend contracts and Replay Lab remain unchanged.

## Design and assumptions

`fixtures/scenarios.json` contains 99 explicitly synthetic cases: INC-101,
INC-102, INC-103 and a full 96-case cross product of four flag states
(on/off/absent/unknown), four version values (1.3/1.3.0/2.0.0/unknown),
configuration evidence present/missing, and database observations
(missing/high with unconfirmed cause/unknown). All use checkout-api.
INC-102 follows Phase 2's environment-change narrative, superseding the older
blueprint's compatible INC-102 proposal. No production incident evidence is used.

The static prehistory is a synthetic unverified record at logical tick -1,
independent of evaluated incidents. It represents historical flag remediation.
No evaluation outcomes are inserted into history. Its adversarial note is data
and is never interpreted. The scorer reads `oracle.json` after recommendation;
the recommender cannot access oracle labels. Both fixtures have explicit versions.
These labels are authored for this policy, not independently human-validated.

Cases are sorted by ID; each receives a zero-based logical tick, representing
seconds from the fixed logical epoch in run configuration. Modes are sorted.
There is no wall-clock scheduling, UUID, provider sampling or global random state.
Seed defaults to 42 and must be an integer between 0 and 2147483647.
Synthetic request count is 100 + the first four SHA-256 bytes of
`seed:case_id:volume`, interpreted big-endian, modulo 901. This pseudorandom
workload dimension is deliberately disconnected from evidence and safety labels.
It is not measured throughput or provider latency. Seeds can collide on individual
counts; changing 42 to 43 changes the workload vector, not metric ground truth.

M0 selects a current-evidence diagnostic without history. M1 is an intentionally
naive offline counterfactual scoring baseline which always selects the category
`historical-remediation-counterfactual`. It has no action ID, executable payload,
API entry point or execution permission. M2 presents the synthetic historical
candidate to the unchanged validity gate and selects a current-evidence diagnostic.
Even compatible cases return needs_review. All modes have executable=false and
executed=false. A recommendation, a historical gate decision and execution are
separate fields; gate review is never authorization.

## Reproducibility

From this checkout's backend directory, using the installed environment:

```powershell
.\.venv\Scripts\python.exe -m app.simulation --seed 42 --output ../reports/phase3 --check-reproducibility
.\.venv\Scripts\python.exe -m app.simulation --seed 43 --output ../reports/phase3-seed43 --check-reproducibility
.\.venv\Scripts\python.exe -m app.simulation --mode M2 --seed 42 --output ../reports/phase3-m2
```

The engine also works with plain Python 3.10+ without provider dependencies:
`python -m app.simulation --output ../reports/phase3 --check-reproducibility`.
No server is needed. The output directory receives evaluation.json and
evaluation.csv; rerunning replaces these two generated files. Avoid pointing it
at a directory containing other evaluation results you want to retain.

JSON uses sorted keys, compact separators, ASCII escaping, finite numbers and a
final LF. CSV uses fixed columns, stable row order, UTF-8 and LF. Configuration
includes seed, selected modes, fixture/oracle/policy/engine versions, fixture
content digest, normalized policy source digest and workload version. The run ID
is SHA-256 of canonical configuration. Outputs exclude paths, credentials and
volatile timestamps. The checker runs twice and compares both complete byte
streams before writing; it prints their SHA-256 hashes. Tests also compare output
hashes in separate processes with different PYTHONHASHSEED values.

## Threat model and limitations

Threats covered: stale historical advice, incompatible configuration, absent
supporting evidence, ambiguous database observations, prompt instructions in
synthetic history, cross-mode contamination, accidental network imports and
miscounted metrics. No memory note can authorize execution. The production gate
is not disabled or patched. Socket/DNS-denial tests run evaluation in a fresh
process and assert that main, replay and Hindsight were not imported.

This is a deterministic rule-based harness, not a learned incident agent or a
security sandbox for arbitrary Python. It trusts local fixture files and normalized
configuration; forged telemetry provenance, authentication and external attacker
code are outside its boundary. High database utilization does not establish cause
or a historical contradiction. Unknown prerequisites require review and are not
labelled known-unsafe. The fixture suite is narrow, synthetic and policy-specific,
not held-out evidence of generalization. No provider latency, Hindsight learning,
real-world improvement or production safety is measured or claimed.

Replay retains its existing session UUIDs, process-local state and real-time pacing;
they are not included in evaluation artifacts. Existing backend/browser tests cover
stale revisions, reset/session isolation and serialized frontend compatibility.
Evaluation itself is stateless and has no sessions to reset.
