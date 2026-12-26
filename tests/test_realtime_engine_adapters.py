"""Unit tests for studio.realtime_engine_adapters (Chapter 29 V2-1793..V2-1807)."""

from __future__ import annotations

import unittest

from studio.realtime_engine_adapters import (
    POLICY_AI_VIDEO,
    EngineProjectSpec,
    build_engine_render_plan,
    evaluate_engine_readiness,
)


class RealtimeEngineAdaptersTests(unittest.TestCase):
    def test_all_four_engines_build_deterministic_plans(self) -> None:
        configs = [
            ("babylonjs", "7.40.0", "WebGPU", "png"),
            ("unreal", "5.5", "Lumen/MRQ", "exr"),
            ("unity", "6000.0", "HDRP", "exr"),
            ("godot", "4.4", "Forward+", "png"),
        ]
        for eng, ver, pipe, fmt in configs:
            spec = EngineProjectSpec(eng, ver, f"{eng}_bench", pipe, 1920, 1080, 24.0, 12, fmt)
            plan = build_engine_render_plan(spec)
            self.assertEqual(plan["engine"], eng)
            self.assertEqual(plan["ai_video_generation"], POLICY_AI_VIDEO)
            self.assertFalse(plan["screen_recording_allowed"])
            self.assertEqual(plan["frame_count"], 12)
            self.assertTrue(str(plan["last_frame"]).endswith(f"_00011.{fmt}"))

    def test_rejects_screen_recording_format(self) -> None:
        with self.assertRaises(ValueError):
            EngineProjectSpec("godot", "4.4", "bad", "Forward+", 1280, 720, 24.0, 5, "mp4")

    def test_evidence_based_skill_level_gating(self) -> None:
        self.assertEqual(evaluate_engine_readiness("unreal", installed=False, license_approved=False)["skill_level"], "L0")
        self.assertEqual(evaluate_engine_readiness("unreal", installed=True, license_approved=False)["skill_level"], "L1")
        self.assertEqual(evaluate_engine_readiness("godot", installed=True, license_approved=True, benchmark_passed=False)["skill_level"], "L2")
        self.assertEqual(evaluate_engine_readiness("godot", installed=True, license_approved=True, benchmark_passed=True)["skill_level"], "L3")


if __name__ == "__main__":
    unittest.main()
