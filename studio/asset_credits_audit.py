"""Production asset credits manifest, delivery clearance, download-policy audit & provider terms log (Chapter 31).

Covers:
- V2-1887: Complete source/author/license/attribution/derivation/scope credits manifest.
- V2-1888: Delivery clearance gate proving UNKNOWN/incompatible licenses cannot enter production.
- V2-1889: Download policy audit proving no AI video bypass or unapproved model-weight download.
- V2-1890: Versioned Provider/API/terms periodic review log with staleness detection.

Pure stdlib, offline-safe, zero external credentials. Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Mapping, Sequence

from studio.asset_license_governance import check_license_scope


MODEL_WEIGHT_EXTENSIONS = frozenset({".safetensors", ".ckpt", ".pt", ".pth", ".bin", ".gguf", ".onnx"})
PROHIBITED_VIDEO_TOKENS = ("text_to_video", "image_to_video", "video_to_video", "sora", "runway", "kling", "veo")


class CreditsAuditError(ValueError):
    """Raised when credits manifest or policy audit inputs are invalid."""


def build_asset_credits_manifest(
    snapshots: Sequence[Mapping[str, Any]],
    derivations: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Generate unified production asset credits & provenance manifest (V2-1887)."""
    deriv_by_parent: dict[str, list[dict[str, Any]]] = {}
    for d in derivations:
        pid = str(d.get("parent_asset_id") or "").strip()
        deriv_by_parent.setdefault(pid, []).append(dict(d))

    entries: list[dict[str, Any]] = []
    for snap in snapshots:
        asset_id = str(snap.get("external_id") or snap.get("asset_id") or "").strip()
        if not asset_id:
            raise CreditsAuditError("Each snapshot requires external_id or asset_id")
        entries.append({
            "asset_id": asset_id,
            "title": str(snap.get("title") or ""),
            "source_url": str(snap.get("source_url") or ""),
            "author": str(snap.get("author") or "UNKNOWN"),
            "license_name": str(snap.get("license_name") or "UNKNOWN"),
            "attribution_text": str(snap.get("attribution_text") or ""),
            "grant_scope": dict(snap.get("grant_scope") or {}),
            "snapshot_sha256": str(snap.get("snapshot_sha256") or ""),
            "derived_children": deriv_by_parent.get(asset_id, []),
        })

    return {
        "entry_count": len(entries),
        "derivation_count": len(derivations),
        "entries": entries,
        "ai_video_generation": "PROHIBITED",
    }


def assert_production_delivery_clearance(
    manifest_entries: Sequence[Mapping[str, Any]],
    *,
    intended_use: Mapping[str, Any],
    current_date: str = "",
) -> dict[str, Any]:
    """Block UNKNOWN or incompatible licenses from production & delivery (V2-1888)."""
    blocked: list[dict[str, Any]] = []
    cleared_ids: list[str] = []

    for entry in manifest_entries:
        aid = str(entry.get("asset_id") or "unknown")
        lic = str(entry.get("license_name") or "UNKNOWN")
        res = check_license_scope(
            lic,
            intended_use=intended_use,
            grant_scope=entry.get("grant_scope") or {},
            current_date=current_date,
        )
        if res["allowed"]:
            cleared_ids.append(aid)
        else:
            blocked.append({"asset_id": aid, "license_code": res["license_code"], "blockers": res["blockers"]})

    return {
        "passed": len(blocked) == 0,
        "cleared_count": len(cleared_ids),
        "blocked_count": len(blocked),
        "cleared_ids": cleared_ids,
        "blocked": blocked,
        "ai_video_generation": "PROHIBITED",
    }


def audit_download_policy_compliance(download_events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Verify downloads never bypass AI video ban or pull unapproved model weights (V2-1889)."""
    violations: list[dict[str, str]] = []
    for ev in download_events:
        eid = str(ev.get("event_id") or "unknown")
        if str(ev.get("ai_video_generation", "PROHIBITED")).upper() != "PROHIBITED" or ev.get("ai_video_allowed"):
            violations.append({"event_id": eid, "code": "ai_video_policy_bypass"})
        url_or_name = f"{ev.get('source_url', '')} {ev.get('filename', '')}".lower()
        for tok in PROHIBITED_VIDEO_TOKENS:
            if tok in url_or_name:
                violations.append({"event_id": eid, "code": f"prohibited_token:{tok}"})
        ext = Path(str(ev.get("filename") or "")).suffix.lower()
        if ext in MODEL_WEIGHT_EXTENSIONS and not str(ev.get("model_approved_by") or "").strip():
            violations.append({"event_id": eid, "code": f"unapproved_model_weight:{ext}"})

    return {
        "passed": len(violations) == 0,
        "event_count": len(download_events),
        "violation_count": len(violations),
        "violations": violations,
        "ai_video_generation": "PROHIBITED",
    }


def build_provider_terms_review_log(
    providers: Sequence[Mapping[str, Any]],
    *,
    current_date: str,
    max_age_days: int = 90,
) -> dict[str, Any]:
    """Track periodic Provider/API/terms reviews and flag stale entries (V2-1890)."""
    today = date.fromisoformat(current_date)
    stale: list[str] = []
    records: list[dict[str, Any]] = []
    for p in providers:
        pid = str(p.get("provider_id") or "").strip()
        if not pid:
            raise CreditsAuditError("provider_id is required")
        last_rev = str(p.get("last_reviewed_at") or "").strip()
        terms_ver = str(p.get("terms_version") or "unknown").strip()
        if not last_rev:
            stale.append(pid)
            status = "NEVER_REVIEWED"
            age_days = None
        else:
            age_days = (today - date.fromisoformat(last_rev)).days
            if age_days > max_age_days:
                stale.append(pid)
                status = "STALE"
            else:
                status = "CURRENT"
        records.append({
            "provider_id": pid,
            "terms_version": terms_ver,
            "last_reviewed_at": last_rev,
            "age_days": age_days,
            "status": status,
            "change_note": str(p.get("change_note") or "").strip(),
        })
    return {
        "review_count": len(records),
        "stale_count": len(stale),
        "stale_providers": stale,
        "records": records,
    }
