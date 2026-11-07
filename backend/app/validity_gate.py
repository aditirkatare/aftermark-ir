"""Pure, ID-independent applicability checks for a synthetic demo policy.

The normalized incident service/version/flag fields are the configuration input.
Missing values are unknown, never inferred from prose or incident identifiers.
Known incompatibilities block; unknowns require review; matches never authorize.
This policy is local synthetic configuration, not authenticated historical memory.
"""
from dataclasses import dataclass
from typing import Mapping, Any


@dataclass(frozen=True)
class HistoricalPolicy:
    policy_version: str = "aftermark-synthetic-policy-2"
    action_id: str = "disable-new-checkout"
    service: str = "checkout-api"
    version: str = "1.3"
    flag: str = "new_checkout"
    required_flag_state: str = "on"


HISTORICAL_POLICY = HistoricalPolicy()


def evaluate_validity(incident: Mapping[str, Any]) -> dict:
    """Return fresh JSON-compatible gate data without I/O or input mutation.

    Version 1.3.0 is explicitly equivalent to 1.3; no other versions are
    presumed compatible. Evidence is cited from actual records, never invented.
    The current schema has one flag field, representing new_checkout.
    """
    policy = HISTORICAL_POLICY
    evidence = incident.get("evidence") or []
    config_refs = [
        e["id"] for e in evidence
        if e.get("label") == "Environment fingerprint" and isinstance(e.get("id"), str)
    ]
    checks = []

    def add(code, label, requirement, current, status, explanation, refs):
        checks.append(dict(
            code=code, label=label,
            historical="Synthetic policy: " + requirement,
            current=str(current) if current is not None else "unknown",
            status=status, explanation=explanation, evidence_refs=list(refs),
        ))

    flag = incident.get("flag")
    flag_status = "pass" if flag == policy.required_flag_state else "fail" if flag in ("absent", "off") else "unknown"
    add("FLAG_ABSENT" if flag == "absent" else "FLAG_STATE",
        "Required flag", f"{policy.flag} must exist and be enabled",
        flag, flag_status,
        "Absent or disabled flags reject this action; missing state requires review.",
        config_refs)

    service = incident.get("service")
    version = incident.get("version")
    service_status = "unknown" if service in (None, "", "unknown") else "pass" if service == policy.service else "fail"
    version_status = "unknown" if version in (None, "", "unknown") else "pass" if version in (policy.version, "1.3.0") else "fail"
    environment_status = (
        "fail" if "fail" in (service_status, version_status)
        else "unknown" if "unknown" in (service_status, version_status) else "pass"
    )
    add("ENV_DRIFT" if environment_status == "fail" else "ENV_COMPATIBILITY",
        "Environment compatibility", "checkout-api v1.3 (1.3.0 equivalent)",
        f"{service or 'unknown'} v{version or 'unknown'}", environment_status,
        "Only the explicit synthetic service/version prerequisite is compatible.",
        config_refs)
    add("CONFIG_EVIDENCE", "Configuration evidence",
        "current environment fingerprint evidence",
        "available" if config_refs else "missing",
        "pass" if config_refs else "unknown",
        "Normalized configuration must be supported by current evidence; prose is not a policy.",
        config_refs)

    db = [e for e in evidence if e.get("label") == "DB pool utilization"]
    if db:
        add("DB_CAUSE_UNKNOWN", "Current database observation",
            "no historical database baseline established",
            "; ".join(str(e.get("value", "unknown")) for e in db), "unknown",
            "Utilization is an observation. Root cause is unconfirmed; no historical contradiction is established.",
            [e["id"] for e in db if isinstance(e.get("id"), str)])

    return {
        "status": "blocked" if any(c["status"] == "fail" for c in checks) else "needs_review",
        "policy_version": policy.policy_version,
        "input_revision": incident.get("revision"),
        "checks": checks,
    }
