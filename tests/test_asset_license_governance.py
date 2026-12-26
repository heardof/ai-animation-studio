"""Unit tests for studio.asset_license_governance (Chapter 31)."""
from __future__ import annotations

import unittest

from studio.asset_license_governance import (
    DiscoveryCache,
    LicenseGovernanceError,
    check_audio_dcc_compatibility,
    check_license_scope,
    check_post_dcc_compatibility,
    check_purchase_or_credential_gate,
    classify_discovery_failure,
    evaluate_license_alerts,
    evaluate_license_rule,
)


class TestAssetLicenseGovernance(unittest.TestCase):
    def test_license_rules_and_scope_checks(self):
        self.assertTrue(evaluate_license_rule("CC0")["commercial"])
        self.assertFalse(evaluate_license_rule("CC-BY-NC")["commercial"])
        self.assertFalse(evaluate_license_rule("NONEXISTENT_LIC")["commercial"])

        blocked = check_license_scope(
            "CC-BY-ND",
            intended_use={"commercial": True, "modify": True, "territory": "VN", "media": "film"},
            grant_scope={"territories": ["US"], "media": ["web"], "expires_at": "2026-01-01"},
            current_date="2026-12-26",
        )
        self.assertFalse(blocked["allowed"])
        self.assertIn("modification_not_permitted", blocked["blockers"])
        self.assertIn("territory_not_covered:VN", blocked["blockers"])
        self.assertIn("media_not_covered:film", blocked["blockers"])
        self.assertIn("license_expired:2026-01-01", blocked["blockers"])

    def test_license_alerts_and_purchase_gate(self):
        alerts = evaluate_license_alerts(
            [
                {"asset_id": "a1", "takedown": True},
                {"asset_id": "a2", "previous_license": "CC0", "license_code": "CC-BY-NC"},
                {"asset_id": "a3", "expires_at": "2027-01-10"},
                {"asset_id": "a4", "expires_at": "2026-12-01"},
            ],
            current_date="2026-12-26",
            warn_within_days=30,
        )
        kinds = {a["alert"] for a in alerts}
        self.assertEqual(kinds, {"takedown", "license_changed", "expiring_soon", "expired"})

        gate = check_purchase_or_credential_gate(
            requires_payment=True, estimated_cost_usd=25.0, requires_account=True, has_credentials=False, quota_remaining=0
        )
        self.assertFalse(gate["allowed"])
        self.assertEqual(len(gate["blockers"]), 3)

    def test_post_and_audio_dcc_compatibility(self):
        self.assertTrue(check_post_dcc_compatibility("exr", "resolve")["compatible"])
        self.assertTrue(check_post_dcc_compatibility("nk", "nuke")["compatible"])
        self.assertTrue(check_post_dcc_compatibility("cv", "cavalry")["compatible"])
        self.assertFalse(check_post_dcc_compatibility("nk", "kdenlive")["compatible"])

        ok_audio = check_audio_dcc_compatibility("wav", "reaper", sample_rate_hz=48000, channels=2, license_code="CC0")
        self.assertTrue(ok_audio["compatible"])
        self.assertTrue(ok_audio["license_commercial_ok"])
        self.assertEqual(ok_audio["warnings"], [])

        warn_audio = check_audio_dcc_compatibility("wav", "audacity", sample_rate_hz=11025, channels=3, license_code="CC-BY-NC")
        self.assertFalse(warn_audio["license_commercial_ok"])
        self.assertEqual(len(warn_audio["warnings"]), 2)

    def test_cache_ttl_and_safe_failure_classification(self):
        cache = DiscoveryCache(ttl_seconds=60.0)
        cache.put("poly_haven", "Lobby Chair", [{"id": "1"}], now=100.0)
        self.assertEqual(len(cache.get("poly_haven", "lobby chair", now=120.0)), 1)
        self.assertIsNone(cache.get("poly_haven", "lobby chair", now=200.0))

        fail = cache.record_failure("sketchfab", "malicious_file", detail="traversal zip", now=210.0)
        self.assertTrue(fail["block_pipeline"])
        self.assertTrue(fail["quarantine"])
        self.assertEqual(cache.provider_status["sketchfab"]["status"], "DEGRADED")

        with self.assertRaises(LicenseGovernanceError):
            classify_discovery_failure("unknown_code")


if __name__ == "__main__":
    unittest.main()
