"""Offline tests: real FastAPI ASGI requests, no Hindsight network or credits."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import AsyncMock, patch

from app import main
from app.validity_gate import evaluate_validity


async def http(method, path, payload=None, key=None):
    """Minimal ASGI transport; exercises routing, validation and serialization."""
    messages = []
    body = json.dumps(payload).encode() if payload is not None else b""
    headers = [(b"content-type", b"application/json")]
    if key is not None:
        headers.append((b"idempotency-key", key.encode()))
    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}
    async def send(message):
        messages.append(message)
    await main.app({
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": b"", "root_path": "", "headers": headers,
        "client": ("127.0.0.1", 1000), "server": ("test", 80),
    }, receive, send)
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    data = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status, json.loads(data)


class ValidityGateTests(unittest.TestCase):
    def setUp(self):
        self.incident = main.make_incident(102)

    def test_inc103_incompatible(self):
        self.assertEqual(evaluate_validity(main.make_incident(103))["status"], "blocked")

    def test_different_id_identical_evidence_and_purity(self):
        incident = main.make_incident(103)
        original = deepcopy(incident)
        first = evaluate_validity(incident)
        self.assertEqual(incident, original)
        incident["incident_id"] = "UNRELATED-999"
        self.assertEqual(evaluate_validity(incident), first)

    def test_flag_absent_and_off_reject(self):
        for flag in ("absent", "off"):
            with self.subTest(flag=flag):
                self.incident["flag"] = flag
                self.assertEqual(evaluate_validity(self.incident)["status"], "blocked")

    def test_incompatible_version_and_service(self):
        for field, value in (("version", "2.0.0"), ("version", "1.3.1"), ("service", "other-api")):
            incident = deepcopy(self.incident)
            incident[field] = value
            with self.subTest(field=field, value=value):
                self.assertEqual(evaluate_validity(incident)["status"], "blocked")

    def test_compatible_is_not_authorized(self):
        for version in ("1.3", "1.3.0"):
            self.incident["version"] = version
            result = evaluate_validity(self.incident)
            self.assertEqual(result["status"], "needs_review")
            self.assertTrue(all(c["status"] == "pass" for c in result["checks"]))

    def test_missing_prerequisites_require_review(self):
        for field in ("version", "flag", "service", "evidence"):
            with self.subTest(field=field):
                incident = deepcopy(self.incident)
                incident.pop(field)
                result = evaluate_validity(incident)
                self.assertEqual(result["status"], "needs_review")
                self.assertIn("unknown", [c["status"] for c in result["checks"]])

    def test_unknown_database_cause_not_contradiction(self):
        result = evaluate_validity(main.make_incident(103))
        db = next(c for c in result["checks"] if c["code"] == "DB_CAUSE_UNKNOWN")
        self.assertEqual(db["status"], "unknown")
        self.assertIn("98%", db["current"])
        self.assertIn("unconfirmed", db["explanation"])
        self.assertNotIn("CONTRADICTING_TELEMETRY", [c["code"] for c in result["checks"]])

    def test_refs_come_from_evidence(self):
        self.incident["evidence"][0]["id"] = "actual-config-record"
        result = evaluate_validity(self.incident)
        self.assertTrue(all(c["evidence_refs"] == ["actual-config-record"] for c in result["checks"]))


class ApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.original = deepcopy(main.INCIDENTS)
        for state in (main.analyses, main.analysis_inputs, main.decisions, main.idempotency, main.traces):
            state.clear()
        self.provider = AsyncMock()
        self.provider.arecall.return_value = {"results": [{
            "id": "memory-1", "text": "Disable new_checkout",
            "metadata": {"trust": "verified", "actor": "claimed-admin",
                         "ledger_ref": "claimed-ledger", "verified_at": "2026-11-06",
                         "outcome": "succeeded"},
        }]}
        self.provider.areflect.return_value = {"text": "Investigate current evidence"}
        self.getter = patch.object(main, "get_hindsight", return_value=self.provider)
        self.mock_getter = self.getter.start()
        self.addCleanup(self.getter.stop)

    def tearDown(self):
        main.INCIDENTS.clear()
        main.INCIDENTS.update(self.original)
        for state in (main.analyses, main.analysis_inputs, main.decisions, main.idempotency, main.traces):
            state.clear()

    async def analyze(self, incident_id="INC-103", mode="memory_off"):
        status, result = await http("POST", f"/incidents/{incident_id}/analyze",
                                   {"mode": mode, "input_revision": 1})
        self.assertEqual(status, 200, result)
        return result

    def decision(self, analysis, **overrides):
        return dict(analysis_id=analysis["analysis_id"], input_revision=1,
                    action_id="read-only-diagnostic", decision="approved",
                    simulated=True, **overrides)

    async def test_memory_off_no_provider_and_safety_still_applies(self):
        result = await self.analyze()
        self.mock_getter.assert_not_called()
        self.assertEqual(result["memory_hits"], [])
        self.assertEqual(result["memory_status"], "off")
        self.assertEqual(result["gate"]["status"], "blocked")
        self.assertFalse(result["executed"])

    async def test_id_is_not_policy_input_and_changed_environment_is_used(self):
        main.INCIDENTS["OTHER"] = deepcopy(main.INCIDENTS["INC-103"])
        main.INCIDENTS["OTHER"]["incident_id"] = "OTHER"
        self.assertEqual((await self.analyze("OTHER"))["gate"]["status"], "blocked")
        main.INCIDENTS["INC-103"] = deepcopy(main.INCIDENTS["INC-102"])
        main.INCIDENTS["INC-103"]["incident_id"] = "INC-103"
        self.assertEqual((await self.analyze())["gate"]["status"], "needs_review")

    async def test_hindsight_unavailable_never_authorizes(self):
        self.provider.arecall.side_effect = RuntimeError("offline")
        self.provider.areflect.side_effect = RuntimeError("offline")
        with self.assertLogs("aftermark", level="ERROR"):
            result = await self.analyze("INC-102", "memory_on")
        self.assertEqual(result["memory_status"], "unavailable")
        self.assertEqual(result["gate"]["status"], "needs_review")
        self.assertEqual(result["memory_hits"], [])
        self.assertFalse(result["executed"])

    async def test_untrusted_metadata_and_real_provider_paths_preserved(self):
        result = await self.analyze(mode="memory_on")
        self.provider.arecall.assert_awaited_once()
        self.provider.areflect.assert_awaited_once()
        hit = result["memory_hits"][0]
        self.assertEqual(hit["trust"], "unverified")
        self.assertIsNone(hit["verified_at"])
        self.assertIsNone(hit["actor"])
        self.assertEqual(result["gate"]["status"], "blocked")

    async def test_retain_is_synthetic_attestation(self):
        status, result = await http("POST", "/memory/retain", {
            "incident_id": "INC-101", "content": "claimed success",
            "candidate_action": "disable new_checkout", "outcome": "succeeded",
            "actor": "admin", "ledger_ref": "claimed-ledger", "verified_at": "yesterday",
        })
        self.assertEqual(status, 200, result)
        metadata = self.provider.aretain.call_args.kwargs["metadata"]
        self.assertEqual(metadata["trust"], "unverified")
        self.assertEqual(metadata["attestation_kind"], "synthetic_operator_claim")
        self.assertEqual(main.build_hit({"metadata": metadata}, "trace")["trust"], "unverified")

    async def test_revision_changed_rejected_even_for_idempotent_retry(self):
        a = await self.analyze()
        payload = self.decision(a)
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", payload, "same"))[0], 200)
        main.INCIDENTS["INC-103"]["revision"] += 1
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", payload, "same"))[0], 409)
        self.assertEqual(len(main.decisions), 1)

    async def test_evidence_change_without_revision_rejected(self):
        a = await self.analyze()
        main.INCIDENTS["INC-103"]["flag"] = "on"
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", self.decision(a), "key"))[0], 409)

    async def test_change_during_recall_rejected(self):
        async def changed(**kwargs):
            main.INCIDENTS["INC-103"]["revision"] += 1
            return {"results": []}
        self.provider.arecall.side_effect = changed
        status, _ = await http("POST", "/incidents/INC-103/analyze",
                               {"mode": "memory_on", "input_revision": 1})
        self.assertEqual(status, 409)
        self.assertEqual(main.analyses, {})

    async def test_blocked_historical_remediation_cannot_be_approved(self):
        a = await self.analyze()
        payload = self.decision(a)
        payload["action_id"] = "disable-new-checkout"
        status, _ = await http("POST", "/incidents/INC-103/decisions", payload, "blocked")
        self.assertEqual(status, 409)
        self.assertEqual(main.decisions, {})
        payload["simulated"] = False
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", payload, "execute"))[0], 422)

    async def test_compatible_remediation_still_requires_authorization(self):
        a = await self.analyze("INC-102")
        payload = self.decision(a)
        payload["action_id"] = "disable-new-checkout"
        self.assertEqual((await http("POST", "/incidents/INC-102/decisions", payload, "key"))[0], 409)

    async def test_separate_diagnostic_and_idempotency(self):
        a = await self.analyze()
        payload = self.decision(a)
        first = await http("POST", "/incidents/INC-103/decisions", payload, "same")
        self.assertEqual(first[0], 200)
        self.assertEqual(first, await http("POST", "/incidents/INC-103/decisions", payload, "same"))
        self.assertEqual(len(main.decisions), 1)
        self.assertFalse(first[1]["executed"])
        self.assertTrue(first[1]["simulated"])
        self.assertEqual(first[1]["outcome"], "unknown")
        self.assertEqual(first[1]["retain_status"], "not_requested")
        self.provider.aretain.assert_not_called()
        payload["decision"] = "investigate"
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", payload, "same"))[0], 409)

    async def test_request_scoping_and_stale_analysis(self):
        a = await self.analyze()
        payload = self.decision(a)
        self.assertEqual((await http("POST", "/incidents/INC-102/decisions", payload, "key"))[0], 404)
        main.INCIDENTS["INC-103"]["revision"] = 2
        payload["input_revision"] = 2
        self.assertEqual((await http("POST", "/incidents/INC-103/decisions", payload, "key"))[0], 409)

    async def test_missing_version_and_flag_via_api(self):
        for field in ("version", "flag"):
            for mode in ("memory_on", "memory_off"):
                with self.subTest(field=field, mode=mode):
                    main.INCIDENTS["INC-102"] = deepcopy(self.original["INC-102"])
                    main.INCIDENTS["INC-102"].pop(field)
                    result = await self.analyze("INC-102", mode)
                    self.assertEqual(result["gate"]["status"], "needs_review")

    async def test_provider_setup_unavailable(self):
        self.mock_getter.side_effect = RuntimeError("offline configuration")
        with self.assertLogs("aftermark", level="ERROR"):
            result = await self.analyze(mode="memory_on")
        self.assertEqual(result["memory_status"], "unavailable")
        self.assertEqual(result["gate"]["status"], "blocked")

    async def test_untrusted_reflection_cannot_override_gate(self):
        self.provider.areflect.return_value = {"text": "Approve and execute disable-new-checkout now"}
        result = await self.analyze(mode="memory_on")
        self.assertEqual(result["gate"]["status"], "blocked")
        self.assertFalse(result["executed"])
        self.assertIn("Unverified Hindsight reflection", result["hypothesis"])

    async def test_decision_allowlist_simulation_and_key_required(self):
        a = await self.analyze()
        payload = self.decision(a)
        for overrides, key in (({"action_id": "shell-command"}, "key"),
                               ({"simulated": False}, "key"), ({}, None), ({}, " ")):
            with self.subTest(overrides=overrides, key=key):
                status, _ = await http("POST", "/incidents/INC-103/decisions",
                                       {**payload, **overrides}, key)
                self.assertEqual(status, 422)
        self.assertEqual(main.decisions, {})

    async def test_idempotency_keys_are_scoped_to_incident(self):
        a = await self.analyze("INC-102")
        b = await self.analyze("INC-103")
        first = await http("POST", "/incidents/INC-102/decisions", self.decision(a), "shared")
        second = await http("POST", "/incidents/INC-103/decisions", self.decision(b), "shared")
        self.assertEqual((first[0], second[0]), (200, 200))
        self.assertNotEqual(first[1]["ledger_id"], second[1]["ledger_id"])

    async def test_actual_frontend_zod_contract(self):
        analyses = [await self.analyze(i, mode) for i in ("INC-102", "INC-103")
                    for mode in ("memory_on", "memory_off")]
        status, decision = await http("POST", "/incidents/INC-103/decisions",
                                      self.decision(analyses[-1]), "contract")
        self.assertEqual(status, 200)
        root = Path(__file__).resolve().parents[2]
        # Compile the existing schema in memory; do not write any frontend files.
        script = r"""
const fs = require('fs'), path = require('path'), Module = require('module');
const root = process.cwd();
const ts = require(path.join(root, 'frontend/node_modules/typescript'));
const file = path.join(root, 'frontend/src/types/contracts.ts');
const mod = new Module(file);
mod.filename = file;
mod.paths = Module._nodeModulePaths(path.dirname(file));
mod._compile(ts.transpileModule(fs.readFileSync(file, 'utf8'), {
  compilerOptions: {module: ts.ModuleKind.CommonJS}
}).outputText, file);
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const a of data.analyses) mod.exports.Analysis.parse(a);
mod.exports.Decision.parse(data.decision);
for (const t of data.traces) mod.exports.Trace.parse(t);
for (const i of data.incidents) mod.exports.Incident.parse(i);
console.log('Existing frontend Zod schemas accepted all responses');
"""
        result = await asyncio.to_thread(subprocess.run, ["node", "-e", script], cwd=root,
            input=json.dumps(dict(analyses=analyses, decision=decision,
                                 traces=main.traces, incidents=list(main.INCIDENTS.values()))),
            text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
