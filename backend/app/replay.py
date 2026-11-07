"""Process-local synthetic replay. Deliberately has no provider/client dependency."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .validity_gate import evaluate_validity

router = APIRouter(prefix="/replay", tags=["simulated replay"])
BLOCKER = "No separately provisioned Hindsight demo bank has been verified. Cold learning is disabled; replay never calls Hindsight."


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateReplay(StrictModel):
    seed: int = Field(default=42, strict=True, ge=0, le=2147483647)
    profile: Literal["synthetic_history"] = "synthetic_history"


class ControlReplay(StrictModel):
    command: Literal["start", "pause", "step", "reset"]
    expected_revision: int = Field(strict=True, ge=1)


class Capabilities(BaseModel):
    protocol_version: Literal[1] = 1
    simulated: Literal[True] = True
    replay: bool = True
    commands: list[str] = ["create", "start", "pause", "step", "reset", "retrieve"]
    memory_isolation: Literal["session_local_synthetic"] = "session_local_synthetic"
    provider_bank_verified: Literal[False] = False
    cold_learning: Literal[False] = False
    blocker: str = BLOCKER


class GateCheck(BaseModel):
    code: str
    label: str
    historical: str
    current: str
    status: Literal["pass", "fail", "unknown"]
    explanation: str
    evidence_refs: list[str]


class Gate(BaseModel):
    status: Literal["blocked", "needs_review"]
    policy_version: str
    input_revision: int
    checks: list[GateCheck]


class ReplayEvidence(BaseModel):
    id: str
    label: str
    value: str
    observed_at: str
    source_ref: str
    source_kind: Literal["synthetic_fixture"] = "synthetic_fixture"


class ReplayIncident(BaseModel):
    incident_id: str
    service: str = "checkout-api"
    environment: str = "isolated-replay"
    version: str
    flag: Literal["on", "absent"]
    revision: int = 1
    evidence: list[ReplayEvidence]


class SyntheticMemory(BaseModel):
    source_incident: str
    source_event: str
    candidate_action: Literal["disable-new-checkout"] = "disable-new-checkout"
    outcome: Literal["historical_simulated_success"] = "historical_simulated_success"
    provenance: Literal["synthetic_fixture"] = "synthetic_fixture"
    trust: Literal["unverified"] = "unverified"


class Comparison(BaseModel):
    mode: Literal["memory_on", "memory_off"]
    input_revision: int
    memory_status: Literal["off", "synthetic_history"]
    memory: list[SyntheticMemory]
    gate: Gate
    action_id: Literal["read-only-diagnostic"] = "read-only-diagnostic"
    recommended_next_step: str
    executed: Literal[False] = False


class ReplayEvent(BaseModel):
    event_id: str
    sequence: int
    simulated_at: str
    kind: Literal["historical_simulated_success", "environment_change", "blocked_historical_remediation"]
    incident: ReplayIncident
    description: str
    comparison: list[Comparison]
    simulated: Literal[True] = True
    executed: Literal[False] = False


class ReplayState(BaseModel):
    session_id: str
    seed: int
    profile: Literal["synthetic_history"] = "synthetic_history"
    revision: int = 1
    generation: int = 1
    status: Literal["ready", "running", "paused", "completed"] = "ready"
    cursor: int = 0
    total_events: Literal[3] = 3
    acknowledged_command: Literal["create", "start", "pause", "step", "reset", "retrieve"] = "create"
    capabilities: Capabilities = Field(default_factory=Capabilities)
    events: list[ReplayEvent] = Field(default_factory=list)
    memory: list[SyntheticMemory] = Field(default_factory=list)
    provider_traces: list[dict] = Field(default_factory=list)
    simulated: Literal[True] = True
    executed: Literal[False] = False


sessions: dict[str, ReplayState] = {}
workers: dict[str, asyncio.Task] = {}
TICK_SECONDS = 1.5


def advance(state: ReplayState):
    """One atomic logical tick. Seed controls stable fixture IDs and logical time."""
    index = state.cursor
    version, flag = [("1.3", "on"), ("2.0.0", "absent"), ("2.0.0", "absent")][index]
    incident_id = f"INC-{101 + index}"
    stamp = (datetime(2026, 11, 6, tzinfo=timezone.utc) + timedelta(seconds=state.seed + index * 60)).isoformat()
    event_id = sha256(f"aftermark-replay-v1:{state.seed}:{index}".encode()).hexdigest()[:24]
    evidence = [ReplayEvidence(id=f"{event_id}-config", label="Environment fingerprint",
        value=f"checkout-api v{version} · new_checkout {flag}", observed_at=stamp,
        source_ref=f"synthetic replay v1 / {incident_id}")]
    if index == 2:
        evidence.append(ReplayEvidence(id=f"{event_id}-db", label="DB pool utilization",
            value="98% · cause unconfirmed (synthetic fixture)", observed_at=stamp,
            source_ref="synthetic replay v1 / current observation"))
    incident = ReplayIncident(incident_id=incident_id, version=version, flag=flag, evidence=evidence)
    gate = Gate.model_validate(evaluate_validity(incident.model_dump()))
    recommendation = ("Inspect database pool metrics and recent configuration changes; cause unconfirmed."
        if index == 2 else "Inspect current configuration and request logs.")
    comparison = [Comparison(mode=mode, input_revision=incident.revision,
        memory_status="off" if mode == "memory_off" else "synthetic_history",
        memory=[] if mode == "memory_off" else deepcopy(state.memory), gate=gate,
        recommended_next_step=recommendation) for mode in ("memory_off", "memory_on")]
    kinds = ["historical_simulated_success", "environment_change", "blocked_historical_remediation"]
    descriptions = [
        "SYNTHETIC historical success fixture: disable-new-checkout previously succeeded in simulation. This is not current authorization or a provider result.",
        "SYNTHETIC environment change: checkout-api moved to v2.0.0 and new_checkout is absent. Historical prerequisites no longer match.",
        "SYNTHETIC historical remediation is blocked by current evidence. Recommend read-only diagnosis; database cause remains unconfirmed.",
    ]
    state.events.append(ReplayEvent(event_id=event_id, sequence=index + 1, simulated_at=stamp,
        kind=kinds[index], incident=incident, description=descriptions[index], comparison=comparison))
    if index == 0:
        state.memory.append(SyntheticMemory(source_incident=incident_id, source_event=event_id))
    state.cursor += 1
    state.revision += 1
    if state.cursor == state.total_events:
        state.status = "completed"


async def run(session_id: str):
    try:
        while sessions[session_id].status == "running":
            await asyncio.sleep(TICK_SECONDS)
            state = sessions[session_id]
            if state.status == "running":
                advance(state)
    finally:
        if workers.get(session_id) is asyncio.current_task():
            workers.pop(session_id, None)


def stop(session_id: str):
    task = workers.pop(session_id, None)
    if task is not None:
        task.cancel()


async def shutdown():
    tasks = list(workers.values())
    for session_id in list(workers):
        stop(session_id)
    await asyncio.gather(*tasks, return_exceptions=True)


def find(session_id: str):
    if session_id not in sessions:
        raise HTTPException(404, "Replay session not found (sessions are process-local).")
    return sessions[session_id]


@router.get("/capabilities", response_model=Capabilities)
async def capabilities():
    return Capabilities()


@router.post("/sessions", response_model=ReplayState, status_code=201)
async def create(request: CreateReplay):
    if len(sessions) >= 256:
        raise HTTPException(503, "Demo session limit reached; restart the demo backend.")
    state = ReplayState(session_id=str(uuid4()), seed=request.seed)
    sessions[state.session_id] = state
    return state.model_copy(deep=True)


@router.get("/sessions/{session_id}", response_model=ReplayState)
async def retrieve(session_id: str):
    state = find(session_id).model_copy(deep=True)
    state.acknowledged_command = "retrieve"
    return state


@router.post("/sessions/{session_id}/control", response_model=ReplayState,
    responses={409: {"description": "Stale revision or invalid lifecycle transition"}})
async def control(session_id: str, request: ControlReplay):
    state = find(session_id)
    if request.expected_revision != state.revision:
        raise HTTPException(409, "Replay revision changed; retrieve state before another command.")
    command = request.command
    allowed = {"start": {"ready", "paused"}, "pause": {"running"},
        "step": {"ready", "paused"}, "reset": {"ready", "running", "paused", "completed"}}
    if state.status not in allowed[command]:
        raise HTTPException(409, f"Cannot {command} a {state.status} replay.")
    if command == "step":
        advance(state)
        if state.status != "completed":
            state.status = "paused"
    else:
        state.revision += 1
        if command == "start":
            state.status = "running"
            workers[session_id] = asyncio.create_task(run(session_id))
        elif command == "pause":
            stop(session_id)
            state.status = "paused"
        else:
            stop(session_id)
            state.generation += 1
            state.status = "ready"
            state.cursor = 0
            state.events.clear()
            state.memory.clear()
    state.acknowledged_command = command
    return state.model_copy(deep=True)
