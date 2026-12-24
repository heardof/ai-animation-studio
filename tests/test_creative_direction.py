"""Tests for Deep Creative Direction (Chapter 30, V2-1832..V2-1851)."""
from __future__ import annotations

import pytest

from studio.core import Studio
from studio.creative_direction import (
    REQUIRED_BIBLES,
    CreativeDirectionError,
    DeepCreativeDirection,
)


def _make_dcd(tmp_path):
    studio = Studio(tmp_path / "studio")
    proj = studio.create_project("Deep Direction Sample")
    return DeepCreativeDirection(studio), proj["id"]


def test_anti_rush_gate_blocks_incomplete_deep_creative_brief(tmp_path):
    dcd, pid = _make_dcd(tmp_path)
    brief = dcd.create_brief(pid, "InfoSec Morning Film", core_intent="Authentic workplace awareness")
    assert brief["mode"] == "DEEP_CREATIVE"

    d1 = dcd.add_direction(brief["id"], "Documentary Realism", "Slice-of-life commute", "Glass & steel morning", "Grounded", "2D+Blender")
    gate = dcd.evaluate_anti_rush_gate(brief["id"])
    assert gate["passed"] is False
    assert any("at least 3" in b for b in gate["blockers"])
    assert len(gate["missing_bibles"]) == len(REQUIRED_BIBLES)

    with pytest.raises(CreativeDirectionError):
        dcd.add_direction(brief["id"], "Duplicate Try", "Slice-of-life commute", "Glass & steel morning", "Grounded", "2D")

    d2 = dcd.add_direction(brief["id"], "Stylized Noir", "Shadowed threat metaphor", "High-contrast blue/amber", "Tense", "Krita+Blender")
    dcd.add_direction(brief["id"], "Graphic Motion", "Data-flow visual essay", "Minimalist isometric grid", "Crisp", "Three.js+FFmpeg")
    dcd.select_direction(brief["id"], d1["id"])
    for b in REQUIRED_BIBLES:
        dcd.update_bible(brief["id"], b, {"summary": f"{b} specification"})

    final_gate = dcd.evaluate_anti_rush_gate(brief["id"])
    assert final_gate["passed"] is True
    assert final_gate["selected_direction_id"] == d1["id"]
    assert d2["id"] != d1["id"]


def test_max_five_directions_enforced(tmp_path):
    dcd, pid = _make_dcd(tmp_path)
    brief = dcd.create_brief(pid, "Five Dir Cap")
    for i in range(5):
        dcd.add_direction(brief["id"], f"Dir {i}", f"Angle {i}", f"Motif {i}", f"Tone {i}", "2D")
    with pytest.raises(CreativeDirectionError):
        dcd.add_direction(brief["id"], "Dir 6", "Angle 6", "Motif 6", "Tone 6", "2D")
