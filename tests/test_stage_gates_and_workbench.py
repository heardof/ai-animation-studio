import unittest

from studio.stage_gates_and_workbench import (
    DEFAULT_STAGE_GATES,
    STAGE_GATE_IDS,
    WORKBENCH_PANELS,
    GateFinding,
    build_workbench_snapshot,
    evaluate_stage_gate,
)
from studio.video_policy import PolicyViolationError


class TestStageGatesAndWorkbench(unittest.TestCase):
    def test_all_ten_stage_gates_defined(self) -> None:
        self.assertEqual(len(STAGE_GATE_IDS), 10)
        for gate_id in STAGE_GATE_IDS:
            self.assertIn(gate_id, DEFAULT_STAGE_GATES)
            spec = DEFAULT_STAGE_GATES[gate_id]
            self.assertTrue(spec.required_inputs)
            self.assertTrue(spec.reviewer_roles)
            self.assertGreater(spec.min_score, 0.0)

    def test_gate_evaluation_severity_and_blocking(self) -> None:
        res_pass = evaluate_stage_gate(
            "brief_gate",
            score=0.9,
            provided_inputs=("creative_brief", "audience_profile", "constraints"),
            findings=[
                GateFinding(code="STYLE_HINT", severity="SUGGESTION", message="Consider richer color contrast"),
                GateFinding(code="MINOR_NOTE", severity="WARNING", message="Short deadline buffer"),
            ],
        )
        self.assertTrue(res_pass.passed)
        self.assertEqual(res_pass.decision, "APPROVED")
        self.assertEqual(len(res_pass.warnings), 1)
        self.assertEqual(len(res_pass.suggestions), 1)

        res_block = evaluate_stage_gate(
            "asset_license_gate",
            score=0.85,
            provided_inputs=("asset_manifest",),
        )
        self.assertFalse(res_block.passed)
        self.assertEqual(res_block.decision, "BLOCKED")
        codes = {b.code for b in res_block.blockers}
        self.assertIn("MISSING_REQUIRED_INPUT", codes)
        self.assertIn("SCORE_BELOW_THRESHOLD", codes)

    def test_ai_video_rejected_in_gate(self) -> None:
        with self.assertRaises(PolicyViolationError):
            evaluate_stage_gate(
                "animation_gate",
                score=0.95,
                provided_inputs=("exposure_sheet", "key_poses", "pose_audit_report"),
                requested_capability="image_to_video",
            )

    def test_workbench_snapshot_covers_all_20_panels(self) -> None:
        gate = evaluate_stage_gate(
            "final_master_gate",
            score=0.92,
            provided_inputs=("master_video", "ffprobe_report", "credits_and_licenses", "provenance_bundle"),
        )
        snap = build_workbench_snapshot(
            "proj-demo",
            stage_evaluations={"final_master_gate": gate},
            locked_items=("shot-001",),
        )
        data = snap.to_dict()
        self.assertEqual(data["panel_count"], 20)
        self.assertEqual(len(WORKBENCH_PANELS), 20)
        self.assertFalse(data["ai_video_enabled"])
        self.assertIn("final_master_gate", data["panels"]["review_center"]["data"]["gates"])
        self.assertEqual(data["panels"]["control_actions"]["data"]["locked_items"], ["shot-001"])


if __name__ == "__main__":
    unittest.main()
