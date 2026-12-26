import unittest

from studio.ch22_26_core import (
    AnimationPlan2D,
    CreativeIntent,
    ReferenceAsset,
    SafeProviderRegistry,
    ShotSpec,
    StyleTechniqueComposition,
    VoiceConsentRecord,
    analyze_shot_coverage,
    check_no_silent_ppt_downgrade,
    detect_template_overuse,
)
from studio.video_policy import PolicyViolationError


class TestCh22To26Core(unittest.TestCase):
    def test_ch22_anti_ppt_downgrade_and_template_check(self) -> None:
        intent = CreativeIntent(
            goal="department promo",
            audience="engineers",
            emotion="inspired",
            core_message="build together",
        )
        blocked = check_no_silent_ppt_downgrade(intent, "presentation_ppt")
        self.assertTrue(blocked["blocked"])
        ok = check_no_silent_ppt_downgrade(intent, "2d_hybrid")
        self.assertFalse(ok["blocked"])

        rep = detect_template_overuse(["Title slide", "Title slide", "Title slide", "Logo"])
        self.assertTrue(rep["overused"])

    def test_ch23_reference_and_2d_plan(self) -> None:
        ref = ReferenceAsset(
            reference_id="ref-1",
            asset_type="character",
            title="Hero Turnaround",
            source_url="https://example.org/ref",
            creator="artist",
            license_status="research_only",
            content_hash="abc123",
        )
        self.assertFalse(ref.deliverable_allowed)
        plan = AnimationPlan2D(
            plan_id="p1",
            shot_id="s1",
            mode="FRAME_BY_FRAME",
            fps=24,
            frame_start=1,
            frame_end=48,
            key_poses=(1, 12, 24, 36, 48),
        )
        self.assertEqual(plan.mode, "FRAME_BY_FRAME")

    def test_ch24_composition_validation(self) -> None:
        comp = StyleTechniqueComposition(
            style_id="cel_anime",
            technique_ids=("pose_to_pose", "toon_shading"),
            render_recipe_id="blender_cel_v1",
            render_engine="blender_eevee",
            blender_version="5.3.1",
        )
        self.assertTrue(comp.validate()["valid"])
        missing_ver = StyleTechniqueComposition(
            style_id="cel_anime",
            technique_ids=("toon_shading",),
            render_recipe_id="blender_cel_v1",
            render_engine="blender_eevee",
        )
        self.assertFalse(missing_ver.validate()["valid"])

    def test_ch25_coverage_and_axis_check(self) -> None:
        single = [
            ShotSpec("s1", "sc1", 0, "establish", "WIDE", "EYE", "STATIC", 72),
        ]
        self.assertFalse(analyze_shot_coverage(single)["valid"])
        self.assertTrue(analyze_shot_coverage(single, allow_single_shot=True)["valid"])

        shots = [
            ShotSpec("s1", "sc1", 0, "establish", "WIDE", "EYE", "STATIC", 48, screen_direction="L_TO_R"),
            ShotSpec("s2", "sc1", 1, "action", "CLOSE_UP", "LOW", "DOLLY_IN", 48, screen_direction="R_TO_L"),
        ]
        report = analyze_shot_coverage(shots)
        self.assertTrue(report["valid"])
        self.assertEqual(report["continuity_findings"][0]["issue_type"], "AXIS_180_FLIP")

    def test_ch26_provider_blocks_ai_video_and_voice_consent(self) -> None:
        reg = SafeProviderRegistry()
        reg.register("img-1", "image", "static-sdxl-local")
        with self.assertRaises(PolicyViolationError):
            reg.register("vid-1", "image", "sora-v2")
        with self.assertRaises(PolicyViolationError):
            reg.register("vid-2", "video_generation", "runway-gen-3")

        bad_clone = VoiceConsentRecord("v1", "Alice", False, True, False, "")
        with self.assertRaises(PermissionError):
            bad_clone.validate_for_production()
        good_clone = VoiceConsentRecord("v1", "Alice", True, True, True, "signed-consent-001")
        good_clone.validate_for_production()


if __name__ == "__main__":
    unittest.main()
