"""Safe, read-only dependency installation planning.

This module deliberately does not execute package-manager commands. Unknown package
identifiers, source URLs, license terms, costs and privilege requirements remain
explicit review blockers instead of being guessed.
"""
from __future__ import annotations

from datetime import datetime, timezone


SUPPORTED_PLATFORMS = {"Windows", "Linux"}
TIER_ORDER = {"required": 0, "recommended": 1, "optional": 2}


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
        selected.append({
            "dependency_id": item_id,
            "tier": tier,
            "kind": kind,
            "status": status,
            "package_manager_candidates": managers,
            "package_id": None,
            "install_command": None,
            "source_url": None,
            "source_verification": "NOT_VERIFIED",
            "license": "NOT_VERIFIED",
            "cost": "NOT_VERIFIED",
            "privilege": "NOT_VERIFIED",
            "system_changes": "NOT_ASSESSED",
            "approval_required": True,
            "blockers": [
                "Verified package identifier and official source metadata are required.",
                "License, cost, privilege and system-change impact require review.",
            ],
        })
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
            "unsupported": sum(
                item["status"] == "UNSUPPORTED_PLATFORM" for item in selected
            ),
            "requires_approval": len(selected),
            "ready_to_install": 0,
        },
        "safety_notes": [
            "Dry-run only: no subprocess, installer, network or filesystem mutation is performed.",
            "No package IDs or install commands are guessed.",
            "Administrator access, commercial licenses, payment, accounts, drivers, large models and system configuration require separate explicit approval.",
            "Only Windows and Linux are supported targets; other platforms receive an unsupported result.",
            "AI video-generation software and services are prohibited and are never dependency candidates.",
        ],
    }
