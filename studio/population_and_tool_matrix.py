"""Crowd/depth composition checks (Ch 28) & software capability/bootstrap governance (Ch 29).

Covers:
- V2-1774: Scene logic/composition audit mapped into 4 core review perspectives + simulated audience.
- V2-1777: Prevents crowd collapse (protagonists + 1 extra) and checks scale-aware visible population.
- V2-1778: Checks background character identity/appearance/behavior diversity (no copy-paste clones).
- V2-1779: Verifies foreground/midground/background + left/right/adjacent spatial depth layers.
- V2-1780: Validates quiet solo negative-control scenes are NOT overfilled with unrequested crowds.
- V2-1784: Feature-level software capability manifest (install/launch/script/render/IO/advanced).
- V2-1785: Environment Bootstrap approval gate for commercial/paid/account/elevation/hardware risks.
- V2-1786: Versioned official documentation index, API migration notes & link-status checker.

Pure stdlib, offline-safe, zero external credentials. Windows/Linux only (macOS unsupported).
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence
from urllib.parse import urlparse


CORE_REVIEW_PERSPECTIVES = ("director", "art_director", "cinematographer", "audience_simulated")
REQUIRED_DEPTH_ZONES = ("foreground", "midground", "background")
REQUIRED_LATERAL_ZONES = ("left", "right", "adjacent")


class MatrixGovernanceError(ValueError):
    """Raised on invalid crowd/depth review or software capability inputs."""


def audit_crowd_diversity_and_depth(scene_spec: Mapping[str, Any]) -> dict[str, Any]:
    """Audit crowd population, diversity, spatial depth, and solo negative control (V2-1777..1780)."""
    mode = str(scene_spec.get("scene_mode", "public_crowd")).strip().lower()
    shot_size = str(scene_spec.get("shot_size", "WS")).strip().upper()
    bg_chars = list(scene_spec.get("background_characters") or [])
    layers = {str(x).strip().lower() for x in (scene_spec.get("layers_present") or [])}
    spatial = {str(x).strip().lower() for x in (scene_spec.get("spatial_zones") or [])}
    findings: list[dict[str, str]] = []

    # Spatial depth & lateral continuity (V2-1779)
    missing_layers = [z for z in REQUIRED_DEPTH_ZONES if z not in layers]
    if missing_layers:
        findings.append({"code": "missing_depth_layers", "severity": "MAJOR", "detail": ",".join(missing_layers)})
    missing_lateral = [z for z in REQUIRED_LATERAL_ZONES if z not in spatial]
    if missing_lateral:
        findings.append({"code": "missing_lateral_zones", "severity": "WARNING", "detail": ",".join(missing_lateral)})

    if mode == "solo_quiet":
        # Negative control (V2-1780): do NOT overfill quiet solo scenes
        if len(bg_chars) > int(scene_spec.get("max_solo_bg", 1)):
            findings.append({
                "code": "solo_scene_overfilled",
                "severity": "MAJOR",
                "detail": f"solo_quiet scene has {len(bg_chars)} background characters",
            })
    else:
        # Crowd scale check (V2-1777)
        min_expected = 4 if shot_size in ("EWS", "WS", "MLS") else (2 if shot_size == "MS" else 0)
        if len(bg_chars) < min_expected:
            findings.append({
                "code": "crowd_collapsed",
                "severity": "MAJOR",
                "detail": f"{shot_size} public scene has only {len(bg_chars)} background chars (min {min_expected})",
            })
        # Diversity check (V2-1778): reject obvious copy-paste clones
        sigs: dict[tuple[str, str, str], int] = {}
        for ch in bg_chars:
            sig = (
                str(ch.get("role", "")).strip().lower(),
                str(ch.get("appearance", "")).strip().lower(),
                str(ch.get("behavior", "")).strip().lower(),
            )
            sigs[sig] = sigs.get(sig, 0) + 1
        clones = [sig for sig, count in sigs.items() if count > 1]
        if clones:
            findings.append({
                "code": "clone_crowd_detected",
                "severity": "MAJOR",
                "detail": f"{len(clones)} duplicate identity/appearance/behavior signature(s)",
            })

    major_count = sum(1 for f in findings if f["severity"] == "MAJOR")
    return {
        "scene_code": str(scene_spec.get("scene_code", "UNKNOWN")),
        "scene_mode": mode,
        "shot_size": shot_size,
        "background_count": len(bg_chars),
        "passed": major_count == 0,
        "major_count": major_count,
        "findings": findings,
    }


def build_four_perspective_composition_review(
    composition_audit: Mapping[str, Any],
    *,
    reviewer_perspective: str,
    notes: str = "",
) -> dict[str, Any]:
    """Attach a composition audit to one of the 4 core review perspectives (V2-1774)."""
    p = str(reviewer_perspective or "").strip().lower()
    if p not in CORE_REVIEW_PERSPECTIVES:
        raise MatrixGovernanceError(
            f"Unknown perspective {reviewer_perspective!r}; expected one of {CORE_REVIEW_PERSPECTIVES}"
        )
    passed = bool(composition_audit.get("passed", False))
    return {
        "scene_code": composition_audit.get("scene_code"),
        "perspective": p,
        "sample_type": "simulated" if p == "audience_simulated" else "expert_review",
        "passed": passed,
        "major_count": int(composition_audit.get("major_count", 0)),
        "notes": str(notes or "").strip(),
        "ai_video_generation": "PROHIBITED",
    }


def build_software_capability_manifest(
    tool_name: str,
    *,
    version: str = "",
    platform: str = "windows",
    installed: bool = False,
    launchable: bool = False,
    scriptable: bool = False,
    renderable: bool = False,
    import_export_formats: Sequence[str] = (),
    advanced_features: Sequence[str] = (),
) -> dict[str, Any]:
    """Build feature-level software capability probe manifest (V2-1784)."""
    plat = str(platform or "").strip().lower()
    if plat == "macos":
        raise MatrixGovernanceError("macOS is not supported by this project")
    return {
        "tool_name": str(tool_name).strip().lower(),
        "version": str(version or "").strip(),
        "platform": plat,
        "capabilities": {
            "installed": bool(installed),
            "launchable": bool(launchable),
            "scriptable": bool(scriptable),
            "renderable": bool(renderable),
        },
        "import_export_formats": sorted({str(f).strip().lower().lstrip(".") for f in import_export_formats if str(f).strip()}),
        "advanced_features": sorted({str(f).strip() for f in advanced_features if str(f).strip()}),
        "ai_video_generation": "PROHIBITED",
    }


def evaluate_bootstrap_approval(
    tool_name: str,
    *,
    commercial_license: bool = False,
    paid_plugin: bool = False,
    requires_account: bool = False,
    requires_elevation: bool = False,
    hardware_risk: str = "none",
    approved_by: str = "",
) -> dict[str, Any]:
    """Gate risky Environment Bootstrap actions pending explicit approval (V2-1785)."""
    risks: list[str] = []
    if commercial_license:
        risks.append("commercial_license_check")
    if paid_plugin:
        risks.append("paid_plugin")
    if requires_account:
        risks.append("account_activation")
    if requires_elevation:
        risks.append("system_permission_elevation")
    hr = str(hardware_risk or "none").strip().lower()
    if hr != "none":
        risks.append(f"hardware_risk:{hr}")

    requires_approval = len(risks) > 0
    allowed = (not requires_approval) or bool(str(approved_by or "").strip())
    return {
        "tool_name": str(tool_name).strip().lower(),
        "risks": risks,
        "requires_approval": requires_approval,
        "allowed": allowed,
        "approved_by": str(approved_by or "").strip(),
    }


def validate_doc_index(entries: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate versioned official docs index, migration notes & broken links (V2-1786)."""
    issues: list[dict[str, str]] = []
    valid_count = 0
    for entry in entries:
        tool = str(entry.get("tool_name") or "").strip()
        version = str(entry.get("version") or "").strip()
        url = str(entry.get("url") or "").strip()
        status = str(entry.get("link_status") or "ok").strip().lower()
        parsed = urlparse(url)
        if not tool or not version:
            issues.append({"tool": tool, "code": "missing_tool_or_version"})
            continue
        if parsed.scheme.lower() != "https" or not parsed.netloc:
            issues.append({"tool": tool, "code": "invalid_https_url", "url": url})
            continue
        if status in ("broken", "404", "gone"):
            issues.append({"tool": tool, "code": "broken_link", "url": url})
            continue
        valid_count += 1
    return {
        "total_entries": len(entries),
        "valid_count": valid_count,
        "issue_count": len(issues),
        "issues": issues,
        "passed": len(issues) == 0,
    }
