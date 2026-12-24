"""Tests for ToolCapabilityCatalog & ToolSkillManifest (Chapter 29)."""
from __future__ import annotations

import pytest

from studio.core import Studio
from studio.tool_skills import ToolCapabilityCatalog, ToolSkillError


def _make_catalog(tmp_path):
    studio = Studio(tmp_path / "studio")
    return ToolCapabilityCatalog(studio)


def test_seed_default_catalog_is_idempotent_and_caps_unverified_levels(tmp_path):
    cat = _make_catalog(tmp_path)
    first = cat.seed_default_catalog()
    assert first["seeded_count"] >= 10
    second = cat.seed_default_catalog()
    assert second["seeded_count"] == 0

    all_items = cat.list_manifests()
    tool_ids = {i["tool_id"] for i in all_items}
    assert {"krita", "blender", "ffmpeg", "threejs", "opentoonz"} <= tool_ids
    assert all(i["skill_level"] in ("L0", "L1", "L2") for i in all_items)


def test_l3_and_l4_require_benchmark_and_integration_evidence(tmp_path):
    cat = _make_catalog(tmp_path)
    with pytest.raises(ToolSkillError):
        cat.register_manifest("threejs", "Three.js", "REALTIME_3D", tool_version="0.170.0", skill_level="L3")

    item = cat.register_manifest("threejs", "Three.js", "REALTIME_3D", tool_version="0.170.0", skill_level="L0", exchange_formats=["glTF", "GLB", "PNG"])
    with pytest.raises(ToolSkillError):
        cat.promote_level(item["id"], "L3")

    promoted = cat.promote_level(
        item["id"], "L3",
        benchmark_project_ref="bench/threejs_frame_capture_v1",
        evidence={"render_or_integration_test": "24 frames 1280x720 PNG sha256 verified"},
    )
    assert promoted["skill_level"] == "L3"

    with pytest.raises(ToolSkillError):
        cat.promote_level(item["id"], "L2")


def test_ai_video_tools_are_strictly_rejected(tmp_path):
    cat = _make_catalog(tmp_path)
    for bad_id in ("sora", "runway_gen3", "kling_video", "text_to_video_api"):
        with pytest.raises(ToolSkillError):
            cat.register_manifest(bad_id, "Prohibited Tool", "EDITING_DELIVERY")


def test_filter_by_category_level_and_exchange_format(tmp_path):
    cat = _make_catalog(tmp_path)
    cat.seed_default_catalog()
    realtime = cat.list_manifests(category="REALTIME_3D")
    assert {i["tool_id"] for i in realtime} >= {"threejs", "babylonjs", "godot"}

    gltf_tools = cat.list_manifests(exchange_format="glTF")
    assert "blender" in {i["tool_id"] for i in gltf_tools}
    assert "threejs" in {i["tool_id"] for i in gltf_tools}
