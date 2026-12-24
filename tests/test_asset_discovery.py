"""Unit tests for AssetDiscoveryProvider contract & requirement decomposer (Chapter 31)."""
from __future__ import annotations

import unittest

from studio.asset_discovery import (
    AssetDiscoveryError,
    DiscoveryCandidate,
    ProviderCapabilities,
    StubAssetDiscoveryProvider,
    decompose_asset_requirements,
    deduplicate_and_rank_candidates,
    expand_discovery_queries,
)


class TestAssetDiscovery(unittest.TestCase):
    def test_capabilities_reject_ai_video_flag(self):
        with self.assertRaises(AssetDiscoveryError):
            ProviderCapabilities(provider_id="bad", display_name="Bad", ai_video_allowed=True)

    def test_decompose_and_expand_queries(self):
        reqs = decompose_asset_requirements(
            {
                "characters": ["Office employee commuter"],
                "scenes": ["Morning office lobby"],
                "props": ["Security turnstile"],
                "sfx": ["Morning footsteps"],
            }
        )
        kinds = [r.asset_kind for r in reqs]
        self.assertIn("character", kinds)
        self.assertIn("scene", kinds)
        self.assertIn("hdri", kinds)
        self.assertIn("prop", kinds)
        self.assertIn("sfx", kinds)

        lobby_req = next(r for r in reqs if r.asset_kind == "scene")
        queries = expand_discovery_queries(lobby_req, max_queries=5)
        self.assertEqual(len(queries), 5)
        self.assertEqual(queries[0], "Morning office lobby")
        self.assertTrue(any("办公" in q or "大堂" in q or "workspace" in q for q in queries))

    def test_ai_video_and_http_rejected(self):
        with self.assertRaises(AssetDiscoveryError):
            DiscoveryCandidate(
                provider_id="openverse",
                external_id="1",
                title="Sora reference clip",
                asset_kind="reference_image",
                source_url="https://github.com/heardof/ai-animation-studio",
            )
        with self.assertRaises(AssetDiscoveryError):
            DiscoveryCandidate(
                provider_id="poly_haven",
                external_id="2",
                title="Lobby HDRI",
                asset_kind="hdri",
                source_url="http://github.com/heardof/ai-animation-studio",
            )

    def test_stub_provider_search_and_download_guard(self):
        url = "https://github.com/heardof/ai-animation-studio"
        item = DiscoveryCandidate(
            provider_id="poly_haven",
            external_id="ph_01",
            title="Office Desk Chair",
            asset_kind="prop",
            source_url=url,
            author="ArtistA",
            license_name="CC0",
            commercial_use_allowed=True,
            formats=("glTF", "GLB"),
        )
        prov = StubAssetDiscoveryProvider(
            ProviderCapabilities("poly_haven", "Poly Haven", supports_download=False),
            [item],
        )
        self.assertEqual(prov.health_check()["network_accessed"], False)
        self.assertEqual(len(prov.search("chair", {"asset_kind": "prop"})), 1)
        self.assertEqual(prov.get_license("ph_01")["license_name"], "CC0")
        with self.assertRaises(AssetDiscoveryError):
            prov.download("ph_01")
        with self.assertRaises(AssetDiscoveryError):
            prov.download("ph_01", {"approved_by": "director"})

    def test_deduplicate_and_rank_prefers_free_commercial_verified(self):
        url_a = "https://github.com/heardof/ai-animation-studio/a"
        url_b = "https://github.com/heardof/ai-animation-studio/b"
        url_c = "https://github.com/heardof/ai-animation-studio/c"
        cands = [
            DiscoveryCandidate("sketchfab", "1", "Lobby Chair", "prop", url_a, "ArtistX", "CC-BY-NC", False, False, ("FBX",)),
            DiscoveryCandidate("poly_haven", "2", "Lobby Chair", "prop", url_b, "ArtistY", "CC0", True, False, ("glTF",), url_b),
            DiscoveryCandidate("ambientcg", "3", "Lobby Chair", "prop", url_c, "ArtistY", "CC0", True, False, ("glTF",)),
        ]
        res = deduplicate_and_rank_candidates(cands, require_commercial=True, preferred_formats=("glTF",))
        self.assertEqual(res["input_count"], 3)
        self.assertEqual(res["unique_count"], 2)
        self.assertEqual(res["duplicate_count"], 1)
        self.assertEqual(res["ranked"][0]["external_id"], "2")
        self.assertGreater(res["ranked"][0]["score"], res["ranked"][1]["score"])


if __name__ == "__main__":
    unittest.main()
