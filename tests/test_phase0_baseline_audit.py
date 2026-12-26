"""Unit tests for studio.phase0_baseline_audit (Phase 0 V2-0001..V2-0010)."""

from __future__ import annotations

import unittest
from pathlib import Path

from studio.phase0_baseline_audit import (
    POLICY_AI_VIDEO,
    TraceabilityEntry,
    render_adr_template,
    scan_repo_inventory,
    validate_module_boundaries,
    validate_public_id,
)


class Phase0BaselineAuditTests(unittest.TestCase):
    def test_scan_repo_inventory_real_workspace(self) -> None:
        root = Path(__file__).resolve().parent.parent
        inv = scan_repo_inventory(root)
        self.assertGreater(inv["studio_module_count"], 50)
        self.assertGreater(inv["unit_test_file_count"], 15)
        self.assertEqual(inv["ai_video_generation"], POLICY_AI_VIDEO)

    def test_public_id_adr_and_boundaries(self) -> None:
        self.assertTrue(validate_public_id("v2_phase0:audit_01"))
        self.assertFalse(validate_public_id("BAD ID!"))

        adr = render_adr_template("001", "Single Task Engine", "Avoid duplicate queues.", "Use task_engine.py.", ("Lower drift",))
        self.assertIn("# ADR-001: Single Task Engine", adr)
        self.assertIn("PROHIBITED", adr)

        bounds = validate_module_boundaries()
        self.assertEqual(bounds["task_queue_owner"], "studio/task_engine.py")
        self.assertEqual(bounds["db_migration_strategy"], "additive_backward_compatible_only")

    def test_traceability_validation(self) -> None:
        entry = TraceabilityEntry(
            requirement_id="V2-0001",
            module_name="phase0_baseline_audit",
            code_path="studio/phase0_baseline_audit.py",
            test_path="tests/test_phase0_baseline_audit.py",
            status="IMPLEMENTED",
            evidence_tier="INTEGRATION",
        )
        self.assertEqual(entry.status, "IMPLEMENTED")
        with self.assertRaises(ValueError):
            TraceabilityEntry("V2-X", "m", "c", "t", "INVALID", "MOCK")


if __name__ == "__main__":
    unittest.main()
