from copy import deepcopy
import json

import pytest

from studio.approval_gates import (
    GATE_DEFINITIONS,
    approval_plan_fingerprint,
    build_approval_matrix,
    evaluate_approval_record,
)


def _item():
    return {
        "dependency_id": "blender",
        "package_manager": "winget",
        "package_id": "BlenderFoundation.Blender",
        "source_url": "https://github.com/microsoft/winget-pkgs",
        "license": "GPL-3.0-or-later",
        "cost": "NO_PURCHASE_PRICE_DECLARED; RECHECK_BEFORE_INSTALL",
        "privilege": "MACHINE_SCOPE_REVIEW_REQUIRED",
        "status": "WINGET_CANDIDATE_REVIEW_REQUIRED",
        "install_command": None,
    }


def _record(item, decision="APPROVED"):
    matrix = build_approval_matrix(item)
    return {
        "plan_fingerprint": matrix["plan_fingerprint"],
        "decisions": [
            {
                "gate_id": gate_id,
                "decision": decision,
                "approver": "reviewer@example.invalid",
                "reason": "Reviewed against current vendor documentation.",
                "recorded_at": "2026-12-21T07:00:00+08:00",
            }
            for gate_id, _, _ in GATE_DEFINITIONS
        ],
    }


def test_matrix_requires_all_seven_gates_and_never_authorizes_install():
    matrix = build_approval_matrix(_item())
    assert len(matrix["required_gates"]) == 7
    assert {gate["gate_id"] for gate in matrix["required_gates"]} == {
        gate_id for gate_id, _, _ in GATE_DEFINITIONS
    }
    assert all(gate["required"] is True for gate in matrix["required_gates"])
    assert all(gate["status"] == "PENDING" for gate in matrix["required_gates"])
    assert matrix["installation_authorized"] is False
    assert matrix["identity_verified"] is False
    assert matrix["approval_record_template"]["plan_fingerprint"] == matrix["plan_fingerprint"]


def test_fingerprint_changes_when_package_or_risk_metadata_changes():
    item = _item()
    original = approval_plan_fingerprint(item)
    changed = deepcopy(item)
    changed["package_id"] = "Different.Package"
    assert approval_plan_fingerprint(changed) != original


def test_missing_decisions_remain_pending():
    item = _item()
    record = _record(item)
    record["decisions"] = record["decisions"][:2]
    result = evaluate_approval_record(item, record)
    assert result["status"] == "PENDING"
    assert len(result["missing_gates"]) == 5
    assert result["installation_authorized"] is False


def test_all_explicit_reviews_complete_but_do_not_authorize_install():
    item = _item()
    result = evaluate_approval_record(item, _record(item))
    assert result["status"] == "REVIEW_COMPLETE_NOT_AUTHORIZED"
    assert result["decisions_recorded"] == 7
    assert result["installation_authorized"] is False
    assert result["identity_verified"] is False
    assert result["external_authorization_required"] is True


def test_rejection_blocks_review_completion():
    item = _item()
    result = evaluate_approval_record(item, _record(item, decision="REJECTED"))
    assert result["status"] == "REJECTED"
    assert len(result["rejected_gates"]) == 7
    assert result["installation_authorized"] is False


def test_plan_change_invalidates_previous_approval_record():
    item = _item()
    record = _record(item)
    item["source_url"] = "https://other.example.org/new-installer"
    result = evaluate_approval_record(item, record)
    assert result["status"] == "STALE_PLAN"
    assert result["installation_authorized"] is False


@pytest.mark.parametrize("mutate, message", [
    (lambda entry: entry.update(approver=""), "approver"),
    (lambda entry: entry.update(reason=""), "reason"),
    (lambda entry: entry.update(recorded_at="not-a-date"), "ISO 8601"),
    (lambda entry: entry.update(recorded_at="2026-12-21T07:00:00"), "timezone"),
    (lambda entry: entry.update(decision="YES"), "APPROVED"),
])
def test_malformed_decisions_are_rejected(mutate, message):
    item = _item()
    record = _record(item)
    mutate(record["decisions"][0])
    with pytest.raises(ValueError, match=message):
        evaluate_approval_record(item, record)


def test_not_applicable_requires_specific_reason():
    item = _item()
    record = _record(item)
    record["decisions"][0]["decision"] = "NOT_APPLICABLE"
    record["decisions"][0]["reason"] = "N/A"
    with pytest.raises(ValueError, match="specific explanation"):
        evaluate_approval_record(item, record)


def test_duplicate_or_unknown_gate_is_rejected():
    item = _item()
    record = _record(item)
    record["decisions"].append(deepcopy(record["decisions"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        evaluate_approval_record(item, record)
    record = _record(item)
    record["decisions"][0]["gate_id"] = "bypass_all"
    with pytest.raises(ValueError, match="unknown gate"):
        evaluate_approval_record(item, record)


def test_cli_parser_accepts_approval_check_inputs():
    from studio.cli import build_parser

    args = build_parser().parse_args(["approval-check", "item.json", "record.json"])
    assert args.command == "approval-check"
    assert args.item == "item.json"
    assert args.record == "record.json"


def test_install_plan_attaches_all_seven_pending_gates():
    from studio.install_plan import build_install_plan

    report = {
        "host": {
            "system": "Linux",
            "package_managers": {"available": [{"name": "apt"}]},
            "linux_distribution": {"id": "ubuntu", "id_like": []},
        },
        "dependencies": {
            "inventory": [{
                "id": "ffmpeg", "tier": "required",
                "kind": "external_tool", "available": False,
            }]
        },
    }
    result = build_install_plan(report)
    item = result["items"][0]
    assert item["install_command"] is None
    assert item["approval_required"] is True
    assert len(item["approval_gates"]["required_gates"]) == 7
    assert item["approval_gates"]["installation_authorized"] is False


def test_cli_accepts_complete_review_but_still_does_not_authorize_install(tmp_path):
    from studio import cli

    item = _item()
    item_path = tmp_path / "item.json"
    record_path = tmp_path / "approval.json"
    item_path.write_text(json.dumps(item), encoding="utf-8")
    record_path.write_text(json.dumps(_record(item)), encoding="utf-8")
    assert cli.main(["approval-check", str(item_path), str(record_path)]) == 0
