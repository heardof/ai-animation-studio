"""Safe, read-only dependency installation planning.

This module deliberately does not execute package-manager commands. Unknown package
identifiers, source URLs, license terms, costs and privilege requirements remain
explicit review blockers instead of being guessed.
"""
from __future__ import annotations

from datetime import datetime, timezone

from .approval_gates import build_approval_matrix


SUPPORTED_PLATFORMS = {"Windows", "Linux"}
TIER_ORDER = {"required": 0, "recommended": 1, "optional": 2}

# Debian/Ubuntu package names are candidates from their native repositories.
# Exact version, enabled repository, license build options and architecture must
# be rechecked on the target host before any future installation is authorized.
DEBIAN_APT_CATALOG = {
    "ffmpeg": {
        "package_id": "ffmpeg",
        "source_url": "https://packages.debian.org/search?keywords=ffmpeg",
        "notes": "Debian repository candidate; codec/build configuration varies by repository.",
    },
    "ffprobe": {
        "package_id": "ffmpeg",
        "source_url": "https://packages.debian.org/search?keywords=ffmpeg",
        "notes": "Provided by the FFmpeg package; do not install as a separate package.",
    },
    "krita": {
        "package_id": "krita",
        "source_url": "https://packages.debian.org/search?keywords=krita",
        "notes": "Debian repository candidate; verify available version and dependencies.",
    },
    "blender": {
        "package_id": "blender",
        "source_url": "https://packages.debian.org/search?keywords=blender",
        "notes": "Debian repository candidate; verify available version and dependencies.",
    },
}

# Package identifiers are sourced from the Microsoft winget-pkgs community
# manifest repository. These are candidates only: manifest/license/scope data
# must be refreshed before any future install operation.
WINDOWS_WINGET_CATALOG = {
    "ffmpeg": {
        "package_id": "Gyan.FFmpeg",
        "manifest_url": "https://github.com/microsoft/winget-pkgs/tree/master/manifests/g/Gyan/FFmpeg",
        "license": "GPL-3.0 (manifest metadata; verify selected build at install time)",
        "installer_scope": "PORTABLE_ARCHIVE",
        "notes": "The Gyan full build includes ffmpeg.exe and ffprobe.exe.",
    },
    "ffprobe": {
        "package_id": "Gyan.FFmpeg",
        "manifest_url": "https://github.com/microsoft/winget-pkgs/tree/master/manifests/g/Gyan/FFmpeg",
        "license": "GPL-3.0 (manifest metadata; verify selected build at install time)",
        "installer_scope": "PORTABLE_ARCHIVE",
        "notes": "Provided by the same FFmpeg package; avoid duplicate installation.",
    },
    "krita": {
        "package_id": "KDE.Krita",
        "manifest_url": "https://github.com/microsoft/winget-pkgs/tree/master/manifests/k/KDE/Krita",
        "license": "GPL-3.0 (upstream project; verify selected manifest/version)",
        "installer_scope": "MACHINE_SCOPE_REVIEW_REQUIRED",
        "notes": "Machine-scope installer metadata exists; privilege and install scope require approval.",
    },
    "blender": {
        "package_id": "BlenderFoundation.Blender",
        "manifest_url": "https://github.com/microsoft/winget-pkgs/tree/master/manifests/b/BlenderFoundation/Blender",
        "license": "GPL-3.0-or-later (manifest metadata; verify selected version)",
        "installer_scope": "MACHINE_SCOPE_REVIEW_REQUIRED",
        "notes": "Machine-scope MSI manifests exist; privilege and installer availability require approval.",
    },
}


def _manager_names(report):
    managers = report.get("host", {}).get("package_managers", {})
    return [
        item.get("name") for item in managers.get("available", [])
        if item.get("name")
    ]


def build_install_plan(environment_report, include_recommended=True, include_optional=False):
    """Build a deterministic dry-run plan; never installs or changes the host."""
    host = environment_report.get("host", {})
    system = host.get("system")
    dependencies = environment_report.get("dependencies", {}).get("inventory", [])
    managers = _manager_names(environment_report)
    supported = system in SUPPORTED_PLATFORMS
    selected = []
    for dependency in sorted(
        dependencies, key=lambda item: (TIER_ORDER.get(item.get("tier"), 99), item.get("id", ""))
    ):
        tier = dependency.get("tier")
        if tier == "optional" and not include_optional:
            continue
        if tier == "recommended" and not include_recommended:
            continue
        if dependency.get("available"):
            continue
        item_id = dependency.get("id", "unknown")
        kind = dependency.get("kind", "unknown")
        if not supported:
            status = "UNSUPPORTED_PLATFORM"
        elif kind == "runtime" and item_id == "python":
            status = "MANUAL_RUNTIME_REVIEW_REQUIRED"
        else:
            status = "PACKAGE_METADATA_REQUIRED"
        metadata = None
        metadata_manager = None
        if system == "Windows" and "winget" in managers:
            metadata = WINDOWS_WINGET_CATALOG.get(item_id)
            metadata_manager = "winget" if metadata else None
        elif system == "Linux" and "apt" in managers:
            distro = host.get("linux_distribution") or {}
            distro_ids = [distro.get("id", "")] + distro.get("id_like", [])
            if any(value in {"debian", "ubuntu"} for value in distro_ids):
                metadata = DEBIAN_APT_CATALOG.get(item_id)
                if metadata:
                    metadata = dict(metadata)
                    if "ubuntu" in distro_ids:
                        metadata["source_url"] = metadata["source_url"].replace(
                            "packages.debian.org", "packages.ubuntu.com"
                        )
                metadata_manager = "apt" if metadata else None
        if metadata:
            status = "WINGET_CANDIDATE_REVIEW_REQUIRED" if metadata_manager == "winget" else "APT_CANDIDATE_REVIEW_REQUIRED"
        plan_item = {
            "dependency_id": item_id,
            "tier": tier,
            "kind": kind,
            "status": status,
            "package_manager_candidates": managers,
            "package_manager": metadata_manager,
            "package_id": metadata.get("package_id") if metadata else None,
            "install_command": None,
            "source_url": (metadata.get("manifest_url") or metadata.get("source_url")) if metadata else None,
            "source_verification": ("WINGET_MANIFEST_REFERENCE_FOUND" if metadata_manager == "winget" else "DISTRO_REPOSITORY_SEARCH_REFERENCE") if metadata else "NOT_VERIFIED",
            "license": metadata.get("license", "REQUIRES_TARGET_REPOSITORY_REVIEW") if metadata else "NOT_VERIFIED",
            "cost": "NO_PURCHASE_PRICE_DECLARED; RECHECK_BEFORE_INSTALL" if metadata else "NOT_VERIFIED",
            "privilege": metadata.get("installer_scope", "PACKAGE_MANAGER_PRIVILEGE_REQUIRED") if metadata else "NOT_VERIFIED",
            "package_notes": metadata.get("notes") if metadata else None,
            "approval_required": True,
            "blockers": [
                "Candidate manifest/repository metadata and selected installer details must be refreshed before use.",
                "License, cost, privilege and system-change impact require explicit review.",
                "No install command is emitted and no package-manager process is executed.",
            ],
        }
        plan_item["approval_gates"] = build_approval_matrix(plan_item)
        selected.append(plan_item)
    return {
        "schema_version": "1.0",
        "plan_type": "dependency_install_dry_run",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "platform": system,
        "platform_supported": supported,
        "dry_run": True,
        "installation_performed": False,
        "system_configuration_changed": False,
        "ai_video_generation": "PROHIBITED",
        "package_manager_candidates": managers,
        "items": selected,
        "summary": {
            "planned": len(selected),
            "blocked_pending_metadata": sum(
                item["status"] == "PACKAGE_METADATA_REQUIRED" for item in selected
            ),
            "candidates_requiring_review": sum(
                item["status"] in {"WINGET_CANDIDATE_REVIEW_REQUIRED", "APT_CANDIDATE_REVIEW_REQUIRED"}
                for item in selected
            ),
            "unsupported": sum(
                item["status"] == "UNSUPPORTED_PLATFORM" for item in selected
            ),
            "requires_approval": len(selected),
            "ready_to_install": 0,
        },
        "safety_notes": [
            "Dry-run only: no subprocess, installer, network or filesystem mutation is performed.",
            "Only package IDs with a reviewed manifest reference are listed; unknown IDs and all install commands remain blocked.",
            "Administrator access, commercial licenses, payment, accounts, drivers, large models and system configuration require separate explicit approval.",
            "Only Windows and Linux are supported targets; other platforms receive an unsupported result.",
            "AI video-generation software and services are prohibited and are never dependency candidates.",
        ],
    }
