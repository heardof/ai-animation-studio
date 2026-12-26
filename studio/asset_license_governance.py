"""Offline license rules, scope checker, post/audio DCC compatibility, cache & failure recovery (Chapter 31).

Covers:
- V2-1869: Search cache, query history, provider status, failure log, and incremental recheck window.
- V2-1876: Post/compositing compatibility (Resolve/Fusion/Nuke/AE/Cavalry/Kdenlive).
- V2-1877: Audio tool compatibility & spec validation (REAPER/Ardour/Audacity).
- V2-1880: Canonical license rule matrix (CC0/BY/BY-SA/BY-NC/BY-ND/PD/COMMERCIAL/EDITORIAL/UNKNOWN).
- V2-1881: Grant scope checker (territory, expiry, media, commercial, derivative, redistribution, client delivery).
- V2-1882: License change, takedown, revocation, and expiry alert evaluator.
- V2-1883: Paid / account / API credential / quota / purchase approval gate.
- V2-1885: Safe failure classification & recovery policy (no_network, no_credentials, rate_limited, 404, interrupted, malicious_file).

Pure stdlib, offline-safe, zero external credentials. Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any, Mapping, Sequence


POST_DCC_FORMATS: dict[str, frozenset[str]] = {
    "resolve": frozenset({"exr", "png", "tif", "tiff", "jpg", "mov", "mp4", "mkv", "drp", "drt", "otf", "ttf", "wav", "cube"}),
    "fusion": frozenset({"exr", "png", "tif", "tiff", "dpx", "comp", "setting", "fbx", "abc", "usd", "otf", "ttf"}),
    "nuke": frozenset({"exr", "dpx", "png", "tif", "tiff", "nk", "gizmo", "abc", "fbx", "usd", "obj"}),
    "after_effects": frozenset({"aep", "mogrt", "ffx", "psd", "ai", "png", "exr", "mov", "mp4", "otf", "ttf", "wav"}),
    "cavalry": frozenset({"cv", "svg", "png", "jpg", "mov", "mp4", "otf", "ttf", "json"}),
    "kdenlive": frozenset({"kdenlive", "mlt", "png", "jpg", "svg", "mp4", "mov", "mkv", "webm", "wav", "flac", "otf", "ttf"}),
}

AUDIO_DCC_FORMATS: dict[str, frozenset[str]] = {
    "reaper": frozenset({"wav", "flac", "aiff", "mp3", "ogg", "mid", "rpp"}),
    "ardour": frozenset({"wav", "flac", "aiff", "ogg", "mid", "ardour"}),
    "audacity": frozenset({"wav", "flac", "aiff", "mp3", "ogg", "aup3"}),
}

LICENSE_RULES: dict[str, dict[str, Any]] = {
    "CC0": {"commercial": True, "modify": True, "redistribute": True, "attribution": False, "share_alike": False, "client_delivery": True},
    "PUBLIC_DOMAIN": {"commercial": True, "modify": True, "redistribute": True, "attribution": False, "share_alike": False, "client_delivery": True},
    "CC-BY": {"commercial": True, "modify": True, "redistribute": True, "attribution": True, "share_alike": False, "client_delivery": True},
    "CC-BY-SA": {"commercial": True, "modify": True, "redistribute": True, "attribution": True, "share_alike": True, "client_delivery": True},
    "CC-BY-NC": {"commercial": False, "modify": True, "redistribute": True, "attribution": True, "share_alike": False, "client_delivery": False},
    "CC-BY-ND": {"commercial": True, "modify": False, "redistribute": True, "attribution": True, "share_alike": False, "client_delivery": True},
    "COMMERCIAL": {"commercial": True, "modify": True, "redistribute": False, "attribution": False, "share_alike": False, "client_delivery": True},
    "EDITORIAL": {"commercial": False, "modify": False, "redistribute": False, "attribution": True, "share_alike": False, "client_delivery": False},
    "UNKNOWN": {"commercial": False, "modify": False, "redistribute": False, "attribution": True, "share_alike": False, "client_delivery": False},
}

FAILURE_POLICIES: dict[str, dict[str, Any]] = {
    "no_network": {"retryable": True, "fallback": "use_local_cache_or_offline_assets", "quarantine": False, "block_pipeline": False},
    "no_credentials": {"retryable": False, "fallback": "skip_provider_and_record_blocker", "quarantine": False, "block_pipeline": False},
    "rate_limited": {"retryable": True, "fallback": "exponential_backoff_or_next_provider", "quarantine": False, "block_pipeline": False},
    "not_found": {"retryable": False, "fallback": "mark_link_expired_and_requery", "quarantine": False, "block_pipeline": False},
    "interrupted": {"retryable": True, "fallback": "resume_or_clean_temp_partial_file", "quarantine": True, "block_pipeline": False},
    "malicious_file": {"retryable": False, "fallback": "quarantine_reject_and_alert_security", "quarantine": True, "block_pipeline": True},
}


class LicenseGovernanceError(ValueError):
    """Raised on invalid license, audio/post compatibility, or approval gate inputs."""


def evaluate_license_rule(license_code: str) -> dict[str, Any]:
    """Return canonical permission rule for a license identifier (V2-1880)."""
    key = str(license_code or "UNKNOWN").strip().upper().replace("_", "-")
    if key == "PUBLIC-DOMAIN":
        key = "PUBLIC_DOMAIN"
    rule = LICENSE_RULES.get(key)
    if rule is None:
        key = "UNKNOWN"
        rule = LICENSE_RULES["UNKNOWN"]
    return {"license_code": key, **rule, "ai_video_generation": "PROHIBITED"}


def check_license_scope(
    license_code: str,
    *,
    intended_use: Mapping[str, Any],
    grant_scope: Mapping[str, Any] | None = None,
    current_date: str = "",
) -> dict[str, Any]:
    """Verify intended production usage against license rules & grant scope (V2-1881)."""
    rule = evaluate_license_rule(license_code)
    scope = dict(grant_scope or {})
    blockers: list[str] = []

    if intended_use.get("commercial") and not rule["commercial"]:
        blockers.append("commercial_use_not_permitted")
    if intended_use.get("modify") and not rule["modify"]:
        blockers.append("modification_not_permitted")
    if intended_use.get("redistribute") and not rule["redistribute"]:
        blockers.append("redistribution_not_permitted")
    if intended_use.get("client_delivery") and not rule["client_delivery"]:
        blockers.append("client_delivery_not_permitted")

    req_territory = str(intended_use.get("territory") or "").strip().upper()
    allowed_territories = {str(t).strip().upper() for t in (scope.get("territories") or []) if str(t).strip()}
    if req_territory and allowed_territories and "WORLDWIDE" not in allowed_territories and req_territory not in allowed_territories:
        blockers.append(f"territory_not_covered:{req_territory}")

    expires_at = str(scope.get("expires_at") or "").strip()
    if expires_at and current_date and current_date > expires_at:
        blockers.append(f"license_expired:{expires_at}")

    req_media = str(intended_use.get("media") or "").strip().lower()
    allowed_media = {str(m).strip().lower() for m in (scope.get("media") or []) if str(m).strip()}
    if req_media and allowed_media and "all" not in allowed_media and req_media not in allowed_media:
        blockers.append(f"media_not_covered:{req_media}")

    return {
        "allowed": len(blockers) == 0,
        "license_code": rule["license_code"],
        "requires_attribution": bool(rule["attribution"]),
        "share_alike_required": bool(rule["share_alike"]),
        "blockers": blockers,
    }


def evaluate_license_alerts(
    records: Sequence[Mapping[str, Any]],
    *,
    current_date: str,
    warn_within_days: int = 30,
) -> list[dict[str, Any]]:
    """Detect license changes, takedowns, revocations, and upcoming expirations (V2-1882)."""
    from datetime import date

    alerts: list[dict[str, Any]] = []
    today = date.fromisoformat(current_date)
    for rec in records:
        asset_id = str(rec.get("asset_id", "unknown"))
        if rec.get("takedown"):
            alerts.append({"asset_id": asset_id, "alert": "takedown", "severity": "CRITICAL", "action": "remove_from_production"})
        if rec.get("revoked"):
            alerts.append({"asset_id": asset_id, "alert": "revoked", "severity": "CRITICAL", "action": "revoke_and_replace"})
        prev_lic = str(rec.get("previous_license") or "").strip().upper()
        cur_lic = str(rec.get("license_code") or "").strip().upper()
        if prev_lic and cur_lic and prev_lic != cur_lic:
            alerts.append({
                "asset_id": asset_id,
                "alert": "license_changed",
                "severity": "HIGH",
                "detail": f"{prev_lic} -> {cur_lic}",
                "action": "reverify_scope",
            })
        expires_at = str(rec.get("expires_at") or "").strip()
        if expires_at:
            exp_date = date.fromisoformat(expires_at)
            days_left = (exp_date - today).days
            if days_left < 0:
                alerts.append({"asset_id": asset_id, "alert": "expired", "severity": "CRITICAL", "days_left": days_left, "action": "freeze_asset"})
            elif days_left <= warn_within_days:
                alerts.append({"asset_id": asset_id, "alert": "expiring_soon", "severity": "WARNING", "days_left": days_left, "action": "renew_or_replace"})
    return alerts


def check_purchase_or_credential_gate(
    *,
    requires_payment: bool = False,
    estimated_cost_usd: float = 0.0,
    requires_account: bool = False,
    has_credentials: bool = True,
    quota_remaining: int | None = None,
    approved_by: str = "",
) -> dict[str, Any]:
    """Gate paid/account/credential/quota-limited asset acquisitions (V2-1883)."""
    blockers: list[str] = []
    if requires_account and not has_credentials:
        blockers.append("missing_account_or_api_credentials")
    if quota_remaining is not None and quota_remaining <= 0:
        blockers.append("license_or_api_quota_exhausted")
    if (requires_payment or estimated_cost_usd > 0.0) and not str(approved_by or "").strip():
        blockers.append("purchase_approval_required")

    return {
        "allowed": len(blockers) == 0,
        "requires_human_approval": requires_payment or estimated_cost_usd > 0.0,
        "estimated_cost_usd": float(estimated_cost_usd),
        "blockers": blockers,
    }


def check_post_dcc_compatibility(file_format: str, target_app: str) -> dict[str, Any]:
    """Check post-production/compositing format compatibility (V2-1876)."""
    fmt = str(file_format or "").strip().lower().lstrip(".")
    app = str(target_app or "").strip().lower()
    if app not in POST_DCC_FORMATS:
        raise LicenseGovernanceError(f"Unknown post DCC {target_app!r}; expected one of {sorted(POST_DCC_FORMATS)}")
    supported = POST_DCC_FORMATS[app]
    return {"format": fmt, "target_app": app, "compatible": fmt in supported, "supported_formats": sorted(supported)}


def check_audio_dcc_compatibility(
    file_format: str,
    target_app: str,
    *,
    sample_rate_hz: int = 48000,
    channels: int = 2,
    license_code: str = "CC0",
) -> dict[str, Any]:
    """Check audio DCC format, sample rate, channels, and commercial license (V2-1877)."""
    fmt = str(file_format or "").strip().lower().lstrip(".")
    app = str(target_app or "").strip().lower()
    if app not in AUDIO_DCC_FORMATS:
        raise LicenseGovernanceError(f"Unknown audio DCC {target_app!r}; expected one of {sorted(AUDIO_DCC_FORMATS)}")
    supported = AUDIO_DCC_FORMATS[app]
    warnings: list[str] = []
    if sample_rate_hz not in (44100, 48000, 96000):
        warnings.append(f"non_standard_sample_rate:{sample_rate_hz}")
    if channels not in (1, 2, 6, 8):
        warnings.append(f"unusual_channel_count:{channels}")
    lic = evaluate_license_rule(license_code)
    return {
        "format": fmt,
        "target_app": app,
        "compatible": fmt in supported,
        "sample_rate_hz": int(sample_rate_hz),
        "channels": int(channels),
        "license_commercial_ok": bool(lic["commercial"]),
        "warnings": warnings,
    }


def classify_discovery_failure(reason: str, *, provider_id: str = "", detail: str = "") -> dict[str, Any]:
    """Classify discovery/download failure and return safe recovery policy (V2-1885)."""
    key = str(reason or "").strip().lower()
    policy = FAILURE_POLICIES.get(key)
    if policy is None:
        raise LicenseGovernanceError(f"Unknown failure reason {reason!r}; expected one of {sorted(FAILURE_POLICIES)}")
    return {"reason": key, "provider_id": provider_id, "detail": detail, "safe_fail": True, **policy}


class DiscoveryCache:
    """In-memory / JSON-serializable search cache, history & provider failure log (V2-1869)."""

    def __init__(self, ttl_seconds: float = 3600.0) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self._entries: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []
        self.provider_status: dict[str, dict[str, Any]] = {}

    @staticmethod
    def make_key(provider_id: str, query: str, filters: Mapping[str, Any] | None = None) -> str:
        raw = json.dumps(
            {"provider_id": provider_id, "query": query.strip().lower(), "filters": dict(filters or {})},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def put(
        self,
        provider_id: str,
        query: str,
        results: Sequence[Mapping[str, Any]],
        *,
        filters: Mapping[str, Any] | None = None,
        now: float | None = None,
    ) -> str:
        ts = time.time() if now is None else float(now)
        key = self.make_key(provider_id, query, filters)
        self._entries[key] = {"stored_at": ts, "provider_id": provider_id, "query": query, "results": [dict(r) for r in results]}
        self.history.append({"ts": ts, "provider_id": provider_id, "query": query, "cache_key": key, "hit_count": len(results)})
        self.provider_status[provider_id] = {"status": "OK", "last_ok_at": ts}
        return key

    def get(
        self,
        provider_id: str,
        query: str,
        *,
        filters: Mapping[str, Any] | None = None,
        now: float | None = None,
    ) -> list[dict[str, Any]] | None:
        ts = time.time() if now is None else float(now)
        key = self.make_key(provider_id, query, filters)
        entry = self._entries.get(key)
        if not entry:
            return None
        if (ts - entry["stored_at"]) > self.ttl_seconds:
            return None
        return [dict(r) for r in entry["results"]]

    def record_failure(self, provider_id: str, reason: str, *, detail: str = "", now: float | None = None) -> dict[str, Any]:
        ts = time.time() if now is None else float(now)
        info = classify_discovery_failure(reason, provider_id=provider_id, detail=detail)
        self.provider_status[provider_id] = {"status": "DEGRADED", "last_failure_at": ts, **info}
        return info
