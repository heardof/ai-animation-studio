"""Conservative per-item approval gates for dependency installation plans.

This module records review completeness only. It cannot authenticate an approver
or authorize an installation; the install planner remains dry-run-only.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime


GATE_DEFINITIONS = (
    ("administrator_privilege", "Administrator privilege and install scope",
     "Confirm whether elevation, machine scope, or package-manager privilege is required."),
    ("commercial_license", "License and commercial-use terms",
     "Review the selected package/installer license, redistribution and intended-use rights."),
    ("payment", "Payment and usage costs",
     "Confirm purchase, subscription, credit consumption and any recurring charges."),
    ("account", "Account, login and activation",
     "Confirm whether account registration, login, activation or telemetry consent is required."),
    ("driver", "Driver installation or replacement",
     "Confirm whether graphics, audio, device or other drivers will be installed or changed."),
    ("large_model", "Large model download and usage",
     "Confirm whether model weights, large datasets or separately licensed model assets are involved."),
    ("system_configuration", "System configuration changes",
     "Review PATH, registry, services, file associations, environment variables and other host changes."),
)
VALID_DECISIONS = {"APPROVED", "NOT_APPLICABLE", "REJECTED"}
FINGERPRINT_FIELDS = (
    "dependency_id", "package_manager", "package_id", "version", "source_url",
    "source_verification", "license", "cost", "privilege", "status", "install_command",
)


def approval_plan_fingerprint(plan_item):
    """Bind decisions to the exact package/source/risk data being reviewed."""
    if not isinstance(plan_item, dict):
        raise ValueError("Install plan item must be a JSON object")
    payload = {key: plan_item.get(key) for key in FINGERPRINT_FIELDS}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_approval_matrix(plan_item):
    """Return all seven mandatory review gates in an unapproved state."""
    fingerprint = approval_plan_fingerprint(plan_item)
    gates = [
        {
            "gate_id": gate_id,
            "title": title,
            "required": True,
            "applicability": "UNKNOWN_REQUIRES_EXPLICIT_REVIEW",
            "status": "PENDING",
            "reason": reason,
        }
        for gate_id, title, reason in GATE_DEFINITIONS
    ]
    return {
        "schema_version": "1.0",
        "plan_fingerprint": fingerprint,
        "review_status": "PENDING",
        "required_gates": gates,
        "installation_authorized": False,
        "identity_verified": False,
        "external_authorization_required": True,
        "approval_record_template": {
            "plan_fingerprint": fingerprint,
            "decisions": [
                {
                    "gate_id": gate["gate_id"],
                    "decision": "",
                    "approver": "",
                    "reason": "",
                    "recorded_at": "",
                }
                for gate in gates
            ],
        },
        "safety_note": "A complete review record is not an installation authorization; approver identity and policy authorization require an external trusted workflow.",
    }


def evaluate_approval_record(plan_item, approval_record):
    """Validate a per-item approval record without granting install permission."""
    fingerprint = approval_plan_fingerprint(plan_item)
    if not isinstance(approval_record, dict):
        raise ValueError("Approval record must be a JSON object")
    if approval_record.get("plan_fingerprint") != fingerprint:
        return {
            "schema_version": "1.0",
            "status": "STALE_PLAN",
            "plan_fingerprint": fingerprint,
            "installation_authorized": False,
            "identity_verified": False,
            "external_authorization_required": True,
            "error": "Approval record does not match the current install plan item.",
        }
    raw_decisions = approval_record.get("decisions")
    if not isinstance(raw_decisions, list):
        raise ValueError("Approval record decisions must be a list")
    required = {gate_id for gate_id, _, _ in GATE_DEFINITIONS}
    decisions = {}
    for entry in raw_decisions:
        if not isinstance(entry, dict):
            raise ValueError("Each approval decision must be an object")
        gate_id = entry.get("gate_id")
        if not isinstance(gate_id, str) or gate_id not in required:
            raise ValueError("Approval record contains an unknown gate")
        if gate_id in decisions:
            raise ValueError("Approval record contains a duplicate gate")
        decision = entry.get("decision")
        if not isinstance(decision, str) or decision not in VALID_DECISIONS:
            raise ValueError("Each gate decision must be APPROVED, NOT_APPLICABLE or REJECTED")
        approver = entry.get("approver")
        reason = entry.get("reason")
        recorded_at = entry.get("recorded_at")
        if not isinstance(approver, str) or not approver.strip():
            raise ValueError("Every gate decision requires an approver identifier")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Every gate decision requires a review reason")
        if not isinstance(recorded_at, str) or not recorded_at.strip():
            raise ValueError("Every gate decision requires a timestamp")
        try:
            parsed = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Approval timestamp must be ISO 8601") from exc
        if parsed.tzinfo is None:
            raise ValueError("Approval timestamp must include a timezone")
        if decision == "NOT_APPLICABLE" and len(reason.strip()) < 8:
            raise ValueError("NOT_APPLICABLE requires a specific explanation")
        decisions[gate_id] = decision
    missing = sorted(required - set(decisions))
    rejected = sorted(gate_id for gate_id, value in decisions.items() if value == "REJECTED")
    if rejected:
        status = "REJECTED"
    elif missing:
        status = "PENDING"
    else:
        status = "REVIEW_COMPLETE_NOT_AUTHORIZED"
    return {
        "schema_version": "1.0",
        "status": status,
        "plan_fingerprint": fingerprint,
        "decisions_recorded": len(decisions),
        "required_decisions": len(required),
        "missing_gates": missing,
        "rejected_gates": rejected,
        "installation_authorized": False,
        "identity_verified": False,
        "external_authorization_required": True,
        "safety_note": "Approval records are user-supplied evidence only; identity and policy authorization are not authenticated by this local command.",
    }
