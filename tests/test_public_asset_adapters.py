"""Offline unit tests for studio.public_asset_adapters."""
from __future__ import annotations

import unittest

from studio.asset_discovery import AssetDiscoveryError
from studio.public_asset_adapters import (
    AmbientCGProvider,
    OpenverseProvider,
    PolyHavenProvider,
    RateLimiter,
    create_default_public_providers,
    filter_candidates_by_license,
    is_license_allowed,
    validate_public_url,
)


class PublicAssetAdaptersTests(unittest.TestCase):
    def test_validate_public_url_enforces_https_and_allowlist(self) -> None:
        valid = "https://api.polyhaven.com/assets"
        self.assertEqual(validate_public_url(valid), valid)
        with self.assertRaises(AssetDiscoveryError):
            validate_public_url(valid.replace("https:", "http:", 1))
        with self.assertRaises(AssetDiscoveryError):
            validate_public_url(
                "https://ambientcg.com/api/v2/full_json",
                allowed_hosts=frozenset({"api.polyhaven.com"}),
            )

    def test_license_evaluation_and_commercial_filter(self) -> None:
        self.assertEqual(is_license_allowed("CC0-1.0"), (True, False, "CC0-1.0"))
        self.assertEqual(is_license_allowed("CC BY 4.0"), (True, True, "CC BY 4.0"))
        self.assertEqual(
            is_license_allowed("CC BY-NC 4.0", require_commercial=True)[0],
            False,
        )
        self.assertEqual(
            is_license_allowed("CC BY 4.0", require_commercial=True, allow_attribution=False)[0],
            False,
        )

    def test_rate_limiter_blocks_burst_over_quota(self) -> None:
        now_box = [100.0]
        limiter = RateLimiter(2, clock=lambda: now_box[0])
        limiter.acquire()
        limiter.acquire()
        with self.assertRaises(AssetDiscoveryError):
            limiter.acquire()
        now_box[0] += 61.0
        self.assertEqual(limiter.remaining(), 2)
        limiter.acquire()
        self.assertEqual(limiter.remaining(), 1)

    def test_poly_haven_search_and_ai_video_policy_block(self) -> None:
        seen_urls: list[str] = []

        def fake_transport(url: str, headers: dict[str, str], timeout: float) -> dict:
            seen_urls.append(url)
            return {
                "office_lobby": {
                    "name": "Office Lobby HDRI",
                    "type": 0,
                    "tags": ["interior", "daylight"],
                    "authors": {"Artist A": "photo"},
                },
                "forest_night": {
                    "name": "Forest Night",
                    "type": 0,
                    "tags": ["nature"],
                },
            }

        provider = PolyHavenProvider(transport=fake_transport)
        results = provider.search("office", {"asset_kind": "hdri"})
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].external_id, "office_lobby")
        self.assertEqual(results[0].license_name, "CC0-1.0")
        self.assertTrue(results[0].commercial_use_allowed)
        self.assertIn("t=hdris", seen_urls[0])

        with self.assertRaises(AssetDiscoveryError):
            provider.search("sora text_to_video prompt")

        with self.assertRaises(AssetDiscoveryError):
            provider.download("office_lobby")

    def test_ambientcg_search_maps_kinds(self) -> None:
        def fake_transport(url: str, headers: dict[str, str], timeout: float) -> dict:
            return {
                "foundAssets": [
                    {
                        "assetId": "Wood049",
                        "displayName": "Oak Wood 049",
                        "dataType": "Material",
                        "previewImage": {"512-PNG": "https://ambientcg.com/"},
                    }
                ]
            }

        provider = AmbientCGProvider(transport=fake_transport)
        results = provider.search("wood", {"limit": 5})
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].asset_kind, "texture")
        self.assertEqual(results[0].license_name, "CC0-1.0")
        self.assertTrue(results[0].source_url.startswith("https://ambientcg.com/"))

    def test_openverse_caps_pagination_and_filters_nc(self) -> None:
        seen_urls: list[str] = []

        def fake_transport(url: str, headers: dict[str, str], timeout: float) -> dict:
            seen_urls.append(url)
            return {
                "results": [
                    {
                        "id": "img_cc0",
                        "title": "City Street",
                        "foreign_landing_url": "https://polyhaven.com/",
                        "license": "cc0",
                        "license_version": "1.0",
                        "creator": "Alice",
                        "filetype": "jpg",
                    },
                    {
                        "id": "img_nc",
                        "title": "Restricted Photo",
                        "foreign_landing_url": "https://polyhaven.com/",
                        "license": "by-nc",
                        "license_version": "4.0",
                    },
                ]
            }

        provider = OpenverseProvider(transport=fake_transport)
        results = provider.search("city", {"page": 99, "page_size": 200, "require_commercial": True})
        self.assertIn("page=12", seen_urls[0])
        self.assertIn("page_size=20", seen_urls[0])
        self.assertIn("license_type=commercial", seen_urls[0])
        self.assertEqual([r.external_id for r in results], ["img_cc0"])

        filtered = filter_candidates_by_license(results, require_commercial=True)
        self.assertEqual(len(filtered), 1)

    def test_factory_returns_zero_key_providers(self) -> None:
        providers = create_default_public_providers()
        self.assertEqual(sorted(providers.keys()), ["ambientcg", "openverse", "poly_haven"])
        for prov in providers.values():
            hc = prov.health_check()
            self.assertFalse(hc["requires_auth"])
            self.assertFalse(hc["ai_video_allowed"])


if __name__ == "__main__":
    unittest.main()
