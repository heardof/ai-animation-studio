"""Offline end-to-end acceptance suite integrating V2.0.0 core modules (Phase 13 / Ch 22-26).

NOTE: This verifies the deterministic offline workflow contracts and hard safety guards.
It does NOT claim live external API calls, commercial TTS audio, real human audience tests,
or manual OpenToonz GUI roundtrips.
"""
from __future__ import annotations

import unittest

from studio.agent_orchestration import (
    AgentSpec,
    DagNode,
    MemoryRecord,
    ProjectMemoryStore,
    assert_role_isolation,
    schedule_dag,
)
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
from studio.stage_gates_and_workbench import (
    build_workbench_snapshot,
    evaluate_stage_gate,
)
from studio.video_policy import PolicyViolationError
from studio.voice_director_core import (
    DialogueLine,
    VoiceBibleEntry,
    check_voice_consistency,
    generate_audition_plan,
)


class TestV2OfflineE2EAcceptance(unittest.TestCase):
    def test_full_offline_pipeline_and_hard_policies(self) -> None:
        # 1. Brief & anti-PPT check (Ch 22)
        intent = CreativeIntent(
            goal="30s department promo",
            audience="engineers_and_stakeholders",
            emotion="curious_then_inspired",
            core_message="From concept to verified animated frames",
        )
        self.assertTrue(check_no_silent_ppt_downgrade(intent, "presentation_ppt")["blocked"])
        self.assertFalse(check_no_silent_ppt_downgrade(intent, "2d_hybrid")["blocked"])
        self.assertFalse(
            detect_template_overuse(
                [
                    "Establishing skyline at dawn",
                    "Over-the-shoulder desk sketch reveal",
                    "Close-up pencil transition into 3D wireframe",
                    "Final team wide shot with warm backlight",
                ]
            )["overused"]
        )

        # 2. Universal Reference & 2D Plan (Ch 23)
        approved_ref = ReferenceAsset(
            reference_id="ref-env-01",
            asset_type="environment",
            title="Modern Studio Atrium",
            source_url="asset://local/atrium",
            creator="in_house",
            license_status="approved",
            content_hash="sha256:env01",
        )
        self.assertTrue(approved_ref.deliverable_allowed)
        plan_2d = AnimationPlan2D(
            plan_id="plan-s1",
            shot_id="s1",
            mode="HYBRID",
            fps=24,
            frame_start=1,
            frame_end=72,
            key_poses=(1, 18, 36, 54, 72),
        )
        self.assertEqual(plan_2d.mode, "HYBRID")

        # 3. 3-axis Style / Technique / Render composition (Ch 24)
        comp = StyleTechniqueComposition(
            style_id="cel_anime_modern",
            technique_ids=("pose_to_pose", "2d_hybrid_fx"),
            render_recipe_id="blender_cel_v1",
            render_engine="blender_eevee",
            blender_version="5.3.1",
        )
        self.assertTrue(comp.validate()["valid"])

        # 4. Multi-shot breakdown & continuity (Ch 25)
        shots = [
            ShotSpec("s1", "sc1", 0, "establish", "WIDE", "EYE", "DOLLY_IN", 72, screen_direction="L_TO_R"),
            ShotSpec("s2", "sc1", 1, "action", "MEDIUM", "THREE_QUARTER", "TRACK", 72, screen_direction="L_TO_R"),
            ShotSpec("s3", "sc1", 2, "reaction", "CLOSE_UP", "LOW", "STATIC", 48, screen_direction="L_TO_R"),
        ]
        cov = analyze_shot_coverage(shots)
        self.assertTrue(cov["valid"])
        self.assertEqual(cov["continuity_findings"], [])

        # 5. Provider policy & Voice Director consistency (Ch 26)
        reg = SafeProviderRegistry()
        reg.register("llm-main", "llm", "local-llm")
        reg.register("img-main", "image", "static-image-local")
        with self.assertRaises(PolicyViolationError):
            reg.register("vid-blocked", "image", "kling-v2")

        auditions = generate_audition_plan("narrator", "从概念到成片，每一帧都经得起检验。")
        self.assertEqual(len(auditions), 3)
        consent = VoiceConsentRecord("voice_n1", "Studio Narrator", True, False, True, "release-001")
        entry = VoiceBibleEntry("narrator", "voice_n1", "warm_natural", "zh-CN", (0.9, 1.1), consent, "sha256:v01")
        entry.validate()
        lines = [
            DialogueLine("d1", "s1", "narrator", "故事从一个想法开始。", "warm", 2.0, 0.0),
            DialogueLine("d2", "s3", "narrator", "现在，它动起来了。", "inspired", 1.8, 6.0),
        ]
        self.assertTrue(
            check_voice_consistency({"narrator": entry}, lines, assigned_voices={"d1": "voice_n1", "d2": "voice_n1"})[
                "consistent"
            ]
        )

        # 6. Agent DAG, Memory & Stage Gates -> Workbench (Phase 8-10)
        creator = AgentSpec("director", "creator", ("plan",))
        reviewer = AgentSpec("qa", "reviewer", ("review",))
        assert_role_isolation(creator, reviewer)
        waves = schedule_dag(
            [
                DagNode("t_brief", "director"),
                DagNode("t_script", "director", ("t_brief",)),
                DagNode("t_review", "qa", ("t_script",)),
            ]
        )
        self.assertEqual(waves, [["t_brief"], ["t_script"], ["t_review"]])
        mem = ProjectMemoryStore()
        mem.put(MemoryRecord("style_bible", "style", 1, "cel_anime_modern@v1", "approved_brief", approved=True, locked=True))
        with self.assertRaises(PermissionError):
            mem.delete("style_bible")

        final_gate = evaluate_stage_gate(
            "final_master_gate",
            score=0.91,
            provided_inputs=("master_video", "ffprobe_report", "credits_and_licenses", "provenance_bundle"),
        )
        self.assertTrue(final_gate.passed)
        snap = build_workbench_snapshot(
            "proj-v2-e2e-offline",
            stage_evaluations={"final_master_gate": final_gate},
            locked_items=("s1",),
        )
        self.assertEqual(snap.to_dict()["panel_count"], 20)
        self.assertFalse(snap.to_dict()["ai_video_enabled"])


if __name__ == "__main__":
    unittest.main()
