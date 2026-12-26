"""Unit tests for v2_ch28_31_pipeline (offline Ch 28/30/31 bridge & CLI)."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from studio.creative_depth_review import DEPTH_DIMENSIONS
from studio.v2_ch28_31_pipeline import (
    PipelineBridgeError,
    ensure_ai_video_prohibited,
    main,
    run_asset_discovery_dry_run,
    run_creative_depth_pipeline,
    run_scene_continuity_pipeline,
)


def _sample_scene_spec():
    return {
        "scene_code": "SC01",
        "environment_type": "indoor",
        "bounds": {"min_x": 0, "max_x": 20, "min_y": 0, "max_y": 15, "min_z": 0, "max_z": 5},
        "entrances": ["main_gate"],
        "exits": ["elevator_bank"],
        "circulation_paths": [
            {"from": "main_gate", "to": "turnstile_01", "flow_type": "pedestrian"},
            {"from": "turnstile_01", "to": "elevator_bank", "flow_type": "pedestrian"},
        ],
        "anchors": [
            {"id": "turnstile_01", "kind": "architecture", "zone": "lobby", "x": 5.0, "y": 4.0, "z": 0.0},
            {"id": "reception_desk", "kind": "furniture_fixed", "zone": "lobby", "x": 10.0, "y": 6.0, "z": 0.0},
        ],
    }


def _sample_scores(score: float = 8.0):
    return [
        {"dimension": d, "score": score, "evidence_refs": [f"bible:{d}:v1"], "note": "ok"}
        for d in DEPTH_DIMENSIONS
    ]


class TestV2Ch2831Pipeline(unittest.TestCase):
    def test_ai_video_policy_blocks_disallowed_tokens_and_flags(self):
        with self.assertRaises(PipelineBridgeError):
            ensure_ai_video_prohibited({"ai_video_generation": "ALLOWED"})
        with self.assertRaises(PipelineBridgeError):
            ensure_ai_video_prohibited({"provider": "runway_gen3"})
        with self.assertRaises(PipelineBridgeError):
            ensure_ai_video_prohibited({"text_to_video": True})
        ok = ensure_ai_video_prohibited({"ai_video_generation": "PROHIBITED", "tool": "krita"})
        self.assertTrue(ok["policy_ok"])

    def test_scene_continuity_pipeline_generates_idempotent_rework_payloads(self):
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
        res1 = run_scene_continuity_pipeline(
            _sample_scene_spec(), shots, project_code="PRJ_ALPHA", flow_jump_tolerance=2.5
        )
        res2 = run_scene_continuity_pipeline(
            _sample_scene_spec(), shots, project_code="PRJ_ALPHA", flow_jump_tolerance=2.5
        )
        self.assertFalse(res1["passed"])
        self.assertEqual(res1["full_scene_rebuild_count"], 0)
        self.assertEqual(res1["rework_task_count"], res1["finding_count"])
        keys1 = [t["task_key"] for t in res1["engine_task_payloads"]]
        keys2 = [t["task_key"] for t in res2["engine_task_payloads"]]
        self.assertEqual(keys1, keys2)
        self.assertTrue(all(k.startswith("rwk_SC01_SH02_") for k in keys1))

    def test_creative_depth_pipeline_pass_and_blocked(self):
        ok = run_creative_depth_pipeline(
            {
                "brief_id": "crb_100",
                "author_id": "writer_a",
                "reviewer_id": "director_b",
                "perspective": "creative_director",
                "dimension_scores": _sample_scores(8.2),
                "direction_spec": {
                    "scene_count": 3,
                    "shot_count": 10,
                    "visual_motif": "Rain reflection on glass",
                    "risk_flags": {},
                },
            }
        )
        self.assertEqual(ok["gate_status"], "PASS")
        self.assertEqual(ok["blockers"], [])

        blocked = run_creative_depth_pipeline(
            {
                "brief_id": "crb_101",
                "author_id": "writer_a",
                "reviewer_id": "director_b",
                "perspective": "creative_director",
                "dimension_scores": _sample_scores(8.2),
                "direction_spec": {
                    "scene_count": 1,
                    "shot_count": 2,
                    "visual_motif": "",
                    "risk_flags": {"slideshow_risk": True},
                },
                "complexity_fallback": {
                    "original_elements": ["key_characters", "environment_space"],
                    "proposed_elements": ["key_characters"],
                },
            }
        )
        self.assertEqual(blocked["gate_status"], "BLOCKED")
        self.assertIn("adversarial_stress_test_failed", blocked["blockers"])
        self.assertIn("silent_complexity_downgrade_blocked", blocked["blockers"])

    def test_asset_discovery_dry_run_and_cli_entry_points(self):
        payload = {
            "spec": {
                "characters": ["Commuter"],
                "scenes": ["Morning office lobby"],
                "props": ["Office desk chair"],
            },
            "preferred_formats": ["glTF"],
            "use_stub_provider": True,
            "candidate_records": [
                {
                    "provider_id": "poly_haven",
                    "external_id": "ph_01",
                    "title": "Office Desk Chair",
                    "asset_kind": "prop",
                    "source_url": "https://github.com/heardof/ai-animation-studio",
                    "author": "ArtistA",
                    "license_name": "CC0",
                    "commercial_use_allowed": True,
                    "formats": ["glTF"],
                }
            ],
        }
        res = run_asset_discovery_dry_run(
            payload["spec"],
            preferred_formats=payload["preferred_formats"],
            candidate_records=payload["candidate_records"],
            use_stub_provider=True,
        )
        self.assertFalse(res["network_accessed"])
        self.assertGreaterEqual(res["requirement_count"], 3)
        self.assertEqual(res["ranked_candidates"]["unique_count"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            in_file = Path(tmp) / "in.json"
            out_file = Path(tmp) / "out.json"
            in_file.write_text(json.dumps(payload), encoding="utf-8")
            rc = main(["asset-discovery-dry-run", "--input", str(in_file), "--output", str(out_file)])
            self.assertEqual(rc, 0)
            out_data = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertEqual(out_data["pipeline"], "ch31_asset_discovery_dry_run")
            self.assertEqual(out_data["ai_video_generation"], "PROHIBITED")


if __name__ == "__main__":
    unittest.main()
