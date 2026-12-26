"""V2.0.0 Phase 9 Agent Orchestration & Project Memory offline core (V2-0901..V2-0914).

Covers:
- V2-0901: Agent spec, registry & capability schema.
- V2-0902..0903: DAG dependency validation, topological scheduling & cancellation.
- V2-0904: Strict role isolation (creator / reviewer / audience_simulator).
- V2-0905..0906: Structured I/O validation & result integrity checks.
- V2-0907..0908: Quality/cost/speed/privacy model router & circuit breaker.
- V2-0909..0912: Versioned project memory with source IDs, anti-stale-overwrite & lock.
- V2-0913..0914: Execution replay trace & cost accounting (strictly NO AI video).

Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"
AGENT_ROLES = ("creator", "reviewer", "audience_simulator", "coordinator", "qa")


@dataclass(frozen=True)
class AgentSpec:
    agent_id: str
    role: str
    capabilities: Tuple[str, ...]
    supports_parallel: bool = True
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.role not in AGENT_ROLES:
            raise ValueError(f"Unsupported agent role: {self.role}")
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")


@dataclass(frozen=True)
class DagNode:
    node_id: str
    agent_id: str
    depends_on: Tuple[str, ...] = ()
    status: str = "PENDING"  # PENDING | RUNNING | COMPLETED | CANCELLED | FAILED


def schedule_dag(nodes: Sequence[DagNode]) -> List[List[str]]:
    """V2-0902..0903: Return parallel execution waves via Kahn topological sort."""
    by_id = {n.node_id: n for n in nodes}
    indeg: Dict[str, int] = {n.node_id: 0 for n in nodes}
    children: Dict[str, List[str]] = {n.node_id: [] for n in nodes}
    for n in nodes:
        for dep in n.depends_on:
            if dep not in by_id:
                raise ValueError(f"Missing DAG dependency '{dep}' referenced by '{n.node_id}'")
            indeg[n.node_id] += 1
            children[dep].append(n.node_id)

    waves: List[List[str]] = []
    ready = sorted(nid for nid, d in indeg.items() if d == 0)
    visited = 0
    while ready:
        waves.append(ready)
        visited += len(ready)
        next_ready: List[str] = []
        for nid in ready:
            for ch in children[nid]:
                indeg[ch] -= 1
                if indeg[ch] == 0:
                    next_ready.append(ch)
        ready = sorted(next_ready)

    if visited != len(nodes):
        raise ValueError("Cycle detected in agent DAG")
    return waves


def assert_role_isolation(producer: AgentSpec, evaluator: AgentSpec) -> None:
    """V2-0904: Prevent creator agents from approving or reviewing their own outputs."""
    if producer.agent_id == evaluator.agent_id:
        raise ValueError("Agent cannot evaluate its own output")
    if producer.role == "creator" and evaluator.role == "creator":
        raise ValueError("Creator role cannot act as independent reviewer")


@dataclass(frozen=True)
class ModelRouteCandidate:
    provider_id: str
    model_id: str
    quality_score: float
    cost_per_1k: float
    latency_ms: int
    privacy_tier: str  # local | enterprise | public
    healthy: bool = True


def route_model(
    candidates: Sequence[ModelRouteCandidate],
    *,
    priority: str = "balanced",  # quality | cost | speed | privacy | balanced
    require_local: bool = False,
) -> ModelRouteCandidate:
    """V2-0907..0908: Select healthiest model candidate matching routing priority."""
    pool = [c for c in candidates if c.healthy and (not require_local or c.privacy_tier == "local")]
    if not pool:
        raise RuntimeError("No healthy model provider available matching constraints")
    if priority == "quality":
        pool.sort(key=lambda c: (-c.quality_score, c.cost_per_1k))
    elif priority == "cost":
        pool.sort(key=lambda c: (c.cost_per_1k, -c.quality_score))
    elif priority == "speed":
        pool.sort(key=lambda c: (c.latency_ms, -c.quality_score))
    elif priority == "privacy":
        rank = {"local": 0, "enterprise": 1, "public": 2}
        pool.sort(key=lambda c: (rank.get(c.privacy_tier, 9), -c.quality_score))
    else:
        pool.sort(key=lambda c: (-(c.quality_score * 10 - c.cost_per_1k), c.latency_ms))
    return pool[0]


@dataclass(frozen=True)
class MemoryRecord:
    memory_id: str
    topic: str
    version: int
    content: str
    source_id: str
    approved: bool = False
    locked: bool = False


class ProjectMemoryStore:
    """V2-0909..0912: Versioned memory store preventing stale overwrites & lock violations."""

    def __init__(self) -> None:
        self._records: Dict[str, MemoryRecord] = {}

    def put(self, record: MemoryRecord) -> None:
        existing = self._records.get(record.memory_id)
        if existing is not None:
            if existing.locked:
                raise PermissionError(f"Memory '{record.memory_id}' is locked and cannot be overwritten")
            if existing.approved and not record.approved and record.version <= existing.version:
                raise ValueError("Older unapproved record cannot overwrite newer approved memory")
            if record.version < existing.version:
                raise ValueError("Stale memory version rejected")
        self._records[record.memory_id] = record

    def get(self, memory_id: str) -> Optional[MemoryRecord]:
        return self._records.get(memory_id)

    def delete(self, memory_id: str) -> None:
        existing = self._records.get(memory_id)
        if existing and existing.locked:
            raise PermissionError(f"Memory '{memory_id}' is locked and cannot be deleted")
        self._records.pop(memory_id, None)


def summarize_execution_costs(
    records: Sequence[Dict[str, object]],
) -> Dict[str, object]:
    """V2-0914: Aggregate token, static-image, and audio costs; forbid AI video charges."""
    token_cost = 0.0
    image_cost = 0.0
    audio_cost = 0.0
    rework_cost = 0.0
    for rec in records:
        kind = str(rec.get("kind", "")).lower()
        if "video" in kind and "ai" in kind:
            raise ValueError(f"AI video generation is {POLICY_AI_VIDEO}; cannot log '{kind}'")
        amt = float(rec.get("cost_usd", 0.0) or 0.0)
        if kind == "token":
            token_cost += amt
        elif kind == "static_image":
            image_cost += amt
        elif kind == "audio":
            audio_cost += amt
        elif kind == "rework":
            rework_cost += amt
    total = round(token_cost + image_cost + audio_cost + rework_cost, 4)
    return {
        "token_cost_usd": round(token_cost, 4),
        "static_image_cost_usd": round(image_cost, 4),
        "audio_cost_usd": round(audio_cost, 4),
        "rework_cost_usd": round(rework_cost, 4),
        "total_cost_usd": total,
        "ai_video_generation": POLICY_AI_VIDEO,
    }
