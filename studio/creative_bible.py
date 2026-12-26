"""Unified Creative Bible, stage gates, audience feedback & similarity diagnostic (Chapter 30).

Covers:
- V2-1833: Pre-creative goal/audience/emotion/cultural/constraint analysis (blocks raw template cloning).
- V2-1835: Story Bible / World Bible unified structure.
- V2-1836: Character Bible (lead/supporting/ensemble/background + relationships).
- V2-1837: Scene / Environment Bible (spatial map, logic, crowd activity, continuity anchors).
- V2-1838: Theme, metaphor, conflict, causality, character arc & emotion curve depth analysis.
- V2-1839: Visual Bible (motif, color script, materials, lighting, composition, style technique).
- V2-1840: Cinematic Bible (camera language, key moments, blocking, editing rhythm).
- V2-1841: Sound Bible (character voice, narration, ambience, Foley, music motifs).
- V2-1842: Creative reference research & license tracking (blocks unlicensed copying).
- V2-1843: Dual-option direction comparison (high-creative vs feasible; no blind cheapest pick).
- V2-1846: 6-stage quality gates (concept, script, design, storyboard_animatic, animation, final_render).
- V2-1847: Audience feedback aggregator strictly separating simulated vs real samples.
- V2-1848: Reference similarity / template repetition diagnostic (never claims legal verdict).

Pure stdlib, offline-safe, zero external credentials. Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence


CANONICAL_CHARACTER_ROLES = ("lead", "supporting", "ensemble", "background")
CANONICAL_STAGES = (
    "concept",
    "script",
    "design",
    "storyboard_animatic",
    "animation",
    "final_render",
)
_TOKEN_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]+", re.IGNORECASE)


class CreativeBibleError(ValueError):
    """Raised when a Creative Bible record violates completeness or anti-shortcut rules."""


def _require_text(val: Any, label: str) -> str:
    s = str(val or "").strip()
    if not s:
        raise CreativeBibleError(f"{label} is required and cannot be empty")
    return s


def build_pre_creative_analysis(
    *,
    goal: str,
    audience: str,
    emotion_arc: str,
    cultural_context: str,
    constraints: Sequence[str] = (),
    template_only: bool = False,
) -> dict[str, Any]:
    """Validate pre-creative analysis before direction drafting (V2-1833)."""
    if template_only:
        raise CreativeBibleError("Direct template-only creation is forbidden; complete pre-creative analysis first.")
    return {
        "goal": _require_text(goal, "goal"),
        "audience": _require_text(audience, "audience"),
        "emotion_arc": _require_text(emotion_arc, "emotion_arc"),
        "cultural_context": _require_text(cultural_context, "cultural_context"),
        "constraints": [str(c).strip() for c in constraints if str(c).strip()],
        "template_only": False,
        "ai_video_generation": "PROHIBITED",
    }


def build_story_world_bible(
    *,
    premise: str,
    theme: str,
    metaphor: str,
    conflict: str,
    causal_chain: Sequence[str],
    emotion_curve: Sequence[Mapping[str, Any]],
    world_rules: Sequence[str],
    character_arcs: Mapping[str, str],
) -> dict[str, Any]:
    """Build unified Story/World Bible with narrative depth fields (V2-1835/1838)."""
    chain = [str(step).strip() for step in causal_chain if str(step).strip()]
    if len(chain) < 3:
        raise CreativeBibleError("causal_chain requires at least 3 linked beats (setup/escalation/resolution)")
    if not emotion_curve:
        raise CreativeBibleError("emotion_curve must contain at least one beat")
    if not world_rules:
        raise CreativeBibleError("world_rules must contain at least one rule")
    if not character_arcs:
        raise CreativeBibleError("character_arcs must define at least one arc")

    return {
        "premise": _require_text(premise, "premise"),
        "theme": _require_text(theme, "theme"),
        "metaphor": _require_text(metaphor, "metaphor"),
        "conflict": _require_text(conflict, "conflict"),
        "causal_chain": chain,
        "emotion_curve": [dict(p) for p in emotion_curve],
        "world_rules": [str(r).strip() for r in world_rules if str(r).strip()],
        "character_arcs": {str(k).strip(): _require_text(v, f"character_arc.{k}") for k, v in character_arcs.items()},
        "ai_video_generation": "PROHIBITED",
    }


def build_character_bible(
    characters: Sequence[Mapping[str, Any]],
    relationships: Sequence[Mapping[str, str]] = (),
) -> dict[str, Any]:
    """Build Character Bible covering roles and validated relationship edges (V2-1836)."""
    if not characters:
        raise CreativeBibleError("characters list cannot be empty")
    parsed: dict[str, dict[str, Any]] = {}
    role_counts = {r: 0 for r in CANONICAL_CHARACTER_ROLES}
    for ch in characters:
        cid = _require_text(ch.get("id"), "character.id")
        if cid in parsed:
            raise CreativeBibleError(f"Duplicate character id: {cid}")
        role = str(ch.get("role", "")).strip().lower()
        if role not in CANONICAL_CHARACTER_ROLES:
            raise CreativeBibleError(f"Invalid role {role!r} for {cid}; expected one of {CANONICAL_CHARACTER_ROLES}")
        role_counts[role] += 1
        parsed[cid] = {
            "id": cid,
            "name": _require_text(ch.get("name"), f"{cid}.name"),
            "role": role,
            "silhouette": str(ch.get("silhouette") or "").strip(),
            "motivation": str(ch.get("motivation") or "").strip(),
        }

    edges: list[dict[str, str]] = []
    for rel in relationships:
        src = _require_text(rel.get("from"), "relationship.from")
        dst = _require_text(rel.get("to"), "relationship.to")
        if src not in parsed or dst not in parsed:
            raise CreativeBibleError(f"Relationship references unknown character(s): {src} -> {dst}")
        edges.append({"from": src, "to": dst, "relation": _require_text(rel.get("relation"), "relationship.relation")})

    return {"characters": list(parsed.values()), "role_counts": role_counts, "relationships": edges}


def build_scene_environment_bible(scenes: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build Scene/Environment Bible with spatial logic, population & anchors (V2-1837)."""
    if not scenes:
        raise CreativeBibleError("scenes list cannot be empty")
    out: list[dict[str, Any]] = []
    for sc in scenes:
        code = _require_text(sc.get("scene_code"), "scene_code")
        out.append({
            "scene_code": code,
            "spatial_map_ref": _require_text(sc.get("spatial_map_ref"), f"{code}.spatial_map_ref"),
            "scene_logic": _require_text(sc.get("scene_logic"), f"{code}.scene_logic"),
            "crowd_activity": _require_text(sc.get("crowd_activity"), f"{code}.crowd_activity"),
            "continuity_anchors": [str(a).strip() for a in (sc.get("continuity_anchors") or []) if str(a).strip()],
        })
    return {"scene_count": len(out), "scenes": out}


def build_visual_bible(
    *,
    visual_motif: str,
    color_script: Sequence[Mapping[str, Any]],
    materials: Sequence[str],
    lighting: str,
    composition_rules: Sequence[str],
    style_technique: str,
) -> dict[str, Any]:
    """Build Visual Bible covering motif, color script, materials, lighting & composition (V2-1839)."""
    if not color_script:
        raise CreativeBibleError("color_script cannot be empty")
    return {
        "visual_motif": _require_text(visual_motif, "visual_motif"),
        "color_script": [dict(c) for c in color_script],
        "materials": [str(m).strip() for m in materials if str(m).strip()],
        "lighting": _require_text(lighting, "lighting"),
        "composition_rules": [str(r).strip() for r in composition_rules if str(r).strip()],
        "style_technique": _require_text(style_technique, "style_technique"),
    }


def build_cinematic_bible(
    *,
    camera_language: str,
    key_visual_moments: Sequence[str],
    blocking_notes: str,
    editing_rhythm: str,
) -> dict[str, Any]:
    """Build Cinematic Bible covering camera language, key moments & pacing (V2-1840)."""
    moments = [str(m).strip() for m in key_visual_moments if str(m).strip()]
    if not moments:
        raise CreativeBibleError("key_visual_moments requires at least one key moment")
    return {
        "camera_language": _require_text(camera_language, "camera_language"),
        "key_visual_moments": moments,
        "blocking_notes": _require_text(blocking_notes, "blocking_notes"),
        "editing_rhythm": _require_text(editing_rhythm, "editing_rhythm"),
    }


def build_sound_bible(
    *,
    voice_specs: Sequence[Mapping[str, Any]],
    narration: str,
    ambience_layers: Sequence[str],
    foley_cues: Sequence[str],
    music_motifs: Sequence[str],
) -> dict[str, Any]:
    """Build Sound Bible integrating voice, ambience, Foley & music motifs (V2-1841)."""
    if not ambience_layers:
        raise CreativeBibleError("ambience_layers cannot be empty")
    if not foley_cues:
        raise CreativeBibleError("foley_cues cannot be empty")
    return {
        "voice_specs": [dict(v) for v in voice_specs],
        "narration": str(narration or "").strip(),
        "ambience_layers": [str(a).strip() for a in ambience_layers if str(a).strip()],
        "foley_cues": [str(f).strip() for f in foley_cues if str(f).strip()],
        "music_motifs": [str(m).strip() for m in music_motifs if str(m).strip()],
    }


def build_reference_research_log(references: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Track creative reference provenance and reject unlicensed copy attempts (V2-1842)."""
    entries: list[dict[str, Any]] = []
    for ref in references:
        title = _require_text(ref.get("title"), "reference.title")
        source = _require_text(ref.get("source"), "reference.source")
        license_status = str(ref.get("license_status", "reference_only")).strip().lower()
        usage = str(ref.get("usage", "inspiration_only")).strip().lower()
        if usage in ("direct_copy", "reproduce") and license_status not in ("licensed", "cc0", "public_domain"):
            raise CreativeBibleError(f"Unlicensed direct copying blocked for reference '{title}'")
        entries.append({"title": title, "source": source, "license_status": license_status, "usage": usage})
    return {"reference_count": len(entries), "references": entries}


def compare_direction_options(
    high_creative: Mapping[str, Any],
    feasible: Mapping[str, Any],
    *,
    selected_id: str,
    selection_rationale: str,
    cost_only_override: bool = False,
) -> dict[str, Any]:
    """Require dual high-creative & feasible options and forbid blind lowest-cost default (V2-1843)."""
    hc_id = _require_text(high_creative.get("id"), "high_creative.id")
    fe_id = _require_text(feasible.get("id"), "feasible.id")
    if hc_id == fe_id:
        raise CreativeBibleError("high_creative and feasible options must have distinct ids")
    if selected_id not in (hc_id, fe_id):
        raise CreativeBibleError(f"selected_id {selected_id!r} must match {hc_id!r} or {fe_id!r}")
    if cost_only_override:
        raise CreativeBibleError("Cannot select direction solely because it has the lowest cost")
    return {
        "options": [dict(high_creative), dict(feasible)],
        "selected_id": selected_id,
        "selection_rationale": _require_text(selection_rationale, "selection_rationale"),
        "lowest_cost_default_used": False,
    }


def evaluate_stage_quality_gates(stage_reports: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Evaluate all 6 canonical production stage quality gates (V2-1846)."""
    missing: list[str] = []
    failed: list[str] = []
    for stage in CANONICAL_STAGES:
        rep = stage_reports.get(stage)
        if rep is None:
            missing.append(stage)
        elif not bool(rep.get("passed", False)):
            failed.append(stage)
    return {
        "passed": not missing and not failed,
        "missing_stages": missing,
        "failed_stages": failed,
        "checked_stages": list(CANONICAL_STAGES),
    }


def aggregate_audience_feedback(samples: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Separate simulated vs real audience feedback strictly (V2-1847)."""
    real_scores: list[float] = []
    sim_scores: list[float] = []
    for s in samples:
        kind = str(s.get("sample_type", "")).strip().lower()
        score = float(s.get("score", 0.0))
        if kind == "real":
            real_scores.append(score)
        elif kind == "simulated":
            sim_scores.append(score)
        else:
            raise CreativeBibleError(f"Invalid audience sample_type {kind!r}; expected 'real' or 'simulated'")

    def _avg(vals: list[float]) -> float | None:
        return round(sum(vals) / len(vals), 2) if vals else None

    return {
        "real_count": len(real_scores),
        "real_average": _avg(real_scores),
        "simulated_count": len(sim_scores),
        "simulated_average": _avg(sim_scores),
        "samples_merged": False,
    }


def _tokens(text: str) -> set[str]:
    return {m.group(0).lower() for m in _TOKEN_RE.finditer(text or "") if len(m.group(0)) >= 2}


def detect_similarity_and_template_risk(
    current_text: str,
    prior_texts: Sequence[str],
    *,
    warning_threshold: float = 0.5,
) -> dict[str, Any]:
    """Creative similarity / repetition diagnostic (never a legal opinion) (V2-1848)."""
    cur = _tokens(current_text)
    max_sim = 0.0
    matched_idx: int | None = None
    for idx, prev in enumerate(prior_texts):
        pt = _tokens(prev)
        union = cur | pt
        sim = (len(cur & pt) / len(union)) if union else 0.0
        if sim > max_sim:
            max_sim = sim
            matched_idx = idx
    return {
        "max_similarity": round(max_sim, 3),
        "matched_index": matched_idx,
        "risk_flagged": max_sim >= warning_threshold,
        "is_legal_conclusion": False,
        "disclaimer": "Diagnostic signal for creative originality review only; not legal advice.",
    }
