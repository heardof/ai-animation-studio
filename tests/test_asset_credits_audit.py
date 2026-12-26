"""Unit tests for studio.asset_credits_audit (Chapter 31)."""
from __future__ import annotations

import unittest

from studio.asset_credits_audit import (
    assert_production_delivery_clearance,
    audit_download_policy_compliance,
    build_asset_credits_manifest,
    build_provider_terms_review_log,
)


class TestAssetCreditsAudit(unittest.TestCase):
    def test_credits_manifest_and_delivery_clearance(self):
        manifest = build_asset_credits_manifest(
            snapshots=[
                {
                    "external_id": "ok_chair",
                    "title": "CC0 Chair",
                    "source_url": "https://github.com/heardof/ai-animation-studio",
                    "author": "ArtistA",
                    "license_name": "CC0",
                    "attribution_text": "",
                    "grant_scope": {"territories": ["WORLDWIDE"]},
                    "snapshot_sha256": "a" * 64,
                },
                {
                    "external_id": "bad_tex",
                    "title": "Unknown Texture",
                    "source_url": "https://github.com/heardof/ai-animation-studio",
                    "author": "Unknown",
                    "license_name": "UNKNOWN",
                    "attribution_text": "",
                    "grant_scope": {},
                    "snapshot_sha256": "b" * 64,
                },
            ],
            derivations=[
                {"parent_asset_id": "ok_chair", "derived_asset_id": "ok_chair_cel", "operation": "style_adapt"}
            ],
        )
        self.assertEqual(manifest["entry_count"], 2)
        self.assertEqual(len(manifest["entries"][0]["derived_children"]), 1)

        clearance = assert_production_delivery_clearance(
            manifest["entries"],
            intended_use={"commercial": True, "modify": True, "client_delivery": True, "territory": "VN"},
            current_date="2026-12-26",
        )
        self.assertFalse(clearance["passed"])
        self.assertEqual(clearance["cleared_ids"], ["ok_chair"])
        self.assertEqual(clearance["blocked"][0]["asset_id"], "bad_tex")

    def test_download_policy_and_provider_terms_log(self):
        res = audit_download_policy_compliance([
            {"event_id": "e1", "filename": "chair.glb", "source_url": "https://github.com/heardof/ai-animation-studio"},
            {"event_id": "e2", "filename": "model.safetensors", "source_url": "https://github.com/heardof/ai-animation-studio"},
            {"event_id": "e3", "filename": "clip.mp4", "source_url": "https://runway.example", "ai_video_allowed": True},
        ])
        self.assertFalse(res["passed"])
        codes = {v["code"] for v in res["violations"]}
        self.assertIn("unapproved_model_weight:.safetensors", codes)
        self.assertIn("ai_video_policy_bypass", codes)
        self.assertIn("prohibited_token:runway", codes)

        log = build_provider_terms_review_log(
            [
                {"provider_id": "poly_haven", "terms_version": "2026.1", "last_reviewed_at": "2026-12-01"},
                {"provider_id": "sketchfab", "terms_version": "2025.2", "last_reviewed_at": "2026-01-01"},
                {"provider_id": "new_src", "terms_version": "draft", "last_reviewed_at": ""},
            ],
            current_date="2026-12-26",
            max_age_days=90,
        )
        self.assertEqual(log["stale_providers"], ["sketchfab", "new_src"])


if __name__ == "__main__":
    unittest.main()
