"""Tests for Online Asset Intelligence (Chapter 31, V2-1852..V2-1891)."""
from __future__ import annotations

import pytest

from studio.core import Studio
from studio.online_assets import OnlineAssetError, OnlineAssetIntelligence


def _make_oai(tmp_path):
    studio = Studio(tmp_path / "studio")
    proj = studio.create_project("Online Asset Governance")
    return OnlineAssetIntelligence(studio), proj["id"]


def test_full_safe_import_lifecycle_and_paid_approval_gate(tmp_path):
    oai, pid = _make_oai(tmp_path)
    cand = oai.register_candidate(
        pid, "adobe_stock", "https://stock.adobe.com/example/123", "Office Lobby HDRI", "hdri",
        author="StudioX", license_name="Standard Commercial", commercial_use_allowed=True,
        paid_or_quota=True, estimated_cost="$9.99",
    )
    assert cand["approval_status"] == "PENDING_USER_APPROVAL"

    with pytest.raises(OnlineAssetError):
        oai.approve_download(cand["id"], "user")

    licensed = oai.verify_license(cand["id"], require_commercial=True)
    assert licensed["stage"] == "LICENSE_CHECKED"

    with pytest.raises(OnlineAssetError):
        oai.record_quarantine_scan(cand["id"], clean=True, sha256="abc", scanner="clamav")

    approved = oai.approve_download(cand["id"], "director")
    assert approved["stage"] == "APPROVAL_GRANTED"

    scanned = oai.record_quarantine_scan(cand["id"], clean=True, sha256="abc123", scanner="clamav")
    assert scanned["stage"] == "QUARANTINED_AND_SCANNED"

    verified = oai.record_temp_import_verification(cand["id"], reopen_ok=True, report={"blender_reopen": "ok"})
    assert verified["stage"] == "TEMP_IMPORT_VERIFIED"
    assert verified["classification"] == "APPROVED_PRODUCTION_ASSET"


def test_non_commercial_asset_rejected_when_commercial_required(tmp_path):
    oai, pid = _make_oai(tmp_path)
    cand = oai.register_candidate(
        pid, "sketchfab", "https://sketchfab.com/3d-models/sample", "NC Chair", "3d_model",
        author="ArtistY", license_name="CC-BY-NC", commercial_use_allowed=False,
    )
    res = oai.verify_license(cand["id"], require_commercial=True)
    assert res["stage"] == "REJECTED"
    assert res["classification"] == "RESTRICTED_OR_REJECTED"


def test_ai_video_and_http_urls_rejected(tmp_path):
    oai, pid = _make_oai(tmp_path)
    with pytest.raises(OnlineAssetError):
        oai.register_candidate(pid, "poly_haven", "http://example.com/x", "Insecure", "hdri")
    with pytest.raises(OnlineAssetError):
        oai.register_candidate(pid, "openverse", "https://example.com/sora-clip", "Sora clip", "video")
