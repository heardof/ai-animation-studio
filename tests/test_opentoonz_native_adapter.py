"""Unit tests for studio.opentoonz_native_adapter (Chapter 29 V2-1816)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from studio.opentoonz_native_adapter import (
    POLICY_AI_VIDEO,
    OpenToonzLevel,
    OpenToonzSceneSpec,
    OpenToonzXsheetCell,
    build_tcomposer_command,
    probe_opentoonz_install,
    save_and_reopen_tnz,
)


class OpenToonzNativeAdapterTests(unittest.TestCase):
    def test_tnz_save_and_reopen_round_trip(self) -> None:
        spec = OpenToonzSceneSpec(
            scene_name="sh01_lobby",
            width=1920,
            height=1080,
            fps=24.0,
            levels=(
                OpenToonzLevel("bg_lobby", "raster", "+extras/bg_lobby.png", 1),
                OpenToonzLevel("char_lead", "tlv", "+drawings/char_lead.tlv", 12),
            ),
            xsheet_columns={
                "BG": (OpenToonzXsheetCell(1, "bg_lobby", 1), OpenToonzXsheetCell(12, "bg_lobby", 1)),
                "LEAD": (OpenToonzXsheetCell(1, "char_lead", 1), OpenToonzXsheetCell(12, "char_lead", 12)),
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "sh01_lobby.tnz"
            report = save_and_reopen_tnz(spec, target)
            self.assertTrue(report["round_trip_ok"])
            self.assertEqual(report["level_count"], 2)
            self.assertEqual(report["column_count"], 2)
            self.assertEqual(report["frame_count"], 12)
            self.assertEqual(report["ai_video_generation"], POLICY_AI_VIDEO)

    def test_tcomposer_command_and_probe(self) -> None:
        cmd = build_tcomposer_command(
            r"D:\360\OpenToonz\tcomposer.exe",
            "scene.tnz",
            "out/frame..png",
            start_frame=1,
            end_frame=48,
            step=1,
        )
        self.assertEqual(cmd[0], r"D:\360\OpenToonz\tcomposer.exe")
        self.assertIn("-range", cmd)

        with self.assertRaises(ValueError):
            build_tcomposer_command("tcomposer", "s.tnz", "o.png", start_frame=10, end_frame=5)

        empty_probe = probe_opentoonz_install(["/nonexistent/opentoonz_path"])
        self.assertFalse(empty_probe["installed"])
        self.assertEqual(empty_probe["ai_video_generation"], POLICY_AI_VIDEO)


if __name__ == "__main__":
    unittest.main()
