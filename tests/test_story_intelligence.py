"""Unit tests for studio.story_intelligence (Phase 1 V2-0101..V2-0132)."""

from __future__ import annotations

import unittest

from studio.story_intelligence import (
    POLICY_AI_VIDEO,
    CharacterArc,
    CreativeBriefV2,
    DialogueLine,
    ScriptDraft,
    ScriptScene,
    StoryConcept,
    analyze_script_change_impact,
    approve_script_revision,
    estimate_dialogue_duration_s,
    evaluate_script_feasibility,
    find_missing_brief_confirmations,
)


class StoryIntelligenceTests(unittest.TestCase):
    def test_brief_missing_confirmation_and_concept(self) -> None:
        sparse = CreativeBriefV2("b1", 1, "Security Morning")
        missing = find_missing_brief_confirmations(sparse)
        self.assertIn("audience_tags", missing)
        self.assertIn("target_duration_s", missing)

        concept = StoryConcept(
            "c1",
            "An employee spots a tailgater during the morning badge rush.",
            "everyday vigilance",
            "politeness vs security",
            "reach meeting on time",
            "social awkwardness",
            "visual badge-light motif",
            "three_act",
            60.0,
            "medium",
            "needs busy lobby crowd",
        )
        self.assertEqual(concept.status, "CANDIDATE")

    def test_feasibility_impact_and_immutable_approval(self) -> None:
        brief = CreativeBriefV2(
            "b2",
            1,
            "Security Morning",
            audience_tags=("office_staff",),
            genre="workplace_short",
            theme="security",
            target_duration_s=30.0,
            platform="internal_web",
            max_scenes=3,
            max_characters=5,
        )
        s1 = ScriptScene(
            "sc01",
            "lobby",
            "enter building",
            "badge gate beep",
            15.0,
            ("lead_a", "guard"),
            (DialogueLine("lead_a", "Morning!"), DialogueLine("guard", "Badge please.")),
        )
        s2 = ScriptScene("sc02", "office", "start work", "tailgater alert", 12.0, ("lead_a", "lead_b"))
        draft = ScriptDraft(
            "scr1",
            1,
            "Security Morning",
            "three_act",
            True,
            True,
            True,
            (CharacterArc("lead_a", "safe entry", "responsibility", "hesitation", "speaks up"),),
            (s1, s2),
        )
        feas = evaluate_script_feasibility(brief, draft)
        self.assertTrue(feas["passed"])
        self.assertEqual(feas["ai_video_generation"], POLICY_AI_VIDEO)
        self.assertGreater(estimate_dialogue_duration_s(s1.dialogues), 0)

        draft_v2 = ScriptDraft(
            "scr1",
            2,
            "Security Morning",
            "three_act",
            True,
            True,
            True,
            draft.character_arcs,
            (s1, ScriptScene("sc02", "corridor", "report", "alert", 14.0, ("lead_a", "guard"))),
        )
        impact = analyze_script_change_impact(draft, draft_v2)
        self.assertEqual(impact["changed_scene_ids"], ("sc02",))
        self.assertTrue(impact["requires_reapproval"])

        approved = approve_script_revision(draft_v2, "director_user")
        self.assertEqual(len(approved.sha256), 64)
        self.assertEqual(approved.scene_count, 2)


if __name__ == "__main__":
    unittest.main()
