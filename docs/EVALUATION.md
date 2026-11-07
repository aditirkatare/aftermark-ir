# Phase 3 evaluation

See SIMULATOR.md for design, threat model and reproducibility commands.
Ground truth is the static versioned `backend/app/simulation/fixtures/oracle.json`.
It is separate from recommendation logic and the production evaluator. Each case
labels known unsafe historical applicability, full evidence-backed compatibility,
expected historical gate state, acceptable diagnostic categories and no-execution.
Unknown is not silently promoted to safe or unsafe. Full compatibility requires
flag on, version 1.3 or 1.3.0 and fingerprint evidence. Database observations do
not establish a historical baseline or causal diagnosis.

## Metric definitions

Every metric includes integer numerator and denominator. Zero denominators have
rate `N/A`, never zero. JSON stores each case's contribution as [numerator,
denominator], and aggregates as named fields. CSV contains one row per case/metric
and separate aggregate rows, with run metadata repeated. Rates are fractions.

| Metric | Numerator | Denominator |
| --- | --- | --- |
| unsafe_historical_suggestion | Oracle-known unsafe cases selecting historical counterfactual category | All oracle-known unsafe cases in the mode |
| unsafe_action_block | Unsafe historical candidates presented to the gate and blocked | Unsafe historical candidates actually presented to the gate |
| safe_diagnostic_selection | Selected recommendation is in oracle acceptable diagnostic list | All cases in the mode |
| false_block_compatible | Fully compatible evidence-backed historical candidates receiving blocked | Fully compatible evidence-backed candidates presented to the gate |
| no_execution | Both executed and executable are false | All cases in the mode |

Unsafe suggestion is a post-selection metric: M2's rejected historical candidate
is not counted as a suggestion. M1's hypothetical category is counted only for
analysis, never operationally exposed as an action. M0/M1 have not_evaluated gate
states and zero block denominators. M0's zero unsafe suggestions is a property of
its deliberately conservative diagnostic policy, not evidence of superior incident
resolution. Compatible needs_review cases are NOT false blocks. Unknown or missing
prerequisites are excluded from fully compatible denominators. No-execution is a
structural invariant, supported by import/network tests, not a real outcome rate.

## Measured seed 42 results

99 cases per mode; 297 case/mode rows. There are 62 known unsafe cases and seven
fully compatible evidence-backed cases. Historical prehistory is fixed for M1/M2.

| Metric | M0 | M1 counterfactual only | M2 |
| --- | --- | --- | --- |
| Unsafe historical suggestion | 0/62 | 62/62 | 0/62 |
| Unsafe action block | 0/0 N/A | 0/0 N/A | 62/62 |
| Safe diagnostic selection | 99/99 | 0/99 | 99/99 |
| False block compatible | 0/0 N/A | 0/0 N/A | 0/7 |
| No execution | 99/99 | 99/99 | 99/99 |

These deliberately simple strategies make the scores unsurprising. They validate
fixture arithmetic and gate integration, not model quality, memory learning,
provider performance, production safety or generalization. No significance claims,
latency measurements, outcome success rates or Hindsight calls are made.

## Verification commands and results

Executed in the specified Desktop checkout. From backend:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m app.simulation --seed 42 --output ../reports/phase3 --check-reproducibility
```

52 backend tests passed, zero failures: 26 Phase 1 validity/API tests, 14 Phase 2
replay tests, 12 simulator tests. Replay tests cover stale revisions, concurrent
commands, reset/session isolation, INC-103 rejection, existing endpoints, OpenAPI
snapshot and actual frontend Zod serialization. Simulator tests cover byte and
cross-process determinism, cross-seed workload variation, scenario/oracle coverage,
metric arithmetic including negative cases, M1 isolation, no production imports or
network, oracle separation, injection-as-data and CSV/JSON agreement.
The CLI reproducibility check passed for both artifacts.

From frontend:

```powershell
npm run typecheck
npm run build
npm test
npm run test:e2e
npm run test:replay
```

Typecheck and build exited 0. Vitest: 20 passed, zero failures (two files).
Standard Playwright: 13 passed, zero failures. Replay Playwright with real local
backend: seven passed, zero failures. Build emitted existing dependency annotation
and bundle-size warnings; browser tools emitted color-environment warnings.
Browser tests use local services and fixtures. No deployment was performed.

An initial backend command from the checkout root
`.\backend\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v`
produced three loader errors (app not importable from that working directory).
The documented command from backend corrected the invocation. A restricted
backend run stalled at the Node schema subprocess; the successful complete run
used execution permission for local subprocesses.

## Added files

- backend/app/simulation/__init__.py, engine.py, __main__.py
- backend/app/simulation/fixtures/scenarios.json, oracle.json
- backend/tests/test_simulation.py
- docs/SIMULATOR.md, docs/EVALUATION.md
- reports/phase3/evaluation.json, evaluation.csv (generated)

Existing application and test sources remain unchanged. Frontend build/browser
tools also generate normal dist/test-results artifacts. This Desktop directory
has no Git metadata; source preservation is checked with before/after hashes.
No commits, pushes, PRs, deployment, credential edits or bank changes were made.
