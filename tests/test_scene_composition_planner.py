"""Unit tests for studio.scene_composition_planner (Chapter 28 offline core)."""

from __future__ import annotations

import unittest

from studio.scene_composition_planner import (
    POLICY_AI_VIDEO,
    CharacterRosterEntry,
    analyze_scene_semantics,
    assign_background_roles,
    audit_scene_composition,
    build_environment_plan,
    build_roster_plan,
    detect_character_repetition,
    plan_crowd_strategy,
    plan_shot_purpose_mix,
)


class SceneCompositionPlannerTests(unittest.TestCase):
    def test_morning_lobby_semantics_and_solo_override(self) -> None:
        lobby = analyze_scene_semantics("s01", "office lobby", "morning rush", "badge check in")
        self.assertEqual(lobby.expected_density, "busy")
        self.assertFalse(lobby.is_solo_justified)
        self.assertEqual(lobby.ai_video_generation, POLICY_AI_VIDEO)

        solo = analyze_scene_semantics(
            "s02",
            "private office",
            "midnight",
            "quiet reflection",
            solo_override=True,
            solo_reason="Script explicitly requires protagonist alone after hours.",
        )
        self.assertEqual(solo.expected_density, "quiet")
        self.assertTrue(solo.is_solo_justified)

        with self.assertRaises(ValueError):
            analyze_scene_semantics("s03", "office", "midnight", "alone", solo_override=True)

    def test_roster_visibility_and_repetition_detection(self) -> None:
        entries = assign_background_roles("s01", "lobby", count=5)
        self.assertEqual(len(entries), 7)  # 2 leads + 5 bg
        rep = detect_character_repetition(entries)
        self.assertTrue(rep["passed"])

        plan = build_roster_plan(
            "s01",
            entries,
            [("sh01", "establishing"), ("sh02", "medium"), ("sh03", "close_up")],
        )
        self.assertEqual(len(plan.shot_slices[0].visible_character_ids), 7)
        self.assertLess(len(plan.shot_slices[2].visible_character_ids), 7)
        self.assertIn("sh01", plan.appearance_log["lead_a"])

        dup_entries = [
            CharacterRosterEntry("c1", "background", "walk", "walking", "w1", "p1", "l1"),
            CharacterRosterEntry("c2", "passerby", "walk", "", "w1", "p1", "l1"),
        ]
        dup_rep = detect_character_repetition(dup_entries)
        self.assertFalse(dup_rep["passed"])
        self.assertIn("w1", dup_rep["duplicate_wardrobes"])
        self.assertIn("c2", dup_rep["aimless_background_ids"])

    def test_crowd_strategy_forbids_ai_video_and_silent_drops(self) -> None:
        ok = plan_crowd_strategy("2.5d", crowd_count=12, fallback_budget=6)
        self.assertEqual(ok["ai_video_generation"], POLICY_AI_VIDEO)
        self.assertTrue(ok["degraded"])
        self.assertEqual(ok["planned_count"], 6)
        self.assertTrue(ok["silent_drop_forbidden"])

        with self.assertRaises(ValueError):
            plan_crowd_strategy("text_to_video", crowd_count=5)

        with self.assertRaises(ValueError):
            plan_crowd_strategy("3d", crowd_count=10, fallback_budget=1, required_roles=("lead", "functional"))

    def test_environment_plan_audit_and_negative_controls(self) -> None:
        semantics = analyze_scene_semantics("s01", "office lobby", "morning", "commute")
        entries = assign_background_roles("s01", "lobby", count=4)
        roster = build_roster_plan("s01", entries, [("sh01", "establishing"), ("sh02", "medium"), ("sh03", "close_up")])
        env = build_environment_plan("s01", "lobby", overrides={"weather": "sunny"})
        self.assertEqual(env.bible_consistency["weather"], "sunny")
        mix = plan_shot_purpose_mix(["establishing", "medium", "close_up"])
        report = audit_scene_composition(semantics, roster, env, mix)
        self.assertTrue(report["passed"])
        self.assertEqual(report["ai_video_generation"], POLICY_AI_VIDEO)

        bad_mix = plan_shot_purpose_mix(["close_up", "close_up", "close_up"])
        self.assertFalse(bad_mix["passed"])
        bad_env = build_environment_plan("s01", "office", camera_angles=("front_only",), overrides={"left_extension": ""})
        bad_report = audit_scene_composition(semantics, roster, bad_env, bad_mix)
        self.assertFalse(bad_report["passed"])
        self.assertIn("missing_spatial_extension:left_extension", bad_report["findings"])
        self.assertIn("insufficient_multi_angle_references", bad_report["findings"])


if __name__ == "__main__":
    unittest.main()
