"""Unit tests for studio.tool_interchange_router (Chapter 29)."""
from __future__ import annotations

import unittest

from studio.tool_interchange_router import (
    InterchangeRouterError,
    build_timeline_exchange_report,
    get_interchange_profile,
    list_reproducible_route_benchmarks,
    route_production_tool,
    validate_cross_software_handoff,
)


class TestToolInterchangeRouter(unittest.TestCase):
    def test_interchange_profiles_and_timeline_loss_report(self):
        usd = get_interchange_profile("openusd")
        self.assertEqual(usd["schema_version"], "1.0")
        self.assertIn(".usd", usd["extensions"])
        with self.assertRaises(InterchangeRouterError):
            get_interchange_profile("unknown_fmt")

        edl_rep = build_timeline_exchange_report("otio", "edl", ["cuts", "markers", "nested_stacks"])
        self.assertFalse(edl_rep["lossless"])
        self.assertEqual(edl_rep["preserved_features"], ["cuts"])
        self.assertEqual(edl_rep["lost_features"], ["markers", "nested_stacks"])

        otio_rep = build_timeline_exchange_report("aaf", "otio", ["cuts", "markers", "audio_tracks"])
        self.assertTrue(otio_rep["lossless"])

    def test_cross_software_handoff_validation(self):
        ok = validate_cross_software_handoff({
            "source_color_space": "acescg",
            "target_color_space": "acescg",
            "source_fps": 24,
            "target_fps": 24,
            "start_timecode": "01:00:00:00",
            "audio_sample_rate_hz": 48000,
            "file_path": "renders/sc01/sh01.exr",
            "provenance_id": "prov_001",
        })
        self.assertTrue(ok["valid"])

        bad = validate_cross_software_handoff({
            "source_color_space": "acescg",
            "target_color_space": "rec709",
            "source_fps": 24,
            "target_fps": 30,
            "start_timecode": "bad_tc",
            "audio_sample_rate_hz": 11025,
            "file_path": "renders/../secret.exr",
            "provenance_id": "",
        })
        self.assertFalse(bad["valid"])
        self.assertGreaterEqual(len(bad["blockers"]), 5)

    def test_smart_tool_router_and_three_benchmarks(self):
        r2d = route_production_tool(
            creative_goal="Hand-drawn commuter short",
            shot_needs=["hand_drawn_2d", "ink_paint"],
            available_tools={
                "krita": {"installed": True},
                "opentoonz": {"installed": False},
                "ffmpeg": {"installed": True},
            },
        )
        self.assertEqual(r2d["recommended_route"], "pro_2d_animation")
        self.assertEqual(r2d["selected_stack"], ["krita", "ffmpeg"])
        self.assertEqual(r2d["missing_tools"], ["opentoonz"])

        r3d = route_production_tool(
            creative_goal="Interactive web turntable",
            shot_needs=["webgpu", "realtime_web"],
            available_tools={"blender": {"installed": True}, "ffmpeg": {"installed": True}},
        )
        self.assertEqual(r3d["recommended_route"], "web_3d_realtime")

        routes = list_reproducible_route_benchmarks()
        self.assertEqual(len(routes), 3)
        self.assertTrue(all(r["ai_video_generation"] == "PROHIBITED" for r in routes))


if __name__ == "__main__":
    unittest.main()
