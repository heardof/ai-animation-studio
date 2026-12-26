"""Phase 8.1 stage quality gates (V2-0801..V2-0812) and Phase 10 workbench view-models (V2-1001..V2-1020).

Offline, deterministic core models with strict AI-video prohibition.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from studio.video_policy import assert_ai_video_prohibited


STAGE_GATE_IDS = (
    "brief_gate",
    "script_gate",
    "character_design_gate",
    "asset_license_gate",
    "storyboard_gate",
    "animatic_gate",
    "animation_gate",
    "shot_gate",
    "audio_editing_gate",
    "final_master_gate",
)

SEVERITY_LEVELS = ("BLOCKER", "WARNING", "SUGGESTION")


@dataclass(frozen=True)
class GateFinding:
    code: str
    severity: str
    message: str
    evidence_ref: str = ""
    metric_value: float | None = None

    def __post_init__(self) -> None:
        if self.severity not in SEVERITY_LEVELS:
            raise ValueError(f"Unsupported severity: {self.severity}")


@dataclass(frozen=True)
class StageGateSpec:
    gate_id: str
    task_id: str
    title: str
    required_inputs: tuple[str, ...]
    rules: tuple[str, ...]
    reviewer_roles: tuple[str, ...]
    min_score: float
    approver_role: str


@dataclass(frozen=True)
class StageGateEvaluation:
    gate_id: str
    score: float
    passed: bool
    decision: str
    blockers: tuple[GateFinding, ...] = ()
    warnings: tuple[GateFinding, ...] = ()
    suggestions: tuple[GateFinding, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "gate_id": self.gate_id,
            "score": self.score,
            "passed": self.passed,
            "decision": self.decision,
            "blockers": [f.__dict__ for f in self.blockers],
            "warnings": [f.__dict__ for f in self.warnings],
            "suggestions": [f.__dict__ for f in self.suggestions],
        }


DEFAULT_STAGE_GATES: dict[str, StageGateSpec] = {
    "brief_gate": StageGateSpec(
        gate_id="brief_gate",
        task_id="V2-0801",
        title="Brief Gate",
        required_inputs=("creative_brief", "audience_profile", "constraints"),
        rules=("target_audience_defined", "deliverable_format_declared", "no_ai_video_requested"),
        reviewer_roles=("creative_director", "producer"),
        min_score=0.75,
        approver_role="user_or_producer",
    ),
    "script_gate": StageGateSpec(
        gate_id="script_gate",
        task_id="V2-0802",
        title="Script Gate",
        required_inputs=("script_revision", "expert_reviews", "audience_simulation"),
        rules=("independent_expert_review_present", "evidence_refs_present", "no_blocking_plot_holes"),
        reviewer_roles=("script_editor", "creative_director", "audience_proxy"),
        min_score=0.78,
        approver_role="user_or_director",
    ),
    "character_design_gate": StageGateSpec(
        gate_id="character_design_gate",
        task_id="V2-0803",
        title="Character Design Gate",
        required_inputs=("character_sheet", "style_bible_ref", "turnaround_views"),
        rules=("identity_anchors_complete", "palette_matches_style_bible"),
        reviewer_roles=("art_director", "character_designer"),
        min_score=0.80,
        approver_role="art_director",
    ),
    "asset_license_gate": StageGateSpec(
        gate_id="asset_license_gate",
        task_id="V2-0804",
        title="Asset License Gate",
        required_inputs=("asset_manifest", "license_records", "security_scan_report"),
        rules=("no_unknown_license_in_delivery", "security_scan_passed", "attribution_tracked"),
        reviewer_roles=("rights_auditor", "security_reviewer"),
        min_score=0.90,
        approver_role="rights_auditor",
    ),
    "storyboard_gate": StageGateSpec(
        gate_id="storyboard_gate",
        task_id="V2-0805",
        title="Storyboard Gate",
        required_inputs=("shot_specs", "storyboard_panels", "continuity_constraints"),
        rules=("every_shot_has_purpose", "coverage_diversity_checked", "axis_180_checked"),
        reviewer_roles=("director", "cinematographer"),
        min_score=0.78,
        approver_role="director",
    ),
    "animatic_gate": StageGateSpec(
        gate_id="animatic_gate",
        task_id="V2-0806",
        title="Animatic Gate",
        required_inputs=("animatic_timeline", "temp_audio_track", "pacing_review"),
        rules=("duration_within_target", "narrative_clarity_verified", "pacing_approved"),
        reviewer_roles=("director", "editor", "audience_proxy"),
        min_score=0.78,
        approver_role="user_or_director",
    ),
    "animation_gate": StageGateSpec(
        gate_id="animation_gate",
        task_id="V2-0807",
        title="Animation Gate",
        required_inputs=("exposure_sheet", "key_poses", "pose_audit_report"),
        rules=("motion_continuity_passed", "no_missing_frames", "no_ai_video_generated"),
        reviewer_roles=("animation_director", "lead_animator"),
        min_score=0.80,
        approver_role="animation_director",
    ),
    "shot_gate": StageGateSpec(
        gate_id="shot_gate",
        task_id="V2-0808",
        title="Shot Gate",
        required_inputs=("rendered_frames", "frame_qc_report", "continuity_report"),
        rules=("zero_corrupt_frames", "style_consistency_passed", "identity_drift_below_threshold"),
        reviewer_roles=("qa_lead", "director"),
        min_score=0.82,
        approver_role="director",
    ),
    "audio_editing_gate": StageGateSpec(
        gate_id="audio_editing_gate",
        task_id="V2-0809",
        title="Audio/Editing Gate",
        required_inputs=("audio_stems", "subtitle_track", "sequence_edit"),
        rules=("loudness_in_spec", "lipsync_checked", "voice_consent_recorded"),
        reviewer_roles=("sound_director", "editor"),
        min_score=0.80,
        approver_role="sound_director",
    ),
    "final_master_gate": StageGateSpec(
        gate_id="final_master_gate",
        task_id="V2-0810",
        title="Final Master Gate",
        required_inputs=("master_video", "ffprobe_report", "credits_and_licenses", "provenance_bundle"),
        rules=("av_sync_passed", "zero_black_frames", "delivery_manifest_complete", "no_ai_video_generated"),
        reviewer_roles=("executive_producer", "qa_lead", "rights_auditor"),
        min_score=0.88,
        approver_role="user_final_signoff",
    ),
}


def evaluate_stage_gate(
    gate_id: str,
    *,
    score: float,
    provided_inputs: set[str] | tuple[str, ...] | list[str],
    findings: list[GateFinding] | None = None,
    requested_capability: str | None = None,
    gate_registry: dict[str, StageGateSpec] | None = None,
) -> StageGateEvaluation:
    """Evaluate a stage gate with blocker/warning/suggestion separation (V2-0811..V2-0812)."""
    if requested_capability:
        assert_ai_video_prohibited(requested_capability, context="stage_gate")
    registry = gate_registry or DEFAULT_STAGE_GATES
    if gate_id not in registry:
        raise KeyError(f"Unknown stage gate: {gate_id}")
    spec = registry[gate_id]
    provided = set(provided_inputs)
    blockers: list[GateFinding] = []
    warnings: list[GateFinding] = []
    suggestions: list[GateFinding] = []

    for missing in spec.required_inputs:
        if missing not in provided:
            blockers.append(
                GateFinding(
                    code="MISSING_REQUIRED_INPUT",
                    severity="BLOCKER",
                    message=f"Gate {gate_id} missing required input: {missing}",
                    evidence_ref=missing,
                )
            )

    for item in findings or ():
        if item.severity == "BLOCKER":
            blockers.append(item)
        elif item.severity == "WARNING":
            warnings.append(item)
        else:
            suggestions.append(item)

    if score < spec.min_score:
        blockers.append(
            GateFinding(
                code="SCORE_BELOW_THRESHOLD",
                severity="BLOCKER",
                message=f"Score {score:.2f} below minimum threshold {spec.min_score:.2f}",
                metric_value=score,
            )
        )

    passed = len(blockers) == 0
    decision = "APPROVED" if passed else "BLOCKED"
    return StageGateEvaluation(
        gate_id=gate_id,
        score=score,
        passed=passed,
        decision=decision,
        blockers=tuple(blockers),
        warnings=tuple(warnings),
        suggestions=tuple(suggestions),
    )


WORKBENCH_PANELS: tuple[tuple[str, str], ...] = (
    ("dashboard", "V2-1001"),
    ("brief_editor", "V2-1002"),
    ("story_compare", "V2-1003"),
    ("script_diff", "V2-1004"),
    ("expert_review_panel", "V2-1005"),
    ("audience_simulation", "V2-1006"),
    ("real_audience_import", "V2-1007"),
    ("asset_library_browser", "V2-1008"),
    ("license_compat_panel", "V2-1009"),
    ("storyboard_contact_sheet", "V2-1010"),
    ("animatic_timeline", "V2-1011"),
    ("entity_manager", "V2-1012"),
    ("shot_timeline", "V2-1013"),
    ("frame_viewer_compare", "V2-1014"),
    ("agent_monitor", "V2-1015"),
    ("review_center", "V2-1016"),
    ("rework_center", "V2-1017"),
    ("render_center", "V2-1018"),
    ("cost_efficiency_panel", "V2-1019"),
    ("control_actions", "V2-1020"),
)

SUPPORTED_CONTROLS = ("pause", "resume", "cancel", "takeover", "lock", "unlock")


@dataclass
class WorkbenchSnapshot:
    project_id: str
    panels: dict[str, dict[str, Any]] = field(default_factory=dict)
    available_controls: tuple[str, ...] = SUPPORTED_CONTROLS
    ai_video_enabled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "ai_video_enabled": self.ai_video_enabled,
            "available_controls": list(self.available_controls),
            "panel_count": len(self.panels),
            "panels": self.panels,
        }


def build_workbench_snapshot(
    project_id: str,
    *,
    stage_evaluations: dict[str, StageGateEvaluation] | None = None,
    panel_payloads: dict[str, dict[str, Any]] | None = None,
    locked_items: tuple[str, ...] = (),
) -> WorkbenchSnapshot:
    """Build deterministic offline view-model covering all 20 Phase 10 workbench panels."""
    payloads = panel_payloads or {}
    evals = stage_evaluations or {}
    panels: dict[str, dict[str, Any]] = {}
    for panel_id, task_id in WORKBENCH_PANELS:
        entry = {
            "panel_id": panel_id,
            "task_id": task_id,
            "status": "READY",
            "data": dict(payloads.get(panel_id, {})),
        }
        if panel_id == "review_center" and evals:
            entry["data"]["gates"] = {k: v.to_dict() for k, v in evals.items()}
        elif panel_id == "control_actions":
            entry["data"]["controls"] = list(SUPPORTED_CONTROLS)
            entry["data"]["locked_items"] = list(locked_items)
        panels[panel_id] = entry
    return WorkbenchSnapshot(project_id=project_id, panels=panels, ai_video_enabled=False)
