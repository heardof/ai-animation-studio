"""Unit tests for Scene Graph, multi-camera continuity & targeted rework (Chapter 28)."""
from __future__ import annotations

import unittest

from studio.scene_continuity import (
    SceneContinuityError,
    audit_multicam_continuity,
    build_scene_graph,
    build_targeted_rework_tasks,
)


def _office_graph():
    return build_scene_graph(
        "SC01",
        environment_type="indoor",
        bounds={"min_x": 0, "max_x": 20, "min_y": 0, "max_y": 15, "min_z": 0, "max_z": 5},
        entrances=["main_gate"],
        exits=["elevator_bank"],
        circulation_paths=[
            {"from": "main_gate", "to": "turnstile_01", "flow_type": "pedestrian"},
            {"from": "turnstile_01", "to": "elevator_bank", "flow_type": "pedestrian"},
        ],
        anchors=[
            {"id": "turnstile_01", "kind": "architecture", "zone": "lobby", "x": 5.0, "y": 4.0, "z": 0.0},
            {"id": "reception_desk", "kind": "furniture_fixed", "zone": "lobby", "x": 10.0, "y": 6.0, "z": 0.0},
        ],
    )


class TestSceneContinuity(unittest.TestCase):
    def test_scene_graph_rejects_out_of_bounds_and_unknown_path_node(self):
        with self.assertRaises(SceneContinuityError):
            build_scene_graph(
                "SC02", environment_type="indoor",
                bounds={"min_x": 0, "max_x": 10, "min_y": 0, "max_y": 10},
                entrances=["e1"], exits=["x1"], circulation_paths=[],
                anchors=[{"id": "a1", "x": 15.0, "y": 2.0}],
            )
        with self.assertRaises(SceneContinuityError):
            build_scene_graph(
                "SC02", environment_type="indoor",
                bounds={"min_x": 0, "max_x": 10, "min_y": 0, "max_y": 10},
                entrances=["e1"], exits=["x1"],
                circulation_paths=[{"from": "e1", "to": "ghost_node"}],
                anchors=[],
            )

    def test_multicam_audit_detects_missing_layer_drift_and_flow_jump(self):
        graph = _office_graph()
        shots = [
            {
                "shot_id": "SH01",
                "frame_range": [1, 48],
                "layers_present": ["foreground", "midground", "background"],
                "observed_anchors": {
                    "turnstile_01": {"x": 5.0, "y": 4.0, "z": 0.0},
                    "reception_desk": {"x": 10.0, "y": 6.0, "z": 0.0},
                },
                "actor_positions": {"emp_01": {"x": 2.0, "y": 4.0, "z": 0.0}},
            },
            {
                "shot_id": "SH02",
                "frame_range": [49, 96],
                "layers_present": ["midground"],
                "observed_anchors": {"turnstile_01": {"x": 6.2, "y": 4.0, "z": 0.0}},
                "actor_positions": {"emp_01": {"x": 12.0, "y": 4.0, "z": 0.0}},
            },
        ]
        report = audit_multicam_continuity(graph, shots, drift_tolerance=0.25, flow_jump_tolerance=2.5)
        self.assertFalse(report["passed"])
        cats = {f["category"] for f in report["findings"]}
        self.assertEqual(cats, {"layer_missing", "anchor_drift", "anchor_missing", "flow_discontinuity"})

        tasks = build_targeted_rework_tasks(report)
        self.assertEqual(len(tasks), len(report["findings"]))
        self.assertTrue(all(t["full_scene_rebuild"] is False for t in tasks))
        self.assertTrue(all(t["shot_id"] == "SH02" for t in tasks))

    def test_clean_multicam_passes(self):
        graph = _office_graph()
        shots = [
            {
                "shot_id": "SH01",
                "frame_range": [1, 24],
                "layers_present": ["foreground", "midground", "background"],
                "observed_anchors": {
                    "turnstile_01": {"x": 5.05, "y": 4.0, "z": 0.0},
                    "reception_desk": {"x": 10.0, "y": 6.0, "z": 0.0},
                },
                "actor_positions": {"emp_01": {"x": 4.0, "y": 4.0, "z": 0.0}},
            },
            {
                "shot_id": "SH02",
                "frame_range": [25, 48],
                "layers_present": ["foreground", "midground", "background"],
                "observed_anchors": {
                    "turnstile_01": {"x": 5.0, "y": 4.0, "z": 0.0},
                    "reception_desk": {"x": 10.05, "y": 6.0, "z": 0.0},
                },
                "actor_positions": {"emp_01": {"x": 5.2, "y": 4.0, "z": 0.0}},
            },
        ]
        report = audit_multicam_continuity(graph, shots)
        self.assertTrue(report["passed"])
        self.assertEqual(build_targeted_rework_tasks(report), [])


if __name__ == "__main__":
    unittest.main()
