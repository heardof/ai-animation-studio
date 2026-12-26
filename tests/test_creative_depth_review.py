"""Unit tests for CreativeDepthReport, stress-test & intent guard (Chapter 30)."""
from __future__ import annotations

import unittest

from studio.creative_depth_review import (
    DEPTH_DIMENSIONS,
    CreativeDepthError,
    build_creative_depth_report,
    evaluate_complexity_fallback,
    run_adversarial_stress_test,
)


def _full_scores(score: float = 8.0):
    return [
        {"dimension": d, "score": score, "evidence_refs": [f"bible:{d}:v1"], "note": "checked"}
        for d in DEPTH_DIMENSIONS
    ]


class TestCreativeDepthReview(unittest.TestCase):
    def test_blocks_self_approval_and_missing_evidence(self):
        with self.assertRaises(CreativeDepthError):
            build_creative_depth_report(
                "crb_001", author_id="agent_a", reviewer_id="agent_a",
                perspective="creative_director", dimension_scores=_full_scores(),
            )
        bad_scores = _full_scores()
        bad_scores[0]["evidence_refs"] = []
        with self.assertRaises(CreativeDepthError):
            build_creative_depth_report(
                "crb_001", author_id="agent_a", reviewer_id="reviewer_b",
                perspective="screenwriter", dimension_scores=bad_scores,
            )

    def test_passing_and_floor_blocking_depth_report(self):
        ok = build_creative_depth_report(
            "crb_002", author_id="agent_a", reviewer_id="reviewer_b",
            perspective="animation_director", dimension_scores=_full_scores(8.0),
        )
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["average_score"], 8.0)

        scores = _full_scores(8.5)
        scores[-1]["score"] = 4.0
        fail = build_creative_depth_report(
            "crb_002", author_id="agent_a", reviewer_id="reviewer_b",
            perspective="audience", dimension_scores=scores,
        )
        self.assertFalse(fail["passed"])
        self.assertIn(scores[-1]["dimension"], fail["dimensions_below_floor"])

    def test_adversarial_stress_test_flags_shortcuts(self):
        res = run_adversarial_stress_test(
            {
                "scene_count": 1,
                "shot_count": 2,
                "visual_motif": "",
                "risk_flags": {"slideshow_risk": True, "duo_collapse_risk": True},
            }
        )
        self.assertFalse(res["passed"])
        tags = {f["tag"] for f in res["findings"]}
        self.assertIn("static_slideshow", tags)
        self.assertIn("crowd_collapse", tags)
        self.assertIn("insufficient_shot_coverage", tags)

        clean = run_adversarial_stress_test(
            {"scene_count": 3, "shot_count": 9, "visual_motif": "Blue glass reflection", "risk_flags": {}}
        )
        self.assertTrue(clean["passed"])

    def test_complexity_fallback_blocks_silent_downgrade(self):
        blocked = evaluate_complexity_fallback(
            original_elements=["key_characters", "environment_space", "sound_layers"],
            proposed_elements=["key_characters"],
        )
        self.assertFalse(blocked["allowed"])
        self.assertTrue(blocked["silent_downgrade_detected"])
        self.assertEqual(blocked["dropped_protected"], ["environment_space", "sound_layers"])

        approved = evaluate_complexity_fallback(
            original_elements=["key_characters", "environment_space"],
            proposed_elements=["key_characters"],
            alternative_route="2.5D layered parallax background in Krita+Blender",
            approved_by="director",
        )
        self.assertTrue(approved["allowed"])
        self.assertFalse(approved["silent_downgrade_detected"])


if __name__ == "__main__":
    unittest.main()
