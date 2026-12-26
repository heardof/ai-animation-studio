"""Unit tests for studio.expert_review_engine (Phase 2 V2-0201..V2-0250)."""

from __future__ import annotations

import unittest

from studio.expert_review_engine import (
    POLICY_AI_VIDEO,
    AudienceEvaluation,
    AudienceProfile,
    ReviewFinding,
    Reviewer,
    ReviewerOpinion,
    ReviewPanel,
    ReviewRubric,
    ReviewRubricDimension,
    ReviewSession,
    aggregate_review_session,
    check_anti_echo,
    compare_ab_audience,
    detect_reviewer_drift,
)


class ExpertReviewEngineTests(unittest.TestCase):
    def test_creator_isolation_and_anti_echo(self) -> None:
        r1 = Reviewer("rev_story", "story_structure")
        with self.assertRaises(ValueError):
            ReviewPanel("p1", "rev_story", (r1,))

        op = ReviewerOpinion(
            "rev_story",
            "story_structure",
            {"story": 8.0, "pacing": 7.0},
            ("Scene 1 sets clear conflict.",),
            (),
            "hash1",
            "m1",
            "v2.0",
        )
        self.assertFalse(check_anti_echo({"story": 8.0, "pacing": 7.0}, op))
        self.assertTrue(check_anti_echo({"story": 9.5, "pacing": 5.0}, op))

    def test_blocker_masks_nothing_and_escalation(self) -> None:
        panel = ReviewPanel("p1", "writer_agent", (Reviewer("r1", "story"), Reviewer("r2", "animation")))
        rubric = ReviewRubric(
            "rub1",
            (ReviewRubricDimension("story", "Story", 1.0, 6.0), ReviewRubricDimension("pacing", "Pacing", 1.0, 6.0)),
            min_average_score=7.0,
        )
        blocker = ReviewFinding("f1", "story", "BLOCKER", "sc02", "Fix broken causal link", is_hard_blocker=True)
        op1 = ReviewerOpinion("r1", "story", {"story": 9.0, "pacing": 9.0}, ("High craft overall",), (blocker,), "h1", "m1", "v1")
        op2 = ReviewerOpinion("r2", "animation", {"story": 8.5, "pacing": 8.5}, ("Good visual staging",), (), "h1", "m2", "v1", is_minority_view=True)

        session = ReviewSession("s1", panel, rubric, round_number=3, input_hash="h1", opinions=(op1, op2), max_auto_rounds=3)
        agg = aggregate_review_session(session, prev_average=7.5)
        self.assertFalse(agg["passed"])
        self.assertTrue(agg["escalate_to_user"])
        self.assertEqual(agg["hard_blocker_count"], 1)
        self.assertEqual(agg["minority_reviewer_ids"], ("r2",))
        self.assertEqual(agg["ai_video_generation"], POLICY_AI_VIDEO)

    def test_audience_separation_and_calibration(self) -> None:
        _ = AudienceProfile("a1", "Office Staff", "25-39", ("security", "shorts"), "workplace", "casual")
        with self.assertRaises(ValueError):
            AudienceEvaluation("a1", "script", "REAL", 0, 8.0, 8.0, 8.0, ("bad fake sample",), "v1")

        sim_a = AudienceEvaluation("a1", "script", "SIMULATED", 0, 7.0, 7.0, 7.0, ("clear hook",), "v1")
        sim_b = AudienceEvaluation("a1", "script", "SIMULATED", 0, 8.5, 8.0, 8.5, ("tighter ending",), "v2")
        cmp = compare_ab_audience(sim_a, sim_b)
        self.assertEqual(cmp["winner"], "B")
        self.assertEqual(cmp["data_mode"], "SIMULATED")

        self.assertTrue(detect_reviewer_drift([7.0, 7.5, 8.0])["stable"])
        self.assertFalse(detect_reviewer_drift([5.0, 8.0])["stable"])


if __name__ == "__main__":
    unittest.main()
