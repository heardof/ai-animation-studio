"""Tests for Scene Composition Intelligence (Chapter 28, V2-1742..V2-1775)."""
from __future__ import annotations

import pytest

from studio.core import Studio
from studio.quality_pipeline import QualityPipeline
from studio.scene_composition import (
    SceneCompositionError,
    SceneCompositionSystem,
    analyze_scene_context,
    detect_duplicate_characters,
)


def _make_studio(tmp_path):
    studio = Studio(tmp_path / "studio")
    proj = studio.create_project("Morning Commute Safety PSA")
    return studio, proj["id"]


def test_analyze_scene_context_busy_morning_vs_solitude():
    busy_wide = analyze_scene_context(
        {
            "location_type": "office lobby",
            "time_of_day": "workday morning",
            "event_summary": "employees commuting and badging in at rush hour",
            "capacity": 40,
        },
        shot_framing="WIDE",
    )
    assert busy_wide["density_level"] in ("BUSY", "CROWDED")
    assert busy_wide["recommended_min"] >= 4
    assert busy_wide["solitude_detected"] is False

    busy_closeup = analyze_scene_context(
        {
            "location_type": "office lobby",
            "time_of_day": "workday morning",
            "event_summary": "employees commuting and badging in",
            "capacity": 40,
        },
        shot_framing="CLOSE_UP",
    )
    assert busy_closeup["recommended_max"] <= busy_wide["recommended_max"]

    solo = analyze_scene_context(
        {
            "location_type": "solo office",
            "time_of_day": "late night",
            "event_summary": "protagonist working alone after hours",
            "capacity": 1,
            "solitude_required": True,
        },
        shot_framing="WIDE",
    )
    assert solo["density_level"] in ("EMPTY", "QUIET")
    assert solo["solitude_detected"] is True
    assert solo["recommended_max"] <= 2


def test_anti_simplification_flags_under_populated_busy_scene_and_pushes_findings(tmp_path):
    studio, pid = _make_studio(tmp_path)
    sc = SceneCompositionSystem(studio)
    ctx = sc.create_context(
        pid,
        "SC01",
        "office lobby",
        time_of_day="workday morning",
        event_summary="morning commute and badge check-in",
        capacity=30,
    )
    plan = sc.create_population_plan(ctx["id"], shot_id="SH01", shot_framing="WIDE", production_medium="2D")
    assert plan["density_level"] == "BUSY"
    assert "layered_hand_drawn_characters" in plan["crowd_strategies"]

    layout = sc.create_environment_layout(
        ctx["id"],
        template_name="lobby",
        spatial_anchors={"turnstile_side": "north", "elevator_bank": "east"},
    )
    # Collapse a busy morning lobby to protagonist + 1 passerby (classic failure mode).
    report = sc.audit_composition(
        ctx["id"],
        plan["id"],
        layout["id"],
        actual_roster=[
            {"name": "Hero", "role_type": "protagonist", "appearance_id": "hero_a", "outfit": "navy_suit", "pose": "walk"},
            {"name": "Passerby", "role_type": "passerby", "appearance_id": "bg_1", "outfit": "grey_coat", "pose": "stand"},
        ],
        shot_id="SH01",
        push_to_quality_pipeline=True,
    )
    assert report["passed"] is False
    categories = {f["category"] for f in report["findings"]}
    assert "UNDER_POPULATED_SCENE" in categories
    assert len(report["quality_pipeline_finding_ids"]) == len(report["findings"])

    qp_items = QualityPipeline(studio).list(pid)
    assert any(i["category"] == "UNDER_POPULATED_SCENE" for i in qp_items)


def test_override_allows_intentional_low_density(tmp_path):
    studio, pid = _make_studio(tmp_path)
    sc = SceneCompositionSystem(studio)
    ctx = sc.create_context(pid, "SC02", "office lobby", time_of_day="morning", capacity=25)
    plan = sc.create_population_plan(ctx["id"], shot_framing="WIDE")
    layout = sc.create_environment_layout(ctx["id"], template_name="lobby")
    sc.record_override(ctx["id"], "INTENTIONAL_EMPTY_BEAT", "Dramatic pause before crowd enters", approved_by="director")

    report = sc.audit_composition(
        ctx["id"],
        plan["id"],
        layout["id"],
        actual_roster=[{"name": "Hero", "role_type": "protagonist", "appearance_id": "h1", "outfit": "suit", "pose": "pause"}],
    )
    assert report["passed"] is True
    assert report["expected"]["override_active"] is True


def test_negative_solitude_scene_does_not_force_crowd(tmp_path):
    studio, pid = _make_studio(tmp_path)
    sc = SceneCompositionSystem(studio)
    ctx = sc.create_context(
        pid,
        "SC03",
        "solo_office",
        time_of_day="late night",
        event_summary="single person working alone",
        capacity=1,
        solitude_required=True,
    )
    plan = sc.create_population_plan(ctx["id"], shot_framing="WIDE")
    layout = sc.create_environment_layout(ctx["id"], template_name="solo_office")

    ok = sc.audit_composition(
        ctx["id"],
        plan["id"],
        layout["id"],
        actual_roster=[{"name": "Hero", "role_type": "protagonist", "appearance_id": "h1", "outfit": "hoodie", "pose": "typing"}],
    )
    assert ok["passed"] is True

    too_many = sc.audit_composition(
        ctx["id"],
        plan["id"],
        layout["id"],
        actual_roster=[
            {"name": f"Extra{i}", "role_type": "background", "appearance_id": f"e{i}", "outfit": f"o{i}", "pose": f"p{i}"}
            for i in range(5)
        ],
    )
    assert any(f["category"] == "OVER_POPULATED_SOLO_SCENE" for f in too_many["findings"])


def test_duplicate_clone_and_missing_layers_and_anchor_conflict(tmp_path):
    studio, pid = _make_studio(tmp_path)
    sc = SceneCompositionSystem(studio)
    ctx = sc.create_context(pid, "SC04", "corridor", time_of_day="morning", capacity=20)
    plan = sc.create_population_plan(ctx["id"], shot_framing="ESTABLISHING")
    ref_layout = sc.create_environment_layout(
        ctx["id"],
        template_name="corridor",
        spatial_anchors={"exit_door": "left", "badge_panel": "right"},
    )
    bad_layout = sc.create_environment_layout(
        ctx["id"],
        layers={"midground": ["wall"]},  # missing foreground/background
        left_extension="",
        right_extension="",
        spatial_anchors={"exit_door": "right", "badge_panel": "right"},
    )
    roster = [
        {"name": "Hero", "role_type": "protagonist", "appearance_id": "hero", "outfit": "navy", "pose": "walk"},
        {"name": "HeroClone", "role_type": "background", "appearance_id": "hero", "outfit": "navy", "pose": "walk"},
        {"name": "BG1", "role_type": "background", "appearance_id": "bg", "outfit": "gray", "pose": "stand"},
        {"name": "BG2", "role_type": "background", "appearance_id": "bg", "outfit": "gray", "pose": "stand"},
    ]
    report = sc.audit_composition(
        ctx["id"], plan["id"], bad_layout["id"], roster, reference_layout_id=ref_layout["id"]
    )
    assert report["passed"] is False
    categories = {f["category"] for f in report["findings"]}
    assert "PROTAGONIST_CLONE_AS_BACKGROUND" in categories
    assert "DUPLICATE_BACKGROUND_CHARACTER" in categories
    assert "MISSING_ENVIRONMENT_LAYERS" in categories
    assert "MISSING_LATERAL_EXTENSION" in categories
    assert "SPATIAL_ANCHOR_CONFLICT" in categories


def test_detect_duplicate_characters_empty():
    assert detect_duplicate_characters([]) == []


def test_invalid_inputs_rejected(tmp_path):
    studio, pid = _make_studio(tmp_path)
    sc = SceneCompositionSystem(studio)
    with pytest.raises(SceneCompositionError):
        sc.create_context(pid, "", "office")
    ctx = sc.create_context(pid, "SC05", "office")
    with pytest.raises(SceneCompositionError):
        sc.create_environment_layout(ctx["id"], template_name="nonexistent_template")
    with pytest.raises(SceneCompositionError):
        sc.create_population_plan(ctx["id"], production_medium="AI_VIDEO")
