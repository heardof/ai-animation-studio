"""Unit tests for camera_blocking_planner (Chapter 28)."""
from __future__ import annotations

import unittest

from studio.camera_blocking_planner import (
    CameraBlockingError,
    audit_shot_blocking_plan,
    build_camera_setup_manifest,
    validate_axis_rule,
    validate_focal_length_and_framing,
)
from studio.scene_continuity import build_scene_graph


def _scene_graph():
    return build_scene_graph(
        "SC01",
        environment_type="indoor",
        bounds={"min_x": 0, "max_x": 20, "min_y": 0, "max_y": 15, "min_z": 0, "max_z": 5},
        entrances=["door"],
        exits=["exit"],
        circulation_paths=[],
        anchors=[{"id": "table", "x": 10.0, "y": 7.0, "z": 0.0}],
    )


class TestCameraBlockingPlanner(unittest.TestCase):
    def test_axis_rule_detects_unmotivated_flip_and_allows_motivated_or_bridge(self):
        shots = [
            {
                "shot_id": "SH01",
                "camera_pos": {"x": 10, "y": 2, "z": 1.6},
                "actor_positions": {"a": {"x": 8, "y": 7}, "b": {"x": 12, "y": 7}},
            },
            {
                "shot_id": "SH02",
                "camera_pos": {"x": 10, "y": 12, "z": 1.6},
                "actor_positions": {"a": {"x": 8, "y": 7}, "b": {"x": 12, "y": 7}},
            },
        ]
        f = validate_axis_rule(shots, ("a", "b"))
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["category"], "axis_violation")
        self.assertEqual(f[0]["shot_id"], "SH02")

        shots[1]["axis_crossing_motivation"] = "character turns into mirror"
        self.assertEqual(validate_axis_rule(shots, ("a", "b")), [])

    def test_framing_and_focal_length_checks(self):
        shots = [
            {"shot_id": "SH01", "shot_size": "MS", "focal_length_mm": 35},
            {"shot_id": "SH02", "shot_size": "MS", "focal_length_mm": 35},
            {"shot_id": "SH03", "shot_size": "MS", "focal_length_mm": 35},
            {"shot_id": "SH04", "shot_size": "BAD", "focal_length_mm": 400},
        ]
        findings = validate_focal_length_and_framing(shots, max_same_framing_run=3)
        cats = {x["category"] for x in findings}
        self.assertEqual(cats, {"monotonous_framing", "invalid_shot_size", "lens_out_of_range"})

    def test_camera_manifest_bounds_and_policy_guards(self):
        g = _scene_graph()
        with self.assertRaises(CameraBlockingError):
            build_camera_setup_manifest(
                g,
                [
                    {
                        "shot_id": "SH01",
                        "camera_pos": {"x": 99, "y": 2, "z": 1.6},
                        "target_pos": {"x": 10, "y": 7, "z": 1.2},
                    }
                ],
            )
        with self.assertRaises(CameraBlockingError):
            build_camera_setup_manifest(
                g,
                [
                    {
                        "shot_id": "SH01",
                        "camera_pos": {"x": 10, "y": 2, "z": 1.6},
                        "target_pos": {"x": 10, "y": 7, "z": 1.2},
                        "ai_video_allowed": True,
                    }
                ],
            )

    def test_unified_blocking_audit_passes_clean_plan(self):
        g = _scene_graph()
        shots = [
            {
                "shot_id": "SH01",
                "camera_pos": {"x": 10, "y": 2, "z": 1.6},
                "target_pos": {"x": 10, "y": 7, "z": 1.2},
                "shot_size": "WS",
                "focal_length_mm": 24,
                "frame_range": [1, 48],
                "actor_positions": {"a": {"x": 8, "y": 7}, "b": {"x": 12, "y": 7}},
            },
            {
                "shot_id": "SH02",
                "camera_pos": {"x": 12, "y": 3, "z": 1.6},
                "target_pos": {"x": 9, "y": 7, "z": 1.4},
                "shot_size": "MCU",
                "focal_length_mm": 50,
                "frame_range": [49, 96],
                "actor_positions": {"a": {"x": 8, "y": 7}, "b": {"x": 12, "y": 7}},
            },
        ]
        res = audit_shot_blocking_plan(g, shots, subject_pair=("a", "b"), dcc_target="blender")
        self.assertTrue(res["passed"])
        self.assertEqual(res["blocking_count"], 0)
        self.assertEqual(res["camera_manifest"]["camera_count"], 2)
        self.assertEqual(res["ai_video_generation"], "PROHIBITED")


if __name__ == "__main__":
    unittest.main()
