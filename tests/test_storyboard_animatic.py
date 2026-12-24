"""Tests for Storyboard & Animatic minimal multi-shot pipeline."""
from __future__ import annotations

import pytest

from studio.core import Studio
from studio.storyboard_animatic import StoryboardAnimaticSystem, StoryboardError


def test_storyboard_animatic_timeline_and_readiness(tmp_path):
    studio = Studio(tmp_path / "studio")
    proj = studio.create_project("Animatic Demo")
    sys_sb = StoryboardAnimaticSystem(studio)
    sb = sys_sb.create_storyboard(proj["id"], "Seq 01 Morning Commute", fps=24)

    with pytest.raises(StoryboardError):
        sys_sb.build_animatic_cut_plan(sb["id"])

    p1 = sys_sb.add_panel(
        sb["id"], 72, "Establishing office tower",
        scene_code="SC01", framing="ESTABLISHING", camera_move="PAN_RIGHT",
        image_path="boards/sc01_p1.png",
    )
    p2 = sys_sb.add_panel(
        sb["id"], 48, "Employees badging in at turnstile",
        scene_code="SC01", framing="WIDE", camera_move="STATIC",
    )
    sys_sb.set_panel_status(p1["id"], "APPROVED")

    plan = sys_sb.build_animatic_cut_plan(sb["id"])
    assert plan["panel_count"] == 2
    assert plan["total_frames"] == 120
    assert plan["total_duration_seconds"] == 5.0
    assert plan["ready_for_ffmpeg_animatic"] is False
    assert plan["missing_image_panel_ids"] == [p2["id"]]
    assert plan["cuts"][1]["start_frame"] == 72
    assert plan["cuts"][1]["start_seconds"] == 3.0
