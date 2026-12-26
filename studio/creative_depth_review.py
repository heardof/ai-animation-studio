"""Creative Depth Review, Adversarial Stress-Test & Intent Guard (Chapter 30).

Implements:
- V2-1844: Independent adversarial / stress-test review for cliché, logic gaps, and rushed shortcuts.
- V2-1845: Evidence-backed `CreativeDepthReport` across the 11 canonical dimensions (no self-approval).
- V2-1849: Creative intent protection & complexity fallback guard (blocks silent downgrades).

Pure stdlib, offline-safe, zero external credentials required.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEPTH_DIMENSIONS = (
    "originality",
    "theme_depth",
    "causal_integrity",
    "character_layers",
    "world_credibility",
    "visual_memorability",
    "cinematic_expression",
    "emotional_resonance",
    "sound_storytelling",
    "audience_comprehension",
    "production_feasibility",
)

PROTECTED_CREATIVE_ELEMENTS = (
    "key_characters",
    "visual_landmarks",
    "action_motion",
    "environment_space",
    "sound_layers",
)

_SHORTCUT_RISK_RULES: tuple[tuple[str, str, str], ...] = (
    (
        "slideshow_risk",
        "static_slideshow",
        "Production route resembles static image slideshow rather than animated cinema.",
    ),
    (
        "single_background_risk",
        "single_background",
        "Multi-scene story relies on a single isolated background without spatial coverage.",
    ),
    (
        "duo_collapse_risk",
        "crowd_collapse",
        "Group/public scene collapses to protagonists plus one extra without rationale.",
    ),
    (
        "generic_audio_risk",
        "generic_sound",
        "Sound design uses generic VO/BGM without character voice, ambience, or Foley cues.",
    ),
    (
        "template_reuse_risk",
        "template_shortcut",
        "Direction mirrors a default template without distinct narrative or visual motif.",
    ),
)


class CreativeDepthError(ValueError):
    """Raised on invalid review payloads, self-approval, or silent creative downgrade."""


@dataclass(frozen=True)
class DimensionScore:
    dimension: str
    score: float
    evidence_refs: tuple[str, ...]
    note: str = ""

    def __post_init__(self) -> None:
        if self.dimension not in DEPTH_DIMENSIONS:
            raise CreativeDepthError(f"Unknown depth dimension: {self.dimension}")
        if not (0.0 <= self.score <= 10.0):
            raise CreativeDepthError(f"Score for {self.dimension} must be within 0..10")
        if not self.evidence_refs or not all(str(e).strip() for e in self.evidence_refs):
            raise CreativeDepthError(
                f"Dimension '{self.dimension}' requires at least one concrete evidence reference."
            )


def build_creative_depth_report(
    brief_id: str,
    *,
    author_id: str,
    reviewer_id: str,
    perspective: str,
    dimension_scores: list[dict[str, Any]],
    pass_threshold: float = 6.5,
) -> dict[str, Any]:
    """Build an evidence-backed CreativeDepthReport with strict no-self-approval gate (V2-1845)."""
    if not str(brief_id or "").strip():
        raise CreativeDepthError("brief_id is required")
    if not str(author_id or "").strip() or not str(reviewer_id or "").strip():
        raise CreativeDepthError("author_id and reviewer_id are required")
    if author_id.strip().lower() == reviewer_id.strip().lower():
        raise CreativeDepthError("Creator/author cannot self-approve a CreativeDepthReport.")
    if not (0.0 <= pass_threshold <= 10.0):
        raise CreativeDepthError("pass_threshold must be within 0..10")

    parsed: dict[str, DimensionScore] = {}
    for entry in dimension_scores:
        dim = str(entry.get("dimension") or "").strip().lower()
        if dim in parsed:
            raise CreativeDepthError(f"Duplicate dimension score: {dim}")
        refs = tuple(str(r).strip() for r in (entry.get("evidence_refs") or []) if str(r).strip())
        parsed[dim] = DimensionScore(
            dimension=dim,
            score=float(entry.get("score", 0.0)),
            evidence_refs=refs,
            note=str(entry.get("note") or ""),
        )

    missing = [d for d in DEPTH_DIMENSIONS if d not in parsed]
    if missing:
        raise CreativeDepthError(f"Missing required depth dimensions: {', '.join(missing)}")

    avg_score = round(sum(ds.score for ds in parsed.values()) / len(DEPTH_DIMENSIONS), 2)
    below_floor = [ds.dimension for ds in parsed.values() if ds.score < 5.0]
    passed = (avg_score >= pass_threshold) and not below_floor

    return {
        "brief_id": brief_id.strip(),
        "author_id": author_id.strip(),
        "reviewer_id": reviewer_id.strip(),
        "perspective": str(perspective or "creative_director").strip().lower(),
        "average_score": avg_score,
        "pass_threshold": pass_threshold,
        "dimensions_below_floor": below_floor,
        "passed": passed,
        "scores": [
            {
                "dimension": parsed[d].dimension,
                "score": parsed[d].score,
                "evidence_refs": list(parsed[d].evidence_refs),
                "note": parsed[d].note,
            }
            for d in DEPTH_DIMENSIONS
        ],
    }


def run_adversarial_stress_test(direction_spec: dict[str, Any]) -> dict[str, Any]:
    """Run independent adversarial checks for cliché, rushed shortcuts, and thin worldbuilding (V2-1844)."""
    if not isinstance(direction_spec, dict):
        raise CreativeDepthError("direction_spec must be a dict")

    flags = direction_spec.get("risk_flags") or {}
    findings: list[dict[str, str]] = []

    for flag_key, tag, message in _SHORTCUT_RISK_RULES:
        if flags.get(flag_key):
            findings.append({"tag": tag, "severity": "MAJOR", "message": message})

    scene_count = int(direction_spec.get("scene_count", 0))
    shot_count = int(direction_spec.get("shot_count", 0))
    if scene_count <= 1 and not direction_spec.get("single_scene_justified"):
        findings.append(
            {
                "tag": "single_scene_unjustified",
                "severity": "WARNING",
                "message": "Only 1 scene planned without explicit narrative justification.",
            }
        )
    if shot_count < 3:
        findings.append(
            {
                "tag": "insufficient_shot_coverage",
                "severity": "MAJOR",
                "message": "Fewer than 3 shots planned; add establishing, mid, and close-up coverage.",
            }
        )
    if not str(direction_spec.get("visual_motif") or "").strip():
        findings.append(
            {
                "tag": "missing_visual_motif",
                "severity": "WARNING",
                "message": "No recurring visual motif specified.",
            }
        )

    major_count = sum(1 for f in findings if f["severity"] == "MAJOR")
    return {
        "passed": major_count == 0,
        "major_count": major_count,
        "warning_count": len(findings) - major_count,
        "findings": findings,
    }


def evaluate_complexity_fallback(
    *,
    original_elements: list[str],
    proposed_elements: list[str],
    alternative_route: str = "",
    approved_by: str = "",
) -> dict[str, Any]:
    """Protect core creative intent against silent complexity downgrades (V2-1849)."""
    orig = {str(x).strip().lower() for x in original_elements if str(x).strip()}
    prop = {str(x).strip().lower() for x in proposed_elements if str(x).strip()}
    dropped_protected = sorted(
        e for e in (orig - prop) if e in PROTECTED_CREATIVE_ELEMENTS
    )
    if not dropped_protected:
        return {
            "allowed": True,
            "silent_downgrade_detected": False,
            "dropped_protected": [],
            "requires_user_approval": False,
            "alternative_route": str(alternative_route or "").strip(),
        }

    approved = bool(str(approved_by or "").strip())
    has_alt = bool(str(alternative_route or "").strip())
    if not approved:
        return {
            "allowed": False,
            "silent_downgrade_detected": True,
            "dropped_protected": dropped_protected,
            "requires_user_approval": True,
            "alternative_route": str(alternative_route or "").strip(),
            "blocker": (
                "Cannot silently drop protected creative element(s): "
                + ", ".join(dropped_protected)
                + ("" if has_alt else " (no alternative production route proposed).")
            ),
        }
    return {
        "allowed": True,
        "silent_downgrade_detected": False,
        "dropped_protected": dropped_protected,
        "requires_user_approval": False,
        "approved_by": approved_by.strip(),
        "alternative_route": str(alternative_route or "").strip(),
    }
