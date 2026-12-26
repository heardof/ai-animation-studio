"""Unit tests for studio.population_and_tool_matrix (Chapters 28 & 29)."""
from __future__ import annotations

import unittest

from studio.population_and_tool_matrix import (
    MatrixGovernanceError,
    audit_crowd_diversity_and_depth,
    build_four_perspective_composition_review,
    build_software_capability_manifest,
    evaluate_bootstrap_approval,
    validate_doc_index,
)


class TestPopulationAndToolMatrix(unittest.TestCase):
    def test_crowd_collapse_clones_and_solo_negative_control(self):
        collapsed = audit_crowd_diversity_and_depth({
            "scene_code": "SC01",
            "scene_mode": "public_crowd",
            "shot_size": "WS",
            "layers_present": ["midground"],
            "spatial_zones": ["left"],
            "background_characters": [
                {"role": "commuter", "appearance": "dark_coat", "behavior": "walk"},
                {"role": "commuter", "appearance": "dark_coat", "behavior": "walk"},
            ],
        })
        self.assertFalse(collapsed["passed"])
        codes = {f["code"] for f in collapsed["findings"]}
        self.assertEqual(codes, {"missing_depth_layers", "missing_lateral_zones", "crowd_collapsed", "clone_crowd_detected"})

        solo_ok = audit_crowd_diversity_and_depth({
            "scene_code": "SC02",
            "scene_mode": "solo_quiet",
            "shot_size": "MS",
            "layers_present": ["foreground", "midground", "background"],
            "spatial_zones": ["left", "right", "adjacent"],
            "background_characters": [],
        })
        self.assertTrue(solo_ok["passed"])

        rev = build_four_perspective_composition_review(solo_ok, reviewer_perspective="audience_simulated", notes="calm beat")
        self.assertEqual(rev["sample_type"], "simulated")
        self.assertTrue(rev["passed"])

    def test_software_capability_bootstrap_and_doc_index(self):
        with self.assertRaises(MatrixGovernanceError):
            build_software_capability_manifest("blender", platform="macos")

        cap = build_software_capability_manifest(
            "blender", version="5.3.1", platform="windows",
            installed=True, launchable=True, scriptable=True, renderable=True,
            import_export_formats=["glb", ".FBX"], advanced_features=["geometry_nodes"],
        )
        self.assertEqual(cap["import_export_formats"], ["fbx", "glb"])

        blocked = evaluate_bootstrap_approval("nuke", commercial_license=True, paid_plugin=True, requires_elevation=True)
        self.assertFalse(blocked["allowed"])
        self.assertTrue(blocked["requires_approval"])
        approved = evaluate_bootstrap_approval("nuke", commercial_license=True, approved_by="admin")
        self.assertTrue(approved["allowed"])

        docs = validate_doc_index([
            {"tool_name": "blender", "version": "5.3", "url": "https://docs.blender.org/manual/", "link_status": "ok"},
            {"tool_name": "legacy", "version": "1.0", "url": "https://example.com/old", "link_status": "404"},
        ])
        self.assertFalse(docs["passed"])
        self.assertEqual(docs["valid_count"], 1)
        self.assertEqual(docs["issue_count"], 1)


if __name__ == "__main__":
    unittest.main()
