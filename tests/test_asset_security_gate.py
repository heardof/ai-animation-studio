"""Unit tests for studio.asset_security_gate (Chapter 31)."""
from __future__ import annotations

import stat
import tempfile
import unittest
import zipfile
from pathlib import Path

from studio.asset_security_gate import (
    AssetSecurityError,
    build_candidate_comparison_board,
    build_sourcing_decision_report,
    check_dcc_format_compatibility,
    preview_download_request,
    scan_archive_safety,
    transition_asset_status,
)


class TestAssetSecurityGate(unittest.TestCase):
    def test_comparison_board_and_lifecycle_transitions(self):
        board = build_candidate_comparison_board([
            {"external_id": "1", "provider_id": "sketchfab", "title": "First Unverified", "commercial_use_allowed": False, "license_verified": False, "score": 95},
            {"external_id": "2", "provider_id": "poly_haven", "title": "Verified CC0 Chair", "commercial_use_allowed": True, "license_verified": True, "license_name": "CC0", "cost_usd": 0.0, "score": 82},
        ])
        self.assertFalse(board["blind_first_pick_used"])
        self.assertEqual(board["recommended_id"], "2")

        with self.assertRaises(AssetSecurityError):
            transition_asset_status("PRODUCTION_CANDIDATE", "APPROVED_PRODUCTION_ASSET", reason="ok", approved_by="dir", license_verified=False)
        res = transition_asset_status("PRODUCTION_CANDIDATE", "APPROVED_PRODUCTION_ASSET", reason="CC0 verified", approved_by="director", license_verified=True)
        self.assertEqual(res["current_state"], "APPROVED_PRODUCTION_ASSET")

    def test_sourcing_decision_report_and_download_preview(self):
        reuse = build_sourcing_decision_report("Chair", {"commercial_use_allowed": True, "license_verified": True, "cost_usd": 0.0, "score": 80})
        self.assertEqual(reuse["decision"], "REUSE")
        buy = build_sourcing_decision_report("Rig", {"commercial_use_allowed": True, "license_verified": True, "cost_usd": 49.0, "score": 85}, custom_create_hours=10, hourly_rate_usd=50)
        self.assertEqual(buy["decision"], "LICENSE_OR_BUY")
        create = build_sourcing_decision_report("Hero", None, custom_create_hours=6, hourly_rate_usd=50)
        self.assertEqual(create["decision"], "CREATE_ORIGINAL")

        blocked = preview_download_request(
            {"source_url": "https://github.com/heardof/ai-animation-studio", "title": "Chair", "license_verified": True},
            target_dir="assets/../escape",
            allowed_domains=["polyhaven.com"],
            estimated_cost_usd=10.0,
        )
        self.assertFalse(blocked["allowed"])
        self.assertIn("target_dir_path_traversal", blocked["blockers"])
        self.assertIn("paid_download_requires_approver", blocked["blockers"])
        self.assertIn("domain_not_allowlisted:github.com", blocked["blockers"])

    def test_archive_safety_scanner_detects_traversal_symlink_and_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            clean_zip = Path(tmp) / "clean.zip"
            with zipfile.ZipFile(clean_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("chair/model.gltf", "{}")
            clean_res = scan_archive_safety(clean_zip)
            self.assertTrue(clean_res["safe"])
            self.assertEqual(len(clean_res["sha256"]), 64)

            bad_zip = Path(tmp) / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("../evil.txt", "boom")
                zf.writestr("scripts/run.ps1", "Write-Host hi")
                sym = zipfile.ZipInfo("link_to_etc")
                sym.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(sym, "/etc/passwd")
            bad_res = scan_archive_safety(bad_zip)
            self.assertFalse(bad_res["safe"])
            codes = {f["code"] for f in bad_res["findings"]}
            self.assertEqual(codes, {"path_traversal", "dangerous_extension", "symlink_entry"})

    def test_dcc_format_compatibility_3d_and_2d(self):
        self.assertTrue(check_dcc_format_compatibility(".glb", "blender")["compatible"])
        self.assertTrue(check_dcc_format_compatibility("gltf", "threejs")["compatible"])
        self.assertFalse(check_dcc_format_compatibility("blend", "threejs")["compatible"])
        self.assertTrue(check_dcc_format_compatibility("ora", "krita")["compatible"])
        self.assertTrue(check_dcc_format_compatibility("tlv", "opentoonz")["compatible"])
        self.assertTrue(check_dcc_format_compatibility("clip", "clip_studio_paint")["compatible"])
        with self.assertRaises(AssetSecurityError):
            check_dcc_format_compatibility("png", "unknown_dcc")


if __name__ == "__main__":
    unittest.main()
