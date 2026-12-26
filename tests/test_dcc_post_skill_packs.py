"""Unit tests for studio.dcc_post_skill_packs (Chapter 29 V2-1808..1815, V2-1817..1825)."""

from __future__ import annotations

import unittest

from studio.dcc_post_skill_packs import (
    DEFAULT_TOOL_SKILL_PACKS,
    POLICY_AI_VIDEO,
    build_blender_batch_command,
    list_skill_packs,
    resolve_tool_access,
)


class DccPostSkillPacksTests(unittest.TestCase):
    def test_all_packs_enforce_policy_and_cover_target_tasks(self) -> None:
        covered = set()
        for pack in DEFAULT_TOOL_SKILL_PACKS:
            self.assertEqual(pack.ai_video_generation, POLICY_AI_VIDEO)
            self.assertGreaterEqual(len(pack.core_capabilities), 3)
            covered.update(pack.task_ids)
        expected = {f"V2-{n}" for n in range(1808, 1816)} | {f"V2-{n}" for n in range(1817, 1826)}
        self.assertTrue(expected.issubset(covered))

    def test_open_source_filter_and_license_gate(self) -> None:
        oss = list_skill_packs(only_open_source=True)
        oss_ids = {p.tool_id for p in oss}
        self.assertIn("blender", oss_ids)
        self.assertIn("natron", oss_ids)
        self.assertNotIn("nuke", oss_ids)

        blocked = resolve_tool_access("nuke", installed=True, paid_approved=False)
        self.assertFalse(blocked["allowed"])
        self.assertEqual(blocked["blocked_reason"], "paid_license_approval_required")

        ok_blender = resolve_tool_access("blender", installed=True, benchmark_verified=True)
        self.assertTrue(ok_blender["allowed"])
        self.assertEqual(ok_blender["skill_level"], "L3")

    def test_blender_batch_command(self) -> None:
        cmd = build_blender_batch_command(
            r"D:\360\Blender\blender.exe",
            "scene.blend",
            "setup.py",
            output_dir="renders/frame_#####",
            start_frame=1,
            end_frame=48,
        )
        self.assertIn("--background", cmd)
        self.assertIn("--render-anim", cmd)
        with self.assertRaises(ValueError):
            build_blender_batch_command("blender", "s.blend", "p.py", output_dir="out", start_frame=10, end_frame=2)


if __name__ == "__main__":
    unittest.main()
