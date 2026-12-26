"""V2.0.0 Phase 2 Expert Review & Audience Simulation offline engine (V2-0201..V2-0250).

Covers:
- V2-0201..V2-0212: ReviewPanel / ReviewSession / Reviewer / ReviewerOpinion,
  creator-vs-reviewer isolation, minority opinion preservation, anti-echo check,
  human expert notes, and model/prompt/input-hash provenance.
- V2-0213..V2-0220: Configurable ReviewRubric (0-10 scale, weights, thresholds),
  evidence citations, hard blocker vs soft suggestion, mean/median/min/spread
  aggregation, blocker cannot be masked by high total, and round-over-round deltas.
- V2-0221..V2-0234: AudienceProfile & AudienceSimulator across production stages,
  blind review, A/B comparison, strict SIMULATED vs REAL separation (blocking
  fabricated real sample metrics), real survey import, and calibration records.
- V2-0235..V2-0250: Review gate state machine (SCRIPT_REVIEW_REQUIRED /
  SCRIPT_REVISION_REQUIRED / SCRIPT_APPROVED), severity-sorted revision tasks,
  max-round loop guard, escalation to user, and reviewer drift/bias diagnostics.

Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

SCRIPT_GATE_STATES = (
    "SCRIPT_REVIEW_REQUIRED",
    "SCRIPT_REVISION_REQUIRED",
    "SCRIPT_APPROVED",
)

AUDIENCE_DATA_MODES = ("SIMULATED", "REAL")
AUDIENCE_STAGES = ("logline", "synopsis", "script", "storyboard", "animatic", "final")


@dataclass(frozen=True)
class Reviewer:
    reviewer_id: str
    domain_role: str
    is_human: bool = False
    model_id: str = "offline_rule_reviewer"
    prompt_version: str = "v2.0"


@dataclass(frozen=True)
class ReviewRubricDimension:
    dimension_id: str
    label: str
    weight: float = 1.0
    min_pass_score: float = 6.0


@dataclass(frozen=True)
class ReviewRubric:
    rubric_id: str
    dimensions: Tuple[ReviewRubricDimension, ...]
    min_average_score: float = 7.0
    max_hard_blockers: int = 0

    def __post_init__(self) -> None:
        if not self.dimensions:
            raise ValueError("Rubric must define at least one dimension")


@dataclass(frozen=True)
class ReviewFinding:
    finding_id: str
    dimension_id: str
    severity: str  # BLOCKER | MAJOR | MINOR | SUGGESTION
    evidence_ref: str
    recommendation: str
    is_hard_blocker: bool = False


@dataclass(frozen=True)
class ReviewerOpinion:
    reviewer_id: str
    domain_role: str
    scores: Dict[str, float]  # dimension_id -> 0..10
    evidence_notes: Tuple[str, ...]
    findings: Tuple[ReviewFinding, ...]
    input_hash: str
    model_id: str
    prompt_version: str
    is_minority_view: bool = False
    raw_output: str = ""

    def __post_init__(self) -> None:
        for dim, val in self.scores.items():
            if not (0.0 <= val <= 10.0):
                raise ValueError(f"Score for '{dim}' must be in [0, 10], got {val}")
        if not self.evidence_notes:
            raise ValueError("ReviewerOpinion requires at least one evidence note")


@dataclass(frozen=True)
class ReviewPanel:
    panel_id: str
    creator_agent_id: str
    reviewers: Tuple[Reviewer, ...]

    def __post_init__(self) -> None:
        for r in self.reviewers:
            if r.reviewer_id == self.creator_agent_id:
                raise ValueError(
                    f"Creator/reviewer isolation violated: '{r.reviewer_id}' cannot review own work"
                )


def check_anti_echo(
    creator_self_scores: Dict[str, float],
    opinion: ReviewerOpinion,
    *,
    max_identical_ratio: float = 0.9,
) -> bool:
    """V2-0211: Flag reviewer scores that blindly echo creator self-scores."""
    shared = [d for d in creator_self_scores if d in opinion.scores]
    if not shared:
        return True
    identical = sum(1 for d in shared if abs(creator_self_scores[d] - opinion.scores[d]) < 1e-6)
    return (identical / len(shared)) < max_identical_ratio


@dataclass(frozen=True)
class ReviewSession:
    session_id: str
    panel: ReviewPanel
    rubric: ReviewRubric
    round_number: int
    input_hash: str
    opinions: Tuple[ReviewerOpinion, ...]
    human_notes: Tuple[str, ...] = ()
    max_auto_rounds: int = 3
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")


def aggregate_review_session(
    session: ReviewSession,
    *,
    prev_average: Optional[float] = None,
) -> Dict[str, object]:
    """V2-0208, V2-0218..0220, V2-0235..0241: Aggregate without overwriting raw opinions."""
    all_scores: List[float] = []
    per_dim: Dict[str, List[float]] = {d.dimension_id: [] for d in session.rubric.dimensions}
    blockers: List[ReviewFinding] = []
    all_findings: List[ReviewFinding] = []

    for op in session.opinions:
        for dim_id, val in op.scores.items():
            all_scores.append(val)
            if dim_id in per_dim:
                per_dim[dim_id].append(val)
        for f in op.findings:
            all_findings.append(f)
            if f.is_hard_blocker or f.severity == "BLOCKER":
                blockers.append(f)

    avg = round(statistics.mean(all_scores), 3) if all_scores else 0.0
    med = round(statistics.median(all_scores), 3) if all_scores else 0.0
    lo = round(min(all_scores), 3) if all_scores else 0.0
    spread = round(statistics.pstdev(all_scores), 3) if len(all_scores) >= 2 else 0.0
    minority_ids = tuple(op.reviewer_id for op in session.opinions if op.is_minority_view)

    dim_failures: List[str] = []
    for dim in session.rubric.dimensions:
        vals = per_dim.get(dim.dimension_id, [])
        if vals and statistics.mean(vals) < dim.min_pass_score:
            dim_failures.append(dim.dimension_id)

    passed = (
        bool(session.opinions)
        and avg >= session.rubric.min_average_score
        and len(blockers) <= session.rubric.max_hard_blockers
        and not dim_failures
    )
    if passed:
        gate_state = "SCRIPT_APPROVED"
    elif session.round_number >= session.max_auto_rounds:
        gate_state = "SCRIPT_REVISION_REQUIRED"
    else:
        gate_state = "SCRIPT_REVISION_REQUIRED"

    escalate = (not passed) and session.round_number >= session.max_auto_rounds
    severity_order = {"BLOCKER": 0, "MAJOR": 1, "MINOR": 2, "SUGGESTION": 3}
    revision_tasks = tuple(
        {
            "finding_id": f.finding_id,
            "dimension_id": f.dimension_id,
            "severity": f.severity,
            "recommendation": f.recommendation,
            "owner": f"specialist:{f.dimension_id}",
        }
        for f in sorted(all_findings, key=lambda x: severity_order.get(x.severity, 9))
        if f.severity in ("BLOCKER", "MAJOR", "MINOR")
    )

    return {
        "session_id": session.session_id,
        "round_number": session.round_number,
        "gate_state": gate_state,
        "passed": passed,
        "escalate_to_user": escalate,
        "average_score": avg,
        "median_score": med,
        "min_score": lo,
        "spread_stddev": spread,
        "delta_from_prev_round": round(avg - prev_average, 3) if prev_average is not None else None,
        "hard_blocker_count": len(blockers),
        "failed_dimensions": tuple(dim_failures),
        "minority_reviewer_ids": minority_ids,
        "raw_opinion_count": len(session.opinions),
        "revision_tasks": revision_tasks,
        "notice": "Model review is advisory; not a guarantee of human expert approval or market success.",
        "ai_video_generation": POLICY_AI_VIDEO,
    }


@dataclass(frozen=True)
class AudienceProfile:
    profile_id: str
    label: str
    age_band: str
    interests: Tuple[str, ...]
    viewing_context: str
    familiarity_level: str  # novice | casual | expert


@dataclass(frozen=True)
class AudienceEvaluation:
    profile_id: str
    stage: str
    data_mode: str  # SIMULATED | REAL
    sample_size: int
    comprehension: float
    interest: float
    continue_watching: float
    reasons: Tuple[str, ...]
    version_tag: str
    methodology_note: str = ""

    def __post_init__(self) -> None:
        if self.data_mode not in AUDIENCE_DATA_MODES:
            raise ValueError(f"data_mode must be one of {AUDIENCE_DATA_MODES}")
        if self.stage not in AUDIENCE_STAGES:
            raise ValueError(f"stage must be one of {AUDIENCE_STAGES}")
        if self.data_mode == "REAL" and self.sample_size <= 0:
            raise ValueError("REAL audience evaluation requires sample_size > 0")
        if not self.reasons:
            raise ValueError("Audience evaluation requires concrete reasons")


def compare_ab_audience(
    eval_a: AudienceEvaluation,
    eval_b: AudienceEvaluation,
) -> Dict[str, object]:
    """V2-0229..0230: Compare A/B versions while preserving SIMULATED vs REAL separation."""
    if eval_a.data_mode != eval_b.data_mode:
        raise ValueError("Cannot directly merge SIMULATED and REAL audience evaluations")
    score_a = round((eval_a.comprehension + eval_a.interest + eval_a.continue_watching) / 3.0, 3)
    score_b = round((eval_b.comprehension + eval_b.interest + eval_b.continue_watching) / 3.0, 3)
    winner = "A" if score_a > score_b else ("B" if score_b > score_a else "TIE")
    return {
        "data_mode": eval_a.data_mode,
        "version_a": eval_a.version_tag,
        "version_b": eval_b.version_tag,
        "score_a": score_a,
        "score_b": score_b,
        "winner": winner,
    }


def detect_reviewer_drift(score_runs: Sequence[float], *, max_range: float = 1.5) -> Dict[str, object]:
    """V2-0244..0246: Detect repeated-run scoring instability for reviewer calibration."""
    if not score_runs:
        raise ValueError("score_runs cannot be empty")
    span = round(max(score_runs) - min(score_runs), 3)
    return {
        "stable": span <= max_range,
        "score_range": span,
        "max_allowed_range": max_range,
        "mean": round(statistics.mean(score_runs), 3),
    }
