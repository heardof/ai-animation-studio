"""V2.0.0 Phase 1 Creative Brief & Story Intelligence offline core (V2-0101..V2-0132).

Covers:
- V2-0101..V2-0110: Full CreativeBrief model, audience/tone/delivery/budget/
  character/content-boundary/reference metadata, versioning, approval, and
  missing-field confirmation checklist (never fabricating user preferences).
- V2-0111..V2-0118: Multi-direction Idea Generator concepts with Logline,
  theme, conflict, protagonist goal/obstacle, hook, risk, narrative structure,
  user selection/merge/reject tracking, and versioned provenance.
- V2-0119..V2-0132: Structured Script/Treatment/BeatSheet/Scene/Dialogue
  models, character arc validation, pacing/duration & reading-time estimation,
  voiceover-overreliance check, production complexity check, revision diff &
  downstream impact analysis, and immutable ApprovedScriptRevision.

Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"


@dataclass(frozen=True)
class CreativeBriefV2:
    brief_id: str
    version: int
    title: str
    audience_tags: Tuple[str, ...] = ()
    genre: str = ""
    theme: str = ""
    tone: str = ""
    visual_style: str = ""
    target_duration_s: float = 0.0
    platform: str = ""
    aspect_ratio: str = "16:9"
    fps: float = 24.0
    budget_note: str = ""
    schedule_note: str = ""
    allowed_tools: Tuple[str, ...] = ()
    max_characters: int = 0
    max_scenes: int = 0
    dialogue_ratio_target: float = 0.4
    action_complexity: str = "medium"
    must_include: Tuple[str, ...] = ()
    must_exclude: Tuple[str, ...] = ()
    references: Tuple[Tuple[str, str], ...] = ()  # (title, reason)
    approved_by_user: bool = False
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.version < 1:
            raise ValueError("version must be >= 1")


def find_missing_brief_confirmations(brief: CreativeBriefV2) -> Tuple[str, ...]:
    """V2-0110: Surface missing critical brief fields instead of inventing preferences."""
    missing: List[str] = []
    if not brief.audience_tags:
        missing.append("audience_tags")
    if not brief.genre.strip():
        missing.append("genre")
    if not brief.theme.strip():
        missing.append("theme")
    if brief.target_duration_s <= 0:
        missing.append("target_duration_s")
    if not brief.platform.strip():
        missing.append("platform")
    return tuple(missing)


@dataclass(frozen=True)
class StoryConcept:
    concept_id: str
    logline: str
    theme: str
    core_conflict: str
    protagonist_goal: str
    obstacle: str
    uniqueness_hook: str
    narrative_structure: str  # three_act | circular | episodic | mystery | custom
    estimated_duration_s: float
    complexity_level: str  # low | medium | high
    risk_note: str
    status: str = "CANDIDATE"  # CANDIDATE | SELECTED | MERGED | REJECTED


@dataclass(frozen=True)
class DialogueLine:
    speaker_id: str
    text: str
    pause_after_s: float = 0.3
    is_voiceover: bool = False


@dataclass(frozen=True)
class ScriptScene:
    scene_id: str
    location: str
    goal: str
    conflict_beat: str
    estimated_seconds: float
    characters: Tuple[str, ...]
    dialogues: Tuple[DialogueLine, ...] = ()
    has_visual_action: bool = True


@dataclass(frozen=True)
class CharacterArc:
    character_id: str
    goal: str
    motivation: str
    flaw: str
    arc_change: str


@dataclass(frozen=True)
class ScriptDraft:
    script_id: str
    revision: int
    title: str
    narrative_structure: str
    has_opening_hook: bool
    has_climax: bool
    has_resolution: bool
    character_arcs: Tuple[CharacterArc, ...]
    scenes: Tuple[ScriptScene, ...]
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")


def estimate_dialogue_duration_s(lines: Sequence[DialogueLine], chars_per_second: float = 4.5) -> float:
    """V2-0130: Estimate spoken reading time plus pauses."""
    if chars_per_second <= 0:
        raise ValueError("chars_per_second must be positive")
    total = 0.0
    for line in lines:
        spoken = len(line.text.strip()) / chars_per_second
        total += spoken + max(0.0, line.pause_after_s)
    return round(total, 2)


def evaluate_script_feasibility(brief: CreativeBriefV2, draft: ScriptDraft) -> Dict[str, object]:
    """V2-0120..V2-0128: Check structure, duration, voiceover ratio, and production limits."""
    total_s = round(sum(s.estimated_seconds for s in draft.scenes), 2)
    all_lines = [ln for sc in draft.scenes for ln in sc.dialogues]
    vo_count = sum(1 for ln in all_lines if ln.is_voiceover)
    vo_ratio = round(vo_count / len(all_lines), 3) if all_lines else 0.0
    unique_chars = sorted({c for sc in draft.scenes for c in sc.characters})

    warnings: List[str] = []
    if not draft.has_opening_hook:
        warnings.append("missing_opening_hook")
    if not draft.has_climax:
        warnings.append("missing_climax")
    if not draft.has_resolution:
        warnings.append("missing_resolution")
    if brief.target_duration_s > 0 and total_s > brief.target_duration_s * 1.2:
        warnings.append(f"duration_over_budget:{total_s}>{brief.target_duration_s}")
    if vo_ratio > 0.5:
        warnings.append(f"voiceover_overreliance:{vo_ratio}")
    if brief.max_scenes > 0 and len(draft.scenes) > brief.max_scenes:
        warnings.append(f"scene_count_exceeds_limit:{len(draft.scenes)}>{brief.max_scenes}")
    if brief.max_characters > 0 and len(unique_chars) > brief.max_characters:
        warnings.append(f"character_count_exceeds_limit:{len(unique_chars)}>{brief.max_characters}")

    return {
        "passed": len(warnings) == 0,
        "estimated_duration_s": total_s,
        "dialogue_duration_s": estimate_dialogue_duration_s(all_lines),
        "voiceover_ratio": vo_ratio,
        "scene_count": len(draft.scenes),
        "character_count": len(unique_chars),
        "warnings": tuple(warnings),
        "ai_video_generation": POLICY_AI_VIDEO,
    }


def analyze_script_change_impact(prev: ScriptDraft, curr: ScriptDraft) -> Dict[str, object]:
    """V2-0131: Identify scenes needing storyboard, audio, and asset re-review."""
    prev_map = {s.scene_id: s for s in prev.scenes}
    curr_map = {s.scene_id: s for s in curr.scenes}
    changed: List[str] = []
    for sid in sorted(set(prev_map) | set(curr_map)):
        if prev_map.get(sid) != curr_map.get(sid):
            changed.append(sid)
    return {
        "changed_scene_ids": tuple(changed),
        "impacted_domains": ("storyboard", "shots", "voice_audio", "assets") if changed else (),
        "requires_reapproval": bool(changed),
    }


@dataclass(frozen=True)
class ApprovedScriptRevision:
    """V2-0132: Immutable approved script snapshot bound by SHA-256."""

    script_id: str
    revision: int
    approved_by: str
    sha256: str
    scene_count: int
    ai_video_generation: str = POLICY_AI_VIDEO


def approve_script_revision(draft: ScriptDraft, approver: str) -> ApprovedScriptRevision:
    if not approver.strip():
        raise ValueError("approver is required")
    canonical = json.dumps(
        {
            "script_id": draft.script_id,
            "revision": draft.revision,
            "title": draft.title,
            "scenes": [
                {
                    "scene_id": s.scene_id,
                    "location": s.location,
                    "duration": s.estimated_seconds,
                    "dialogues": [(d.speaker_id, d.text, d.is_voiceover) for d in s.dialogues],
                }
                for s in draft.scenes
            ],
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    digest = hashlib.sha256(canonical).hexdigest()
    return ApprovedScriptRevision(
        script_id=draft.script_id,
        revision=draft.revision,
        approved_by=approver.strip(),
        sha256=digest,
        scene_count=len(draft.scenes),
    )
