"""Offline domain contracts & validators for V2.0.0 Chapters 22-26.

Covers:
- Ch 22: Creative Direction & anti-PPT-downgrade checks (V2-1401..V2-1469)
- Ch 23: Universal Reference Hub & 2D first-class AnimationPlan2D (V2-1470..V2-1522)
- Ch 24: Technique Atlas & 3-axis Style/Technique/Render composition (V2-1523..V2-1580)
- Ch 25: Cinematic multi-shot direction, coverage & continuity QA (V2-1581..V2-1638)
- Ch 26: Hard AI-video-free ProviderRegistry & Voice Production ethics (V2-1639..V2-1718)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from studio.video_policy import assert_ai_video_prohibited


# ---------------------------------------------------------------------------
# Chapter 22: Creative Direction & Visual Style Intelligence
# ---------------------------------------------------------------------------

ALLOWED_MEDIUMS = (
    "2d_hand_drawn",
    "2d_cutout",
    "2d_hybrid",
    "3d_stylized",
    "3d_realistic",
    "stop_motion",
    "mixed_media",
    "motion_graphics",
    "live_action_hybrid",
    "presentation_ppt",
)


@dataclass(frozen=True)
class CreativeIntent:
    goal: str
    audience: str
    emotion: str
    core_message: str
    call_to_action: str = ""
    taboos: tuple[str, ...] = ()
    explicit_ppt_requested: bool = False
    priority_mode: str = "balanced"  # creative_first | balanced | low_cost


def check_no_silent_ppt_downgrade(intent: CreativeIntent, selected_medium: str) -> dict[str, Any]:
    """Ensure promo/story briefs are never silently downgraded to PPT/slideshow."""
    if selected_medium not in ALLOWED_MEDIUMS:
        raise ValueError(f"Unsupported medium: {selected_medium}")
    blocked = selected_medium == "presentation_ppt" and not intent.explicit_ppt_requested
    return {
        "selected_medium": selected_medium,
        "explicit_ppt_requested": intent.explicit_ppt_requested,
        "blocked": blocked,
        "reason": (
            "Slideshow/PPT cannot be selected as default without explicit user request."
            if blocked
            else "OK"
        ),
    }


def detect_template_overuse(shot_descriptions: list[str], *, repeated_ratio_limit: float = 0.5) -> dict[str, Any]:
    """Simple offline detector for repetitive/template phrasing across shots."""
    if not shot_descriptions:
        return {"overused": False, "unique_ratio": 1.0, "warnings": []}
    normalized = [s.strip().lower() for s in shot_descriptions if s.strip()]
    unique_count = len(set(normalized))
    unique_ratio = unique_count / max(len(normalized), 1)
    warnings: list[str] = []
    if unique_ratio <= (1.0 - repeated_ratio_limit):
        warnings.append("High shot description repetition detected; diversify framing and visual hooks.")
    return {
        "overused": bool(warnings),
        "unique_ratio": round(unique_ratio, 3),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Chapter 23: Universal Reference Hub & 2D Production
# ---------------------------------------------------------------------------

ALLOWED_2D_MODES = ("FRAME_BY_FRAME", "RIGGED", "HYBRID")


@dataclass(frozen=True)
class ReferenceAsset:
    reference_id: str
    asset_type: str
    title: str
    source_url: str
    creator: str
    license_status: str  # approved | research_only | restricted | rejected
    content_hash: str
    tags: tuple[str, ...] = ()

    @property
    def deliverable_allowed(self) -> bool:
        return self.license_status == "approved"


@dataclass(frozen=True)
class AnimationPlan2D:
    plan_id: str
    shot_id: str
    mode: str
    fps: int
    frame_start: int
    frame_end: int
    key_poses: tuple[int, ...] = ()
    exposure_hold: int = 2  # 1s, 2s, 3s

    def __post_init__(self) -> None:
        if self.mode not in ALLOWED_2D_MODES:
            raise ValueError(f"Unsupported 2D mode: {self.mode}")
        if self.fps <= 0 or self.frame_end < self.frame_start:
            raise ValueError("Invalid frame range or fps")


# ---------------------------------------------------------------------------
# Chapter 24: Technique Atlas & 3-Axis Visual Composition
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class StyleTechniqueComposition:
    style_id: str
    technique_ids: tuple[str, ...]
    render_recipe_id: str
    render_engine: str
    blender_version: str = ""

    def validate(self) -> dict[str, Any]:
        assert_ai_video_prohibited(
            {"style": self.style_id, "techniques": list(self.technique_ids), "recipe": self.render_recipe_id},
            context="ch24_composition",
        )
        issues: list[str] = []
        if not self.technique_ids:
            issues.append("At least one animation technique is required.")
        if self.render_engine == "blender_eevee" and not self.blender_version:
            issues.append("Blender version must be recorded for reproducible NPR/Cel recipes.")
        return {"valid": len(issues) == 0, "issues": issues}


# ---------------------------------------------------------------------------
# Chapter 25: Cinematic Multi-Shot Direction & Coverage QA
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ShotSpec:
    shot_id: str
    scene_id: str
    order_index: int
    narrative_purpose: str
    shot_size: str
    camera_angle: str
    camera_motion: str
    duration_frames: int
    fps: int = 24
    screen_direction: str = "L_TO_R"


def analyze_shot_coverage(
    shots: list[ShotSpec],
    *,
    allow_single_shot: bool = False,
) -> dict[str, Any]:
    """Check multi-shot coverage diversity and 180-degree screen direction continuity."""
    if not shots:
        return {"valid": False, "warnings": ["No shots provided."], "continuity_findings": []}
    warnings: list[str] = []
    continuity_findings: list[dict[str, str]] = []
    if len(shots) == 1 and not allow_single_shot:
        warnings.append("Single-shot sequence detected without explicit single-shot override.")
    shot_sizes = {s.shot_size for s in shots}
    if len(shots) >= 3 and len(shot_sizes) < 2:
        warnings.append("Monotonous shot sizes detected; consider varying framing for visual clarity.")
    ordered = sorted(shots, key=lambda s: s.order_index)
    for prev, curr in zip(ordered, ordered[1:]):
        if prev.scene_id == curr.scene_id and prev.screen_direction != curr.screen_direction:
            continuity_findings.append(
                {
                    "previous_shot_id": prev.shot_id,
                    "next_shot_id": curr.shot_id,
                    "issue_type": "AXIS_180_FLIP",
                    "severity": "WARNING",
                    "description": f"Screen direction changed from {prev.screen_direction} to {curr.screen_direction}",
                }
            )
    return {
        "valid": len(warnings) == 0,
        "shot_count": len(shots),
        "unique_shot_sizes": sorted(shot_sizes),
        "warnings": warnings,
        "continuity_findings": continuity_findings,
    }


# ---------------------------------------------------------------------------
# Chapter 26: Hard AI-Video-Free Provider Registry & Voice Consent Ethics
# ---------------------------------------------------------------------------

ALLOWED_PROVIDER_KINDS = ("llm", "image", "audio", "tts", "pose", "embedding")


@dataclass
class SafeProviderRegistry:
    """Registry allowing LLM/Image/Audio/TTS/Pose/Embedding; hard-blocks AI video."""

    providers: dict[str, dict[str, Any]] = field(default_factory=dict)

    def register(self, provider_id: str, kind: str, model_name: str, metadata: dict[str, Any] | None = None) -> None:
        assert_ai_video_prohibited(
            {"provider_id": provider_id, "kind": kind, "model_name": model_name, "meta": metadata or {}},
            context="provider_registry",
        )
        if kind not in ALLOWED_PROVIDER_KINDS:
            raise ValueError(f"Unsupported provider kind: {kind}")
        self.providers[provider_id] = {
            "provider_id": provider_id,
            "kind": kind,
            "model_name": model_name,
            "metadata": dict(metadata or {}),
        }


@dataclass(frozen=True)
class VoiceConsentRecord:
    voice_id: str
    talent_name: str
    consent_verified: bool
    is_voice_clone: bool
    commercial_allowed: bool
    evidence_ref: str = ""

    def validate_for_production(self) -> None:
        if self.is_voice_clone and not self.consent_verified:
            raise PermissionError(
                f"Voice cloning for '{self.voice_id}' is blocked without verified explicit consent."
            )
        if self.is_voice_clone and not self.evidence_ref:
            raise PermissionError(
                f"Voice cloning for '{self.voice_id}' requires consent evidence reference."
            )
