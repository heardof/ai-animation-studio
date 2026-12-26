"""Unit tests for studio.character_asset_catalog (Phase 3 V2-0301..V2-0375)."""

from __future__ import annotations

import unittest

from studio.character_asset_catalog import (
    POLICY_AI_VIDEO,
    STANDARD_HUMANOID_BONES,
    AnimationClip,
    AssetMetadata,
    RigProfile,
    build_blender_import_plan,
    inspect_model_descriptor,
    match_asset_or_custom,
    score_rig_compatibility,
    search_and_rank_catalog,
)


class CharacterAssetCatalogTests(unittest.TestCase):
    def test_catalog_license_guard_and_ranking(self) -> None:
        with self.assertRaises(ValueError):
            AssetMetadata("bad", "Bad", "3d_character", "https://github.com/heardof/ai-animation-studio", "a", "unknown", False, "glb", "0" * 64, status="APPROVED")

        a1 = AssetMetadata("c1", "Office Worker", "rigged_character", "https://github.com/heardof/ai-animation-studio", "p", "CC0", True, "glb", "1" * 64, ("stylized", "office"), quality_score=0.9, price_usd=0.0)
        a2 = AssetMetadata("c2", "Office Guard", "rigged_character", "https://github.com/heardof/ai-animation-studio", "p", "CC-BY-NC", False, "fbx", "2" * 64, ("office",), quality_score=0.95)
        ranked = search_and_rank_catalog([a1, a2], category="rigged_character", keyword="office", require_commercial=True)
        self.assertEqual([x.asset_id for x in ranked], ["c1"])

    def test_model_inspector_and_blender_import_plan(self) -> None:
        a = AssetMetadata("c1", "Worker", "3d_character", "https://github.com/heardof/ai-animation-studio", "p", "CC0", True, "blend", "a" * 64)
        rep = inspect_model_descriptor(a, missing_textures=("tex.png",), has_embedded_scripts=True)
        self.assertFalse(rep["compatible"])
        self.assertTrue(rep["disable_autoexec"])
        self.assertFalse(rep["mutate_original_allowed"])
        self.assertEqual(rep["ai_video_generation"], POLICY_AI_VIDEO)

        plan = build_blender_import_plan(a, "tmp/copy.blend", decimate_ratio=0.5)
        self.assertIn("--disable-autoexec", plan["flags"])
        self.assertTrue(plan["preserve_original"])

    def test_rig_compatibility_and_matcher(self) -> None:
        r_src = RigProfile("mixamo", "T-pose", "hips", STANDARD_HUMANOID_BONES)
        r_tgt = RigProfile("rigify", "T-pose", "hips", STANDARD_HUMANOID_BONES[:-1])
        compat = score_rig_compatibility(r_src, r_tgt)
        self.assertTrue(compat["retarget_feasible"])
        self.assertTrue(compat["matching_pose"])

        _ = AnimationClip("an1", "Walk Cycle", 24.0, 1.2, True, ("walk",), "mixamo", "CC0", True)
        a1 = AssetMetadata("c1", "Office Worker", "rigged_character", "https://github.com/heardof/ai-animation-studio", "p", "CC0", True, "glb", "1" * 64, quality_score=0.85)
        hit = match_asset_or_custom([a1], category="rigged_character", keyword="worker")
        self.assertEqual(hit["decision"], "REUSE_CANDIDATE")
        self.assertFalse(hit["create_custom_modeling_task"])

        miss = match_asset_or_custom([a1], category="rigged_character", keyword="dragon")
        self.assertEqual(miss["decision"], "CUSTOM_MODELING_REQUIRED")
        self.assertTrue(miss["create_custom_modeling_task"])


if __name__ == "__main__":
    unittest.main()
