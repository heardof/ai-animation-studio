import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio.approval_gates import build_approval_matrix, approval_plan_fingerprint
from studio.install_execution import (
    InstallExecutionPlan,
    build_install_execution_plan,
    execute_install_batch,
    execute_install_item,
    _validate_command,
)


def _item(name="ffmpeg"):
    item = {
        "dependency_id": name,
        "package_manager": "apt",
        "package_id": name,
        "version": "1.0",
        "source_url": "https://packages.example.test/" + name,
        "source_verification": "REPOSITORY_METADATA_REVIEWED",
        "license": "REQUIRES_REVIEW",
        "cost": "NO_PURCHASE_PRICE_DECLARED",
        "privilege": "PACKAGE_MANAGER_PRIVILEGE_REQUIRED",
        "status": "APT_CANDIDATE_REVIEW_REQUIRED",
        "install_command": None,
    }
    item["approval_gates"] = build_approval_matrix(item)
    return item


def _plan(item, **kwargs):
    options = {
        "command": ["fake-installer", "install", item["package_id"]],
        "max_attempts": 2,
    }
    options.update(kwargs)
    return build_install_execution_plan(item, **options)


def _authorization(item, plan, rollback=True):
    return {
        "plan_fingerprint": approval_plan_fingerprint(item),
        "execution_fingerprint": plan.execution_fingerprint,
        "identity_verified": True,
        "installation_authorized": True,
        "rollback_authorized": rollback,
        "approver": "trusted-ci-test",
        "policy_id": "company-install-policy-v1",
        "approved_at": "2026-12-21T00:00:00+00:00",
    }


def _verifier(item, rollback=True):
    return lambda _item, _record, plan: _authorization(item, plan, rollback=rollback)


def _result(code=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


def test_dry_run_is_read_only_and_never_invokes_runner(tmp_path):
    item = _item()
    plan = _plan(item)
    calls = []
    result = execute_install_item(item, plan, root=tmp_path, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "DRY_RUN"
    assert result["installation_performed"] is False
    assert result["identity_verified"] is False
    assert calls == []
    assert not (tmp_path / ".studio").exists()


def test_apply_without_trusted_verifier_is_blocked_before_filesystem_or_command(tmp_path):
    item = _item()
    plan = _plan(item)
    calls = []
    result = execute_install_item(item, plan, root=tmp_path, apply=True,
                                  runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "BLOCKED_TRUSTED_APPROVAL_REQUIRED"
    assert result["installation_performed"] is False
    assert calls == []
    assert not (tmp_path / ".studio").exists()


def test_stale_execution_plan_is_blocked(tmp_path):
    item = _item()
    plan = _plan(item)
    item["version"] = "2.0"
    calls = []
    result = execute_install_item(
        item, plan, authorization_verifier=_verifier(item),
        root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a),
    )
    assert result["status"] == "BLOCKED_STALE_PLAN"
    assert calls == []


@pytest.mark.parametrize("command", [
    ["bash", "-c", "touch unsafe"],
    ["cmd.exe", "/c", "whoami"],
    ["python", "-c", "print('unsafe')"],
    ["pwsh", "-Command", "Write-Host unsafe"],
])
def test_execution_plan_rejects_shell_and_inline_code(command):
    item = _item()
    with pytest.raises(ValueError):
        build_install_execution_plan(item, command)


def test_execution_plan_rejects_unbounded_retries_and_timeouts():
    item = _item()
    with pytest.raises(ValueError):
        _plan(item, max_attempts=4)
    with pytest.raises(ValueError):
        _plan(item, timeout_seconds=0)
    with pytest.raises(ValueError, match="between 1 and 1800"):
        _plan(item, timeout_seconds=1801)
    assert _plan(item).timeout_seconds == 1800
    assert _plan(item, timeout_seconds=1800).timeout_seconds == 1800


def test_success_is_idempotent_and_redacts_secrets_from_ledger_and_logs(tmp_path):
    item = _item()
    plan = _plan(item, command=["fake-installer", "--token", "secret-value", "install"])
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        assert kwargs["shell"] is False
        return _result(0, stdout='{"token": "secret-value", "password": "hunter2"} installed', stderr="authorization: Bearer abc123")

    verifier = _verifier(item)
    first = execute_install_item(item, plan, authorization_verifier=verifier,
                                  root=tmp_path, apply=True, runner=runner)
    second = execute_install_item(item, plan, authorization_verifier=verifier,
                                   root=tmp_path, apply=True, runner=runner)
    assert first["status"] == "SUCCEEDED"
    assert first["attempts"] == 1
    assert "secret-value" not in first["stdout_tail"]
    assert "hunter2" not in first["stdout_tail"]
    assert "abc123" not in first["stderr_tail"]
    assert second["status"] == "SKIPPED_ALREADY_SUCCEEDED"
    assert len(calls) == 1
    ledger = (tmp_path / ".studio/state/install-ledger.json").read_text(encoding="utf-8")
    log = (tmp_path / ".studio/logs/install-execution.jsonl").read_text(encoding="utf-8")
    assert "secret-value" not in ledger + log
    assert "hunter2" not in ledger + log
    assert "[REDACTED]" in ledger + log


def test_retryable_exit_code_retries_and_persists_attempt_count(tmp_path):
    item = _item()
    plan = _plan(item, retryable_exit_codes=(75,))
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return _result(75, stderr="temporary repository lock") if len(calls) == 1 else _result(0)

    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=runner)
    assert result["status"] == "SUCCEEDED"
    assert result["attempts"] == 2
    assert len(calls) == 2


def test_non_retryable_failure_does_not_retry(tmp_path):
    item = _item()
    plan = _plan(item, retryable_exit_codes=(75,))
    calls = []
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True,
                                  runner=lambda *a, **k: calls.append(a) or _result(1, stderr="bad package"))
    assert result["status"] == "FAILED"
    assert result["attempts"] == 1
    assert len(calls) == 1


def test_timeout_is_not_retried_by_default(tmp_path):
    item = _item()
    plan = _plan(item)

    def runner(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"], output="token=abc")

    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=runner)
    assert result["status"] == "TIMED_OUT"
    assert result["attempts"] == 1
    assert "abc" not in result["stdout_tail"]


def test_partial_failure_rolls_back_only_when_trusted_authorization_allows(tmp_path):
    item = _item()
    plan = _plan(item, rollback_command=["fake-installer", "remove", "ffmpeg"],
                 partial_changes_possible=True)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return _result(1, stderr="install failed") if len(calls) == 1 else _result(0, stdout="removed")

    result = execute_install_item(item, plan, authorization_verifier=_verifier(item, rollback=True),
                                  root=tmp_path, apply=True, runner=runner)
    assert result["status"] == "ROLLED_BACK"
    assert result["rollback_performed"] is True
    assert len(calls) == 2


def test_failed_rollback_is_not_reported_as_performed(tmp_path):
    item = _item()
    plan = _plan(item, rollback_command=["fake-installer", "remove", "ffmpeg"],
                 partial_changes_possible=True)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return _result(1) if len(calls) == 1 else _result(2, stderr="rollback incomplete")

    result = execute_install_item(item, plan, authorization_verifier=_verifier(item, rollback=True),
                                  root=tmp_path, apply=True, runner=runner)
    assert result["status"] == "ROLLBACK_FAILED"
    assert result["rollback_attempted"] is True
    assert result["rollback_performed"] is False
    assert result["rollback_status"] == "FAILED"
    assert len(calls) == 2


def test_rollback_is_not_run_without_explicit_rollback_authorization(tmp_path):
    item = _item()
    plan = _plan(item, rollback_command=["fake-installer", "remove", "ffmpeg"],
                 partial_changes_possible=True)
    calls = []
    result = execute_install_item(item, plan,
                                  authorization_verifier=_verifier(item, rollback=False),
                                  root=tmp_path, apply=True,
                                  runner=lambda command, **kwargs: calls.append(command) or _result(1))
    assert result["status"] == "FAILED_ROLLBACK_NOT_AUTHORIZED"
    assert result["rollback_performed"] is False
    assert len(calls) == 1


def test_partial_failure_without_rollback_is_reported_not_hidden(tmp_path):
    item = _item()
    plan = _plan(item, partial_changes_possible=True)
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=lambda *a, **k: _result(1))
    assert result["status"] == "FAILED_ROLLBACK_UNAVAILABLE"


def test_batch_failure_isolated_and_later_items_continue(tmp_path):
    first = _item("package-a")
    second = _item("package-b")
    entries = [
        {"plan_item": first, "execution_plan": _plan(first)},
        {"plan_item": second, "execution_plan": _plan(second)},
    ]
    calls = []

    def verifier(item, record, plan):
        return _authorization(item, plan)

    def runner(command, **kwargs):
        calls.append(command)
        return _result(1) if command[-1] == "package-a" else _result(0)

    result = execute_install_batch(entries, authorization_verifier=verifier, root=tmp_path,
                                   apply=True, runner=runner)
    assert result["summary"]["failure_isolation"] is True
    assert [item["status"] for item in result["results"]] == ["FAILED", "SUCCEEDED"]
    assert len(calls) == 2


def test_batch_can_stop_after_first_failure(tmp_path):
    first = _item("package-a")
    second = _item("package-b")
    entries = [
        {"plan_item": first, "execution_plan": _plan(first)},
        {"plan_item": second, "execution_plan": _plan(second)},
    ]
    calls = []
    result = execute_install_batch(
        entries, authorization_verifier=lambda item, _, plan: _authorization(item, plan),
        root=tmp_path, apply=True, runner=lambda command, **kwargs: calls.append(command) or _result(1),
        stop_on_failure=True,
    )
    assert [item["status"] for item in result["results"]] == ["FAILED", "SKIPPED_AFTER_FAILURE"]
    assert len(calls) == 1


def test_existing_ledger_lock_blocks_concurrent_execution(tmp_path):
    item = _item()
    plan = _plan(item)
    lock = tmp_path / ".studio/state/install-ledger.json.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("held", encoding="utf-8")
    calls = []
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "LOCKED"
    assert calls == []


def test_corrupt_ledger_fails_closed_without_running_command(tmp_path):
    item = _item()
    plan = _plan(item)
    ledger = tmp_path / ".studio/state/install-ledger.json"
    ledger.parent.mkdir(parents=True)
    ledger.write_text("{not-json", encoding="utf-8")
    calls = []
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "LEDGER_OR_EXECUTION_ERROR"
    assert calls == []
    assert ledger.read_text(encoding="utf-8") == "{not-json"


def test_symlinked_state_directory_is_rejected(tmp_path):
    item = _item()
    plan = _plan(item)
    outside = tmp_path / "outside"
    outside.mkdir()
    studio = tmp_path / ".studio"
    try:
        studio.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable")
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=lambda *a, **k: _result(0))
    assert result["status"] == "BLOCKED_UNSAFE_STATE_PATH"
    assert not list(outside.iterdir())


def test_running_ledger_entry_requires_manual_reconciliation(tmp_path):
    item = _item()
    plan = _plan(item)
    key = plan.idempotency_key
    ledger = tmp_path / ".studio/state/install-ledger.json"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(json.dumps({
        "schema_version": "1.0",
        "items": {key: {"status": "RUNNING", "attempts": 1, "idempotency_key": key}},
    }), encoding="utf-8")
    calls = []
    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "INTERRUPTED_REQUIRES_REVIEW"
    assert calls == []


def test_install_plan_requires_current_approval_fingerprint():
    item = _item()
    item["approval_gates"]["plan_fingerprint"] = "stale"
    with pytest.raises(ValueError, match="current approval-gate fingerprint"):
        build_install_execution_plan(item, ["fake-installer", "install"])


def test_verifier_cannot_mutate_plan_after_fingerprint_check(tmp_path):
    item = _item()
    plan = _plan(item)
    calls = []

    def mutating_verifier(current_item, _record, execution_plan):
        authorization = _authorization(current_item, execution_plan)
        current_item["version"] = "tampered-after-review"
        return authorization

    result = execute_install_item(
        item, plan, authorization_verifier=mutating_verifier,
        root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a),
    )
    assert result["status"] == "BLOCKED_STALE_PLAN"
    assert calls == []
    assert not (tmp_path / ".studio").exists()


def test_authorization_is_bound_to_exact_command_not_only_package_plan(tmp_path):
    item = _item()
    approved_plan = _plan(item, command=["fake-installer", "install", "ffmpeg"])
    altered_plan = _plan(item, command=["different-installer", "install", "ffmpeg"])
    calls = []
    verifier = lambda _item, _record, _plan: _authorization(item, approved_plan)
    result = execute_install_item(item, altered_plan, authorization_verifier=verifier,
                                  root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "BLOCKED_TRUSTED_APPROVAL_REQUIRED"
    assert calls == []
    assert not (tmp_path / ".studio").exists()


def test_cli_builds_dry_run_execution_plan_without_running_installer(tmp_path, capsys):
    from studio import cli

    item = _item()
    item_path = tmp_path / "item.json"
    command_path = tmp_path / "command.json"
    item_path.write_text(json.dumps(item), encoding="utf-8")
    command_path.write_text(json.dumps(["fake-installer", "install", "ffmpeg"]), encoding="utf-8")
    assert cli.main(["install-execution-plan", str(item_path), str(command_path)]) == 0
    output = capsys.readouterr().out
    assert '"dry_run": true' in output
    assert '"installation_authorized": false' in output
    assert '"shell": false' in output
    assert '"timeout_seconds": 1800.0' in output


def test_cli_execution_plan_rejects_shell_command(tmp_path, capsys):
    from studio import cli

    item_path = tmp_path / "item.json"
    command_path = tmp_path / "command.json"
    item_path.write_text(json.dumps(_item()), encoding="utf-8")
    command_path.write_text(json.dumps(["bash", "-c", "unsafe"]), encoding="utf-8")
    assert cli.main(["install-execution-plan", str(item_path), str(command_path)]) == 1
    assert "INVALID_EXECUTION_PLAN" in capsys.readouterr().out


def test_json_quoted_secret_values_are_redacted():
    from studio.install_execution import _redact_text

    redacted = _redact_text('{"token": "sensitive-token", "password": "sensitive-password"}')
    assert "sensitive-token" not in redacted
    assert "sensitive-password" not in redacted
    assert "[REDACTED]" in redacted


@pytest.mark.parametrize("command", [
    ["python3.12", "-c", "print(1)"],
    ["py.exe", "-c", "print(1)"],
    ["pythonw.exe", "-c", "print(1)"],
])
def test_python_launcher_variants_reject_inline_code(command):
    with pytest.raises(ValueError, match="cannot execute inline Python code"):
        _validate_command(command, "Install command")


@pytest.mark.parametrize("command", [
    ["setup.bat", "install"],
    [r"C:\\Windows\\Temp\\setup.cmd", "install"],
])
def test_windows_command_scripts_are_rejected_even_with_shell_false(command):
    with pytest.raises(ValueError, match="cannot invoke Windows command scripts"):
        _validate_command(command, "Install command")


def test_execution_plan_dataclass_cannot_bypass_command_validation():
    item = _item()
    valid = _plan(item)
    with pytest.raises(ValueError, match="cannot invoke a command shell"):
        InstallExecutionPlan(
            dependency_id=valid.dependency_id,
            plan_fingerprint=valid.plan_fingerprint,
            command=("bash", "-c", "unsafe"),
            rollback_command=None,
            timeout_seconds=valid.timeout_seconds,
            max_attempts=valid.max_attempts,
            retryable_exit_codes=valid.retryable_exit_codes,
            retry_timeouts=False,
            partial_changes_possible=False,
        )


def test_rollback_launch_failure_is_reported_as_attempted_not_performed(tmp_path):
    item = _item()
    plan = _plan(item, rollback_command=["fake-installer", "remove", "ffmpeg"],
                 partial_changes_possible=True)
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        if len(calls) == 1:
            return _result(1, stderr="install failed")
        raise OSError("rollback executable unavailable")

    result = execute_install_item(item, plan, authorization_verifier=_verifier(item),
                                  root=tmp_path, apply=True, runner=runner)
    assert result["status"] == "ROLLBACK_FAILED"
    assert result["rollback_attempted"] is True
    assert result["rollback_performed"] is False
    assert len(calls) == 2


@pytest.mark.parametrize("field,value", [
    ("approver", ""),
    ("policy_id", ""),
    ("approved_at", "2026-12-21T00:00:00"),
    ("approved_at", "not-a-timestamp"),
])
def test_trusted_authorization_requires_auditable_identity_policy_and_timezone(field, value, tmp_path):
    item = _item()
    plan = _plan(item)

    def verifier(_item, _record, execution_plan):
        authorization = _authorization(item, execution_plan)
        authorization[field] = value
        return authorization

    calls = []
    result = execute_install_item(item, plan, authorization_verifier=verifier,
                                  root=tmp_path, apply=True, runner=lambda *a, **k: calls.append(a))
    assert result["status"] == "BLOCKED_TRUSTED_APPROVAL_REQUIRED"
    assert calls == []
    assert not (tmp_path / ".studio").exists()
