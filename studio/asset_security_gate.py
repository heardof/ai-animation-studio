"""Offline asset governance, comparison board, archive safety scanner & DCC format gate (Chapter 31).

Covers:
- V2-1866: Candidate comparison board with explicit selection rationale (no blind first-hit pick).
- V2-1867: Lifecycle state machine (REFERENCE_ONLY / PRODUCTION_CANDIDATE / APPROVED_PRODUCTION_ASSET / RESTRICTED / REJECTED / EXPIRED).
- V2-1870: Explainable sourcing decision report (REUSE vs LICENSE_OR_BUY vs CREATE_ORIGINAL).
- V2-1871: Pre-download preview & approval gate (HTTPS, domain, format, license, cost, path).
- V2-1872: Quarantine file size, extension, and SHA-256 hash verification.
- V2-1873: ZIP archive path-traversal, zip-bomb, symlink, and script/executable safety scanner.
- V2-1874: 3D engine/DCC format compatibility matrix (Three.js/Babylon.js/Unreal/Unity/Godot/Blender/Houdini).
- V2-1875: 2D animation software format compatibility matrix (Harmony/Moho/TVPaint/OpenToonz/Krita/Clip Studio Paint).

Pure stdlib, offline-safe, zero external credentials. Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import hashlib
import posixpath
import stat
import zipfile
from pathlib import Path
from typing import Any, Mapping, Sequence
from urllib.parse import urlparse


ASSET_LIFECYCLE_STATES = (
    "REFERENCE_ONLY",
    "PRODUCTION_CANDIDATE",
    "APPROVED_PRODUCTION_ASSET",
    "RESTRICTED",
    "REJECTED",
    "EXPIRED",
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "REFERENCE_ONLY": {"PRODUCTION_CANDIDATE", "RESTRICTED", "REJECTED", "EXPIRED"},
    "PRODUCTION_CANDIDATE": {"APPROVED_PRODUCTION_ASSET", "REFERENCE_ONLY", "RESTRICTED", "REJECTED", "EXPIRED"},
    "APPROVED_PRODUCTION_ASSET": {"RESTRICTED", "EXPIRED", "REJECTED"},
    "RESTRICTED": {"PRODUCTION_CANDIDATE", "REJECTED", "EXPIRED"},
    "REJECTED": {"REFERENCE_ONLY"},
    "EXPIRED": {"PRODUCTION_CANDIDATE", "REFERENCE_ONLY", "REJECTED"},
}

DANGEROUS_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jse",
    ".wsf", ".scr", ".com", ".msi", ".sh", ".py", ".rb", ".pl", ".jar",
})

PROHIBITED_VIDEO_TOKENS = (
    "text_to_video", "image_to_video", "video_to_video",
    "sora", "runway", "kling", "veo", "pika", "luma_dream_machine",
)

DCC_3D_FORMATS: dict[str, frozenset[str]] = {
    "threejs": frozenset({"gltf", "glb", "obj", "fbx", "hdr", "exr", "png", "jpg", "webp"}),
    "babylonjs": frozenset({"gltf", "glb", "babylon", "obj", "hdr", "png", "jpg"}),
    "unreal": frozenset({"fbx", "usd", "usda", "usdc", "gltf", "glb", "exr", "hdr", "png", "tga"}),
    "unity": frozenset({"fbx", "obj", "gltf", "glb", "dae", "exr", "hdr", "png", "tga", "psd"}),
    "godot": frozenset({"gltf", "glb", "blend", "fbx", "obj", "dae", "exr", "hdr", "png", "webp"}),
    "blender": frozenset({"blend", "gltf", "glb", "fbx", "obj", "usd", "usda", "usdc", "abc", "dae", "exr", "hdr", "png", "psd", "svg"}),
    "houdini": frozenset({"hip", "hiplc", "usd", "usda", "usdc", "abc", "fbx", "obj", "bgeo", "exr", "hdr", "png"}),
}

DCC_2D_FORMATS: dict[str, frozenset[str]] = {
    "harmony": frozenset({"psd", "ai", "pdf", "svg", "png", "tga", "tif", "tiff"}),
    "moho": frozenset({"moho", "anme", "psd", "svg", "png", "jpg", "bmp"}),
    "tvpaint": frozenset({"tvpp", "psd", "png", "tga", "tif", "tiff", "bmp"}),
    "opentoonz": frozenset({"tnz", "pli", "tlv", "psd", "png", "tif", "tiff", "tga", "bmp"}),
    "krita": frozenset({"kra", "ora", "psd", "png", "jpg", "jpeg", "webp", "svg", "exr", "tif", "tiff"}),
    "clip_studio_paint": frozenset({"clip", "psd", "psb", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "svg"}),
}


class AssetSecurityError(ValueError):
    """Raised when an asset violates security, licensing, lifecycle, or policy checks."""


def _assert_no_ai_video_text(text: str, label: str) -> None:
    low = str(text or "").lower()
    for token in PROHIBITED_VIDEO_TOKENS:
        if token in low:
            raise AssetSecurityError(f"Prohibited AI video token {token!r} detected in {label}")


def build_candidate_comparison_board(candidates: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build a structured comparison board without blindly picking the first hit (V2-1866)."""
    if not candidates:
        return {"candidate_count": 0, "rows": [], "recommended_id": None, "rationale": "No candidates provided."}

    rows: list[dict[str, Any]] = []
    for item in candidates:
        _assert_no_ai_video_text(str(item.get("title", "")), "candidate.title")
        commercial = bool(item.get("commercial_use_allowed", False))
        verified = bool(item.get("license_verified", False))
        score = float(item.get("score", 0.0))
        eligible = commercial and verified
        rows.append({
            "external_id": str(item.get("external_id", "")),
            "provider_id": str(item.get("provider_id", "")),
            "title": str(item.get("title", "")),
            "license_name": str(item.get("license_name", "UNKNOWN")),
            "commercial_use_allowed": commercial,
            "license_verified": verified,
            "formats": list(item.get("formats") or []),
            "cost_usd": float(item.get("cost_usd", 0.0)),
            "score": score,
            "eligible_for_production": eligible,
        })

    eligible_rows = [r for r in rows if r["eligible_for_production"]]
    if eligible_rows:
        best = sorted(eligible_rows, key=lambda r: (-r["score"], r["cost_usd"], r["external_id"]))[0]
        rec_id = best["external_id"]
        rationale = (
            f"Selected {best['title']} ({best['external_id']}) as highest-scoring verified "
            f"commercial candidate (score={best['score']}, license={best['license_name']}, cost=${best['cost_usd']:.2f})."
        )
    else:
        rec_id = None
        rationale = "No candidate has both verified license and commercial-use clearance; keep REFERENCE_ONLY or create original."

    return {
        "candidate_count": len(rows),
        "eligible_count": len(eligible_rows),
        "recommended_id": rec_id,
        "blind_first_pick_used": False,
        "rationale": rationale,
        "rows": rows,
        "ai_video_generation": "PROHIBITED",
    }


def transition_asset_status(
    current_state: str,
    target_state: str,
    *,
    reason: str,
    approved_by: str = "",
    license_verified: bool = False,
) -> dict[str, Any]:
    """Validate lifecycle state transitions for online/external assets (V2-1867)."""
    cur = str(current_state or "").strip().upper()
    tgt = str(target_state or "").strip().upper()
    if cur not in ASSET_LIFECYCLE_STATES:
        raise AssetSecurityError(f"Unknown current state: {current_state!r}")
    if tgt not in ASSET_LIFECYCLE_STATES:
        raise AssetSecurityError(f"Unknown target state: {target_state!r}")
    if tgt not in ALLOWED_TRANSITIONS[cur]:
        raise AssetSecurityError(f"Invalid asset lifecycle transition: {cur} -> {tgt}")
    if not str(reason or "").strip():
        raise AssetSecurityError("Transition reason is required")
    if tgt == "APPROVED_PRODUCTION_ASSET":
        if not license_verified:
            raise AssetSecurityError("Cannot approve asset for production without verified license")
        if not str(approved_by or "").strip():
            raise AssetSecurityError("Cannot approve asset for production without approver")

    return {
        "previous_state": cur,
        "current_state": tgt,
        "reason": reason.strip(),
        "approved_by": approved_by.strip(),
        "license_verified": bool(license_verified),
    }


def build_sourcing_decision_report(
    requirement_label: str,
    best_candidate: Mapping[str, Any] | None,
    *,
    custom_create_hours: float = 8.0,
    hourly_rate_usd: float = 50.0,
) -> dict[str, Any]:
    """Produce explainable REUSE vs LICENSE_OR_BUY vs CREATE_ORIGINAL recommendation (V2-1870)."""
    create_cost = round(max(0.0, custom_create_hours) * max(0.0, hourly_rate_usd), 2)
    if not best_candidate:
        return {
            "requirement": requirement_label,
            "decision": "CREATE_ORIGINAL",
            "estimated_cost_usd": create_cost,
            "rationale": "No qualifying external candidate found; recommend original production.",
            "ai_video_generation": "PROHIBITED",
        }

    commercial = bool(best_candidate.get("commercial_use_allowed", False))
    verified = bool(best_candidate.get("license_verified", False))
    cand_cost = round(max(0.0, float(best_candidate.get("cost_usd", 0.0))), 2)
    score = float(best_candidate.get("score", 0.0))

    if commercial and verified and score >= 60.0:
        if cand_cost == 0.0:
            decision = "REUSE"
            rationale = f"Free, verified commercial candidate (score={score}) saves ~${create_cost:.2f} vs original."
            est_cost = 0.0
        elif cand_cost < create_cost * 0.7:
            decision = "LICENSE_OR_BUY"
            rationale = f"Paid candidate (${cand_cost:.2f}) is significantly below original cost (${create_cost:.2f})."
            est_cost = cand_cost
        else:
            decision = "CREATE_ORIGINAL"
            rationale = f"Candidate license cost (${cand_cost:.2f}) approaches/exceeds custom build (${create_cost:.2f})."
            est_cost = create_cost
    else:
        decision = "CREATE_ORIGINAL"
        rationale = "Best candidate lacks verified commercial clearance or minimum quality score."
        est_cost = create_cost

    return {
        "requirement": requirement_label,
        "decision": decision,
        "estimated_cost_usd": est_cost,
        "custom_create_baseline_usd": create_cost,
        "rationale": rationale,
        "ai_video_generation": "PROHIBITED",
    }


def preview_download_request(
    candidate: Mapping[str, Any],
    *,
    target_dir: str,
    allowed_domains: Sequence[str] | None = None,
    estimated_cost_usd: float = 0.0,
    approved_by: str = "",
) -> dict[str, Any]:
    """Pre-download URL/domain/format/license/cost/path inspection & approval gate (V2-1871)."""
    url = str(candidate.get("source_url") or "").strip()
    _assert_no_ai_video_text(url, "source_url")
    _assert_no_ai_video_text(str(candidate.get("title", "")), "candidate.title")
    parsed = urlparse(url)
    blockers: list[str] = []

    if parsed.scheme.lower() != "https" or not parsed.netloc:
        blockers.append("source_url_must_be_https")
    domain = parsed.hostname.lower() if parsed.hostname else ""
    if allowed_domains:
        allowed_norm = {d.strip().lower() for d in allowed_domains if d.strip()}
        if domain not in allowed_norm:
            blockers.append(f"domain_not_allowlisted:{domain}")

    norm_target = str(target_dir or "").replace("\\", "/")
    if ".." in norm_target.split("/"):
        blockers.append("target_dir_path_traversal")

    if not candidate.get("license_verified", False):
        blockers.append("license_not_verified")
    if estimated_cost_usd > 0.0 and not str(approved_by or "").strip():
        blockers.append("paid_download_requires_approver")

    return {
        "allowed": len(blockers) == 0,
        "requires_approval": (estimated_cost_usd > 0.0) or not bool(approved_by.strip()),
        "domain": domain,
        "source_url": url,
        "target_dir": target_dir,
        "formats": list(candidate.get("formats") or []),
        "estimated_cost_usd": float(estimated_cost_usd),
        "blockers": blockers,
        "ai_video_generation": "PROHIBITED",
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_archive_safety(
    archive_path: str | Path,
    *,
    max_files: int = 500,
    max_uncompressed_bytes: int = 200 * 1024 * 1024,
    max_compression_ratio: float = 25.0,
) -> dict[str, Any]:
    """Scan a downloaded ZIP archive for traversal, bombs, symlinks, and scripts (V2-1872/1873)."""
    path = Path(archive_path)
    if not path.is_file():
        raise AssetSecurityError(f"Archive not found: {path}")

    file_size = path.stat().st_size
    sha256 = _sha256_file(path)
    findings: list[dict[str, str]] = []
    total_uncompressed = 0
    entry_count = 0

    with zipfile.ZipFile(path, "r") as zf:
        infos = zf.infolist()
        entry_count = len(infos)
        if entry_count > max_files:
            findings.append({"code": "too_many_entries", "severity": "HIGH", "detail": f"{entry_count} > {max_files}"})

        for info in infos:
            raw_name = info.filename.replace("\\", "/")
            # Check path traversal or absolute path / Windows drive letter
            if raw_name.startswith("/") or (len(raw_name) >= 2 and raw_name[1] == ":") or ".." in raw_name.split("/"):
                findings.append({"code": "path_traversal", "severity": "CRITICAL", "detail": info.filename})
            norm = posixpath.normpath(raw_name)
            if norm.startswith(".."):
                findings.append({"code": "path_traversal", "severity": "CRITICAL", "detail": info.filename})

            # Check POSIX symlink stored in external_attr
            unix_mode = info.external_attr >> 16
            if unix_mode and stat.S_ISLNK(unix_mode):
                findings.append({"code": "symlink_entry", "severity": "HIGH", "detail": info.filename})

            # Check dangerous executable/script extension
            ext = Path(raw_name).suffix.lower()
            if ext in DANGEROUS_EXTENSIONS:
                findings.append({"code": "dangerous_extension", "severity": "HIGH", "detail": info.filename})

            total_uncompressed += int(info.file_size)
            if info.compress_size > 0:
                ratio = info.file_size / info.compress_size
                if ratio > max_compression_ratio and info.file_size > 1024 * 1024:
                    findings.append({
                        "code": "compression_bomb_ratio",
                        "severity": "HIGH",
                        "detail": f"{info.filename}: ratio={ratio:.1f}x",
                    })

        if total_uncompressed > max_uncompressed_bytes:
            findings.append({
                "code": "uncompressed_size_exceeded",
                "severity": "HIGH",
                "detail": f"{total_uncompressed} > {max_uncompressed_bytes}",
            })

    return {
        "safe": len(findings) == 0,
        "archive_name": path.name,
        "file_size_bytes": file_size,
        "sha256": sha256,
        "entry_count": entry_count,
        "total_uncompressed_bytes": total_uncompressed,
        "findings": findings,
    }


def check_dcc_format_compatibility(file_format: str, target_dcc: str) -> dict[str, Any]:
    """Check 3D/2D DCC format compatibility across supported animation tools (V2-1874/1875)."""
    fmt = str(file_format or "").strip().lower().lstrip(".")
    dcc = str(target_dcc or "").strip().lower()
    if not fmt:
        raise AssetSecurityError("file_format is required")

    if dcc in DCC_3D_FORMATS:
        supported = DCC_3D_FORMATS[dcc]
        category = "3d"
    elif dcc in DCC_2D_FORMATS:
        supported = DCC_2D_FORMATS[dcc]
        category = "2d"
    else:
        raise AssetSecurityError(
            f"Unknown target_dcc {target_dcc!r}; expected one of "
            f"{sorted(set(DCC_3D_FORMATS) | set(DCC_2D_FORMATS))}"
        )

    compatible = fmt in supported
    return {
        "format": fmt,
        "target_dcc": dcc,
        "category": category,
        "compatible": compatible,
        "supported_formats": sorted(supported),
        "recommended_interchange": "gltf/glb" if category == "3d" else "psd/ora/png",
    }
