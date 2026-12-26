"""Unit tests for studio.asset_provenance_workflow (Chapter 31)."""
from __future__ import annotations

import unittest

from studio.asset_provenance_workflow import (
    AssetCandidateMetadata,
    ProvenanceWorkflowError,
    advance_temp_import_stage,
    create_provenance_snapshot,
    evaluate_spot_check_benchmark,
    record_derived_transformation,
    score_and_rank_candidates,
)


class TestAssetProvenanceWorkflow(unittest.TestCase):
    def test_metadata_snapshot_and_multifactor_ranking(self):
        cand = AssetCandidateMetadata(
            provider_id="poly_haven",
            external_id="desk_01",
            title="Oak Office Desk",
            source_url="https://github.com/heardof/ai-animation-studio",
            author="ArtistA",
            license_name="CC0",
            formats=("glTF", "blend"),
        )
        snap = create_provenance_snapshot(
            cand,
            attribution_text="No attribution required (CC0)",
            intended_use="SC01 lobby prop",
            grant_scope={"commercial": True, "territory": "WORLDWIDE"},
            captured_at="2026-12-26T09:50:00Z",
        )
        self.assertEqual(len(snap["snapshot_sha256"]), 64)

        ranked = score_and_rank_candidates([
            {
                "external_id": "a",
                "title": "Low Fit",
                "factors": {
                    "visual_relevance": 4, "quality": 5, "format_fit": 5,
                    "style_fit": 4, "editability": 5, "cost_efficiency": 10, "compatibility": 5,
                },
            },
            {
                "external_id": "b",
                "title": "High Fit",
                "factors": {
                    "visual_relevance": 9, "quality": 9, "format_fit": 10,
                    "style_fit": 8, "editability": 9, "cost_efficiency": 8, "compatibility": 10,
                },
            },
        ])
        self.assertEqual(ranked[0]["external_id"], "b")
        self.assertGreater(ranked[0]["score"], ranked[1]["score"])

    def test_temp_import_derivation_and_spot_check_benchmark(self):
        with self.assertRaises(ProvenanceWorkflowError):
            advance_temp_import_stage("TEMP_IMPORTED", "REGISTERED", asset_id="a1", evidence_note="skip")
        s1 = advance_temp_import_stage("TEMP_IMPORTED", "PREVIEWED", asset_id="a1")
        s2 = advance_temp_import_stage(s1["current_stage"], "SAVED", asset_id="a1")
        s3 = advance_temp_import_stage(s2["current_stage"], "REOPENED", asset_id="a1")
        s4 = advance_temp_import_stage(s3["current_stage"], "REGISTERED", asset_id="a1", evidence_note="reopened OK")
        self.assertEqual(s4["current_stage"], "REGISTERED")

        deriv = record_derived_transformation(
            parent_asset_id="a1",
            parent_snapshot_sha256="a" * 64,
            derived_asset_id="a1_toon",
            operation="style_adapt",
            tool_used="blender",
            parameters={"shader": "cel_3band"},
        )
        self.assertEqual(deriv["operation"], "style_adapt")

        ok_bench = evaluate_spot_check_benchmark(
            [{"source_accurate": True, "license_accurate": True}] * 20
        )
        self.assertTrue(ok_bench["passed"])

        bad_bench = evaluate_spot_check_benchmark(
            [{"source_accurate": True, "license_accurate": True}, {"source_accurate": False, "license_accurate": False}]
        )
        self.assertFalse(bad_bench["passed"])


if __name__ == "__main__":
    unittest.main()
