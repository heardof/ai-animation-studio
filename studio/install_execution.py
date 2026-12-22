"""Safe, idempotent installation execution primitives.

Execution is disabled unless a trusted external approval verifier confirms both
approver identity and policy authorization for the current plan fingerprint.
The local approval-check command intentionally cannot satisfy this boundary.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .approval_gates import approval_plan_fingerprint
from .util import decode_output, decoded


SHELL_EXECUTABLES = {
    "sh", "bash", "dash", "zsh", "fish", "cmd", "cmd.exe",
    "powershell", "powershell.exe", "pwsh", "pwsh.exe",
}
SECRET_FLAGS = {
    "--token", "--password", "--passwd", "--api-key", "--apikey",
    "--secret", "--authorization",
}
SECRET_PATTERN = re.compile(
    r"""(?i)(token|password|passwd|api[_-]?key|secret|authorization)(["']?\s*[:=]\s*["']?|\s+)([^"'\s,;}]+)"""
)
AUTH_PATTERN = re.compile(
    r"""(?i)(authorization["']?\s*[:=]\s*)(?:(?:Bearer|Basic)\s+)?[^\s,;}]+"""
)
MAX_OUTPUT_CHARS = 4000
MAX_EVENTS = 100


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _redact_text(value):
    text = str(value or "")
    text = AUTH_PATTERN.sub(lambda match: match.group(1) + "[REDACTED]", text)
    return SECRET_PATTERN.sub(lambda match: match.group(1) + match.group(2) + "[REDACTED]", text)


def _redact_command(command):
    redacted = []
    redact_next = False
    for argument in command:
        value = str(argument)
        if redact_next:
            redacted.append("[REDACTED]")
            redact_next = False
            continue
        redacted.append(_redact_text(value))
        if value.lower() in SECRET_FLAGS or value.lower().split("=", 1)[0] in SECRET_FLAGS:
            if "=" not in value:
                redact_next = True
    return redacted


def _validate_command(command, label):
    if not isinstance(command, (list, tuple)) or not command:
        raise ValueError(label + " must be a non-empty argument list")
    if any(not isinstance(arg, str) or not arg for arg in command):
        raise ValueError(label + " arguments must be non-empty strings")
    executable = re.split(r"[\\/]", command[0])[-1].lower()
    if executable in SHELL_EXECUTABLES:
        raise ValueError(label + " cannot invoke a command shell")
    # Windows may route .bat/.cmd launch through cmd.exe even with shell=False.
    if executable.endswith((".bat", ".cmd")):
        raise ValueError(label + " cannot invoke Windows command scripts")
    lower_args = [arg.lower() for arg in command[1:]]
    python_launcher = bool(re.fullmatch(r"(?:pythonw?|py|pypy\d*(?:\.\d+)?)(?:\d+(?:\.\d+)*)?(?:\.exe)?", executable))
    if python_launcher and "-c" in lower_args:
        raise ValueError(label + " cannot execute inline Python code")
    if executable in {"node", "node.exe", "ruby", "ruby.exe", "perl", "perl.exe"} and any(
        flag in lower_args for flag in ("-e", "--eval")
    ):
        raise ValueError(label + " cannot execute inline script code")
    return tuple(command)


@dataclass(frozen=True)
class InstallExecutionPlan:
    dependency_id: str
    plan_fingerprint: str
    command: tuple[str, ...]
    rollback_command: tuple[str, ...] | None
    timeout_seconds: float
    max_attempts: int
    retryable_exit_codes: tuple[int, ...]
    retry_timeouts: bool
    partial_changes_possible: bool

    def __post_init__(self):
        if not isinstance(self.dependency_id, str) or not self.dependency_id.strip():
            raise ValueError("dependency_id must be a non-empty string")
        if not isinstance(self.plan_fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", self.plan_fingerprint):
            raise ValueError("plan_fingerprint must be a SHA-256 hex digest")
        object.__setattr__(self, "command", _validate_command(self.command, "Install command"))
        if self.rollback_command is not None:
            object.__setattr__(self, "rollback_command", _validate_command(self.rollback_command, "Rollback command"))
        if isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, (int, float)):
            raise ValueError("timeout_seconds must be numeric")
        if not math.isfinite(float(self.timeout_seconds)) or not 1 <= float(self.timeout_seconds) <= 1800:
            raise ValueError("timeout_seconds must be between 1 and 1800")
        if isinstance(self.max_attempts, bool) or not isinstance(self.max_attempts, int) or not 1 <= self.max_attempts <= 3:
            raise ValueError("max_attempts must be between 1 and 3")
        if not isinstance(self.retry_timeouts, bool) or not isinstance(self.partial_changes_possible, bool):
            raise ValueError("retry_timeouts and partial_changes_possible must be booleans")
        if not isinstance(self.retryable_exit_codes, (list, tuple, set)):
            raise ValueError("retryable_exit_codes must be a collection")
        codes = tuple(sorted(set(self.retryable_exit_codes)))
        if any(isinstance(code, bool) or not isinstance(code, int) or not 1 <= code <= 255 for code in codes):
            raise ValueError("retryable exit codes must be integers from 1 to 255")
        object.__setattr__(self, "retryable_exit_codes", codes)
        object.__setattr__(self, "timeout_seconds", float(self.timeout_seconds))

    @property
    def idempotency_key(self):
        payload = {
            "dependency_id": self.dependency_id,
            "plan_fingerprint": self.plan_fingerprint,
            "command": list(self.command),
            "rollback_command": list(self.rollback_command) if self.rollback_command else None,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @property
    def execution_fingerprint(self):
        payload = {
            "idempotency_key": self.idempotency_key,
            "timeout_seconds": self.timeout_seconds,
            "max_attempts": self.max_attempts,
            "retryable_exit_codes": list(self.retryable_exit_codes),
            "retry_timeouts": self.retry_timeouts,
            "partial_changes_possible": self.partial_changes_possible,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self):
        return {
            "schema_version": "1.0",
            "plan_type": "guarded_install_execution",
            "dependency_id": self.dependency_id,
            "plan_fingerprint": self.plan_fingerprint,
            "idempotency_key": self.idempotency_key,
            "execution_fingerprint": self.execution_fingerprint,
            "command": _redact_command(self.command),
            "rollback_command": _redact_command(self.rollback_command) if self.rollback_command else None,
            "timeout_seconds": self.timeout_seconds,
            "max_attempts": self.max_attempts,
            "retryable_exit_codes": list(self.retryable_exit_codes),
            "retry_timeouts": self.retry_timeouts,
            "partial_changes_possible": self.partial_changes_possible,
            "dry_run": True,
            "installation_authorized": False,
            "identity_verified": False,
            "trusted_authorization_required": True,
            "shell": False,
            "ai_video_generation": "PROHIBITED",
        }


def build_install_execution_plan(
    plan_item,
    command,
    rollback_command=None,
    timeout_seconds=1800,
    max_attempts=2,
    retryable_exit_codes=(75, 111, 120),
    retry_timeouts=False,
    partial_changes_possible=False,
):
    """Build a deterministic execution plan without filesystem or host changes."""
    if not isinstance(plan_item, dict):
        raise ValueError("Install plan item must be a JSON object")
    dependency_id = plan_item.get("dependency_id")
    if not isinstance(dependency_id, str) or not dependency_id.strip():
        raise ValueError("Install plan item requires a dependency_id")
    fingerprint = approval_plan_fingerprint(plan_item)
    gates = plan_item.get("approval_gates")
    if not isinstance(gates, dict) or gates.get("plan_fingerprint") != fingerprint:
        raise ValueError("Install plan item is missing a current approval-gate fingerprint")
    command_args = _validate_command(command, "Install command")
    rollback_args = _validate_command(rollback_command, "Rollback command") if rollback_command is not None else None
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
        raise ValueError("timeout_seconds must be numeric")
    if not math.isfinite(float(timeout_seconds)) or not 1 <= float(timeout_seconds) <= 1800:
        raise ValueError("timeout_seconds must be between 1 and 1800")
    if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 3:
        raise ValueError("max_attempts must be between 1 and 3")
    if not isinstance(retryable_exit_codes, (list, tuple, set)):
        raise ValueError("retryable_exit_codes must be a collection of integers")
    codes = tuple(sorted(set(retryable_exit_codes)))
    if any(isinstance(code, bool) or not isinstance(code, int) or not 1 <= code <= 255 for code in codes):
        raise ValueError("retryable exit codes must be integers from 1 to 255")
    if not isinstance(retry_timeouts, bool) or not isinstance(partial_changes_possible, bool):
        raise ValueError("retry_timeouts and partial_changes_possible must be booleans")
    return InstallExecutionPlan(
        dependency_id=dependency_id,
        plan_fingerprint=fingerprint,
        command=command_args,
        rollback_command=rollback_args,
        timeout_seconds=float(timeout_seconds),
        max_attempts=max_attempts,
        retryable_exit_codes=codes,
        retry_timeouts=retry_timeouts,
        partial_changes_possible=partial_changes_possible,
    )


def _safe_state_paths(root):
    root_input = Path(root).expanduser()
    if root_input.is_symlink():
        raise ValueError("Project root cannot be a symlink")
    project_root = root_input.resolve()
    if not project_root.exists() or not project_root.is_dir():
        raise ValueError("Project root must be an existing directory")
    studio = project_root / ".studio"
    state_dir = studio / "state"
    log_dir = studio / "logs"
    ledger = state_dir / "install-ledger.json"
    log_file = log_dir / "install-execution.jsonl"
    for path in (studio, state_dir, log_dir, ledger, log_file, ledger.with_suffix(".json.lock")):
        if path.is_symlink():
            raise ValueError("Install state paths cannot contain symlinks")
        try:
            path.resolve(strict=False).relative_to(project_root)
        except ValueError as exc:
            raise ValueError("Install state paths must remain inside the project root") from exc
    return project_root, studio, state_dir, log_dir, ledger, log_file, ledger.with_suffix(".json.lock")


def _load_ledger(path):
    if not path.exists():
        return {"schema_version": "1.0", "items": {}}
    if not path.is_file() or path.is_symlink():
        raise ValueError("Install ledger must be a regular file")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("Install ledger is unreadable or corrupt") from exc
    if not isinstance(data, dict) or data.get("schema_version") != "1.0" or not isinstance(data.get("items"), dict):
        raise ValueError("Install ledger has an unsupported schema")
    return data


def _write_ledger(path, data):
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    handle = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(path.parent),
        prefix=path.name + ".", suffix=".tmp", delete=False,
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temp_path), str(path))
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _append_log(path, event):
    if path.exists() and (path.is_symlink() or not path.is_file()):
        raise ValueError("Install execution log must be a regular file")
    line = json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"
    flags = os.O_CREAT | os.O_APPEND | os.O_WRONLY
    fd = os.open(str(path), flags, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def _event(plan, status, attempt=None, command=None, returncode=None, stdout="", stderr="", error=None):
    return {
        "timestamp": _utc_now(),
        "dependency_id": plan.dependency_id,
        "idempotency_key": plan.idempotency_key,
        "status": status,
        "attempt": attempt,
        "command": _redact_command(command) if command else None,
        "returncode": returncode,
        "stdout_tail": _redact_text(stdout)[-MAX_OUTPUT_CHARS:],
        "stderr_tail": _redact_text(stderr)[-MAX_OUTPUT_CHARS:],
        "error": _redact_text(error) if error else None,
    }


def _persist_event(ledger, entry, ledger_path, log_path, event):
    entry.setdefault("events", []).append(event)
    entry["events"] = entry["events"][-MAX_EVENTS:]
    ledger["items"][entry["idempotency_key"]] = entry
    _write_ledger(ledger_path, ledger)
    try:
        _append_log(log_path, event)
    except OSError as exc:
        entry["log_write_warning"] = _redact_text(exc)
        ledger["items"][entry["idempotency_key"]] = entry
        _write_ledger(ledger_path, ledger)


def _blocked(plan, status, error):
    return {
        "schema_version": "1.0",
        "status": status,
        "dependency_id": plan.dependency_id,
        "idempotency_key": plan.idempotency_key,
        "execution_fingerprint": plan.execution_fingerprint,
        "error": _redact_text(error),
        "installation_performed": False,
        "installation_attempted": False,
        "rollback_performed": False,
        "installation_authorized": False,
        "identity_verified": False,
        "ai_video_generation": "PROHIBITED",
    }


def _verify_authorization(plan_item, plan, approval_record, verifier):
    if verifier is None:
        return None, "No trusted external approval verifier is configured."
    try:
        authorization = verifier(plan_item, approval_record, plan)
    except Exception as exc:
        return None, "Trusted approval verification failed: " + _redact_text(exc)
    if not isinstance(authorization, dict):
        return None, "Trusted verifier did not return an authorization object."
    if authorization.get("plan_fingerprint") != plan.plan_fingerprint:
        return None, "Trusted authorization does not match the current plan fingerprint."
    if authorization.get("execution_fingerprint") != plan.execution_fingerprint:
        return None, "Trusted authorization does not match the exact execution command and policy."
    if authorization.get("identity_verified") is not True:
        return None, "Approver identity is not verified."
    if authorization.get("installation_authorized") is not True:
        return None, "Installation policy authorization is not granted."
    approver = authorization.get("approver")
    policy_id = authorization.get("policy_id")
    approved_at = authorization.get("approved_at")
    if not isinstance(approver, str) or not approver.strip():
        return None, "Trusted authorization is missing the verified approver identifier."
    if not isinstance(policy_id, str) or not policy_id.strip():
        return None, "Trusted authorization is missing the policy identifier."
    if not isinstance(approved_at, str):
        return None, "Trusted authorization is missing a timezone-aware approval timestamp."
    try:
        parsed_at = datetime.fromisoformat(approved_at.replace("Z", "+00:00"))
    except ValueError:
        return None, "Trusted authorization approval timestamp is invalid."
    if parsed_at.tzinfo is None or parsed_at.utcoffset() is None:
        return None, "Trusted authorization approval timestamp must include a timezone."
    return authorization, None


def execute_install_item(
    plan_item,
    execution_plan,
    approval_record=None,
    authorization_verifier=None,
    root=".",
    apply=False,
    runner=subprocess.run,
):
    """Execute one item only after trusted identity/policy authorization.

    Dry-run and blocked calls do not create state files or run subprocesses.
    The verifier is an application-owned trust boundary, not a user-supplied flag.
    """
    if not isinstance(execution_plan, InstallExecutionPlan):
        raise ValueError("execution_plan must be built by build_install_execution_plan")
    fingerprint = approval_plan_fingerprint(plan_item)
    if fingerprint != execution_plan.plan_fingerprint:
        return _blocked(execution_plan, "BLOCKED_STALE_PLAN", "Execution plan no longer matches the install item.")
    if not apply:
        return {
            **execution_plan.to_dict(),
            "status": "DRY_RUN",
            "installation_performed": False,
            "rollback_performed": False,
        }
    authorization, auth_error = _verify_authorization(
        plan_item, execution_plan, approval_record, authorization_verifier
    )
    if auth_error:
        return _blocked(execution_plan, "BLOCKED_TRUSTED_APPROVAL_REQUIRED", auth_error)
    # A verifier is an extension boundary; reject mutation of the reviewed item.
    if approval_plan_fingerprint(plan_item) != execution_plan.plan_fingerprint:
        return _blocked(execution_plan, "BLOCKED_STALE_PLAN",
                        "Install plan changed during trusted authorization verification.")

    try:
        project_root, studio, state_dir, log_dir, ledger_path, log_path, lock_path = _safe_state_paths(root)
        studio.mkdir(exist_ok=True)
        state_dir.mkdir(exist_ok=True)
        log_dir.mkdir(exist_ok=True)
    except (OSError, ValueError) as exc:
        return _blocked(execution_plan, "BLOCKED_UNSAFE_STATE_PATH", exc)

    try:
        lock_fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return _blocked(execution_plan, "LOCKED", "Another installation execution holds the project ledger lock.")
    except OSError as exc:
        return _blocked(execution_plan, "BLOCKED_LOCK_ERROR", exc)

    try:
        try:
            os.write(lock_fd, json.dumps({"pid": os.getpid(), "created_at": _utc_now()}).encode("utf-8"))
        finally:
            os.close(lock_fd)
        ledger = _load_ledger(ledger_path)
        key = execution_plan.idempotency_key
        previous = ledger["items"].get(key, {})
        previous_status = previous.get("status")
        if previous_status == "SUCCEEDED":
            return {
                "schema_version": "1.0", "status": "SKIPPED_ALREADY_SUCCEEDED",
                "dependency_id": execution_plan.dependency_id, "idempotency_key": key,
                "attempts": previous.get("attempts", 0), "installation_performed": False,
                "installation_attempted": False, "execution_fingerprint": execution_plan.execution_fingerprint,
                "rollback_performed": False, "installation_authorized": True,
                "identity_verified": True, "ai_video_generation": "PROHIBITED",
            }
        if previous_status == "RUNNING":
            return _blocked(execution_plan, "INTERRUPTED_REQUIRES_REVIEW",
                            "A prior process stopped while this item was RUNNING; manual reconciliation is required.")
        attempts = int(previous.get("attempts", 0))
        if attempts >= execution_plan.max_attempts:
            return _blocked(execution_plan, "RETRY_LIMIT_REACHED", "The configured total attempt limit has been reached.")
        entry = {
            "dependency_id": execution_plan.dependency_id,
            "idempotency_key": key,
            "plan_fingerprint": execution_plan.plan_fingerprint,
            "status": "PENDING",
            "attempts": attempts,
            "updated_at": _utc_now(),
            "events": list(previous.get("events", [])),
        }
        last_stdout = ""
        last_stderr = ""
        last_error = None
        final_status = "FAILED"
        returncode = None

        while attempts < execution_plan.max_attempts:
            attempts += 1
            entry.update({"status": "RUNNING", "attempts": attempts, "updated_at": _utc_now()})
            start_event = _event(execution_plan, "ATTEMPT_STARTED", attempts, execution_plan.command)
            _persist_event(ledger, entry, ledger_path, log_path, start_event)
            try:
                completed = decoded(runner(
                    list(execution_plan.command),
                    cwd=str(project_root),
                    shell=False,
                    check=False,
                    capture_output=True,
                    timeout=execution_plan.timeout_seconds,
                ))
                returncode = completed.returncode
                last_stdout = completed.stdout or ""
                last_stderr = completed.stderr or ""
                if returncode == 0:
                    final_status = "SUCCEEDED"
                    break
                final_status = "FAILED"
                if returncode in execution_plan.retryable_exit_codes and attempts < execution_plan.max_attempts:
                    entry.update({"status": "RETRY_PENDING", "attempts": attempts, "updated_at": _utc_now()})
                    retry_event = _event(execution_plan, "RETRY_PENDING", attempts, execution_plan.command,
                                         returncode, last_stdout, last_stderr)
                    _persist_event(ledger, entry, ledger_path, log_path, retry_event)
                    continue
                break
            except subprocess.TimeoutExpired as exc:
                last_stdout = decode_output(exc.stdout)
                last_stderr = decode_output(exc.stderr)
                last_error = "Command timed out after {} seconds".format(execution_plan.timeout_seconds)
                final_status = "TIMED_OUT"
                if execution_plan.retry_timeouts and attempts < execution_plan.max_attempts:
                    entry.update({"status": "RETRY_PENDING", "attempts": attempts, "updated_at": _utc_now()})
                    retry_event = _event(execution_plan, "RETRY_PENDING_TIMEOUT", attempts,
                                         execution_plan.command, stdout=last_stdout,
                                         stderr=last_stderr, error=last_error)
                    _persist_event(ledger, entry, ledger_path, log_path, retry_event)
                    continue
                break
            except OSError as exc:
                last_error = _redact_text(exc)
                final_status = "FAILED"
                break

        rollback_attempted = False
        rollback_performed = False
        rollback_status = None
        rollback_returncode = None
        if final_status != "SUCCEEDED" and execution_plan.partial_changes_possible:
            if execution_plan.rollback_command is None:
                final_status = "FAILED_ROLLBACK_UNAVAILABLE"
            elif authorization.get("rollback_authorized") is not True:
                final_status = "FAILED_ROLLBACK_NOT_AUTHORIZED"
            else:
                rollback_event = _event(execution_plan, "ROLLBACK_STARTED", attempts,
                                        execution_plan.rollback_command)
                _persist_event(ledger, entry, ledger_path, log_path, rollback_event)
                rollback_attempted = True
                try:
                    rollback_result = decoded(runner(
                        list(execution_plan.rollback_command),
                        cwd=str(project_root),
                        shell=False,
                        check=False,
                        capture_output=True,
                        timeout=execution_plan.timeout_seconds,
                    ))
                    rollback_returncode = rollback_result.returncode
                    rollback_performed = rollback_returncode == 0
                    rollback_status = "SUCCEEDED" if rollback_performed else "FAILED"
                    final_status = "ROLLED_BACK" if rollback_result.returncode == 0 else "ROLLBACK_FAILED"
                    last_stdout = (last_stdout + "\n" + (rollback_result.stdout or ""))[-MAX_OUTPUT_CHARS:]
                    last_stderr = (last_stderr + "\n" + (rollback_result.stderr or ""))[-MAX_OUTPUT_CHARS:]
                except (OSError, subprocess.TimeoutExpired) as exc:
                    rollback_status = "FAILED"
                    final_status = "ROLLBACK_FAILED"
                    last_error = _redact_text(exc)

        entry.update({
            "status": final_status,
            "attempts": attempts,
            "updated_at": _utc_now(),
            "returncode": returncode,
            "stdout_tail": _redact_text(last_stdout)[-MAX_OUTPUT_CHARS:],
            "stderr_tail": _redact_text(last_stderr)[-MAX_OUTPUT_CHARS:],
            "error": _redact_text(last_error) if last_error else None,
            "rollback_status": rollback_status,
            "rollback_attempted": rollback_attempted,
            "rollback_returncode": rollback_returncode,
        })
        final_event = _event(execution_plan, final_status, attempts,
                             execution_plan.rollback_command if rollback_attempted else execution_plan.command,
                             rollback_returncode if rollback_attempted else returncode,
                             last_stdout, last_stderr, last_error)
        _persist_event(ledger, entry, ledger_path, log_path, final_event)
        return {
            "schema_version": "1.0",
            "status": final_status,
            "dependency_id": execution_plan.dependency_id,
            "idempotency_key": key,
            "attempts": attempts,
            "returncode": returncode,
            "stdout_tail": _redact_text(last_stdout)[-MAX_OUTPUT_CHARS:],
            "stderr_tail": _redact_text(last_stderr)[-MAX_OUTPUT_CHARS:],
            "error": _redact_text(last_error) if last_error else None,
            "rollback_status": rollback_status,
            "rollback_returncode": rollback_returncode,
            "execution_fingerprint": execution_plan.execution_fingerprint,
            "installation_attempted": attempts > 0,
            "installation_performed": final_status == "SUCCEEDED",
            "host_state_after_failure": (
                "INSTALLED" if final_status == "SUCCEEDED" else
                "ROLLED_BACK" if final_status == "ROLLED_BACK" else
                "UNKNOWN_OR_PARTIAL" if execution_plan.partial_changes_possible and attempts > 0 else
                "UNCHANGED_ASSUMED"
            ),
            "rollback_attempted": rollback_attempted,
            "rollback_performed": rollback_performed,
            "installation_authorized": True,
            "identity_verified": True,
            "ai_video_generation": "PROHIBITED",
        }
    except (OSError, ValueError) as exc:
        return _blocked(execution_plan, "LEDGER_OR_EXECUTION_ERROR", exc)
    finally:
        try:
            if os.path.exists(lock_path):
                os.unlink(lock_path)
        except OSError:
            pass


def execute_install_batch(items, authorization_verifier=None, root=".", apply=False,
                          runner=subprocess.run, stop_on_failure=False):
    """Run independent items with failure isolation; no cross-item rollback."""
    results = []
    halted = False
    for entry in items:
        if halted:
            results.append({
                "status": "SKIPPED_AFTER_FAILURE",
                "dependency_id": entry.get("execution_plan").dependency_id
                    if isinstance(entry.get("execution_plan"), InstallExecutionPlan) else None,
                "installation_performed": False,
                "ai_video_generation": "PROHIBITED",
            })
            continue
        try:
            result = execute_install_item(
                entry["plan_item"], entry["execution_plan"],
                approval_record=entry.get("approval_record"),
                authorization_verifier=authorization_verifier,
                root=root, apply=apply, runner=runner,
            )
        except (KeyError, TypeError, ValueError) as exc:
            result = {"status": "INVALID_ITEM", "error": _redact_text(exc),
                      "installation_performed": False, "ai_video_generation": "PROHIBITED"}
        results.append(result)
        if stop_on_failure and result.get("status") not in {
            "SUCCEEDED", "SKIPPED_ALREADY_SUCCEEDED", "DRY_RUN"
        }:
            halted = True
    succeeded = sum(item.get("status") in {"SUCCEEDED", "SKIPPED_ALREADY_SUCCEEDED"} for item in results)
    failed = sum(item.get("status") not in {"SUCCEEDED", "SKIPPED_ALREADY_SUCCEEDED", "DRY_RUN", "SKIPPED_AFTER_FAILURE"} for item in results)
    return {
        "schema_version": "1.0",
        "status": "COMPLETED_WITH_FAILURES" if failed else "COMPLETED",
        "results": results,
        "summary": {"total": len(results), "succeeded_or_skipped": succeeded, "failed": failed,
                    "failure_isolation": True, "stop_on_failure": stop_on_failure},
        "installation_performed": any(item.get("installation_performed") for item in results),
        "ai_video_generation": "PROHIBITED",
    }
