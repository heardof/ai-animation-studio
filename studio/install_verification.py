"""Post-install version and deterministic smoke verification.

All probes are read-only except for short-lived test fixtures created inside a
temporary directory. No installer, package manager, network request or AI
video-generation service is invoked.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Callable
from .util import decoded

MAX_OUTPUT_CHARS = 4000
AUTH_PATTERN = re.compile(r"""(?i)(authorization[\"']?\s*[:=]\s*)(?:(?:Bearer|Basic)\s+)?[^\s,;}]+""")
SUPPORTED_TOOLS = {"ffmpeg", "ffprobe", "blender", "krita", "opentoonz"}

TOOL_COMMANDS = {
    "ffmpeg": ("ffmpeg", ["-version"]),
    "ffprobe": ("ffprobe", ["-version"]),
    "blender": ("blender", ["--version"]),
    "krita": ("krita", ["--version"]),
    "opentoonz": ("opentoonz", ["--version"]),
}


def _redact(value):
    text = str(value or "")
    text = AUTH_PATTERN.sub(lambda match: match.group(1) + "[REDACTED]", text)
    text = re.sub(
        r"(?i)(token|password|passwd|api[_-]?key|secret|authorization)([\"']?\s*[:=]\s*[\"']?|\s+)([^\"'\s,;}]+)",
        lambda match: match.group(1) + match.group(2) + "[REDACTED]",
        text,
    )
    return text[-MAX_OUTPUT_CHARS:]


def _resolve_executable(tool_id, executable=None):
    if tool_id not in SUPPORTED_TOOLS:
        raise ValueError("Unsupported tool id: " + str(tool_id))
    candidate = str(executable).strip() if executable is not None else TOOL_COMMANDS[tool_id][0]
    if not candidate:
        raise ValueError("Executable cannot be empty")
    path = Path(candidate).expanduser()
    if path.is_file():
        return str(path.resolve())
    found = shutil.which(candidate)
    return str(Path(found).resolve()) if found else None


def _isolated_environment(directory):
    """Redirect common user config/cache/temp locations into a disposable directory."""
    root = Path(directory)
    paths = {
        "HOME": root / "home",
        "USERPROFILE": root / "profile",
        "APPDATA": root / "appdata" / "roaming",
        "LOCALAPPDATA": root / "appdata" / "local",
        "XDG_CONFIG_HOME": root / "xdg" / "config",
        "XDG_CACHE_HOME": root / "xdg" / "cache",
        "XDG_DATA_HOME": root / "xdg" / "data",
        "BLENDER_USER_CONFIG": root / "blender" / "config",
        "BLENDER_USER_SCRIPTS": root / "blender" / "scripts",
        "BLENDER_USER_DATAFILES": root / "blender" / "datafiles",
        "BLENDER_USER_EXTENSIONS": root / "blender" / "extensions",
        "TMP": root / "tmp",
        "TEMP": root / "tmp",
        "TMPDIR": root / "tmp",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment.update({key: str(path) for key, path in paths.items()})
    return environment


def _run(runner, command, timeout, cwd=None, env=None):
    # Captured as bytes on purpose: decoding is handled by util.decode_output.
    return decoded(runner(
        command, cwd=cwd, env=env, shell=False, check=False,
        capture_output=True, timeout=timeout,
    ))


def _write_probe_wav(path):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(b"\x00\x00" * 800)


def _smoke_probe(tool_id, executable, timeout, runner):
    if tool_id == "ffmpeg":
        command = [
            executable, "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=black:s=16x16:d=0.04",
            "-frames:v", "1", "-f", "null", "-",
        ]
        with tempfile.TemporaryDirectory(prefix="aianim-ffmpeg-") as directory:
            result = _run(runner, command, timeout, cwd=directory,
                          env=_isolated_environment(directory))
        return {
            "status": "PASSED" if result.returncode == 0 else "FAILED",
            "kind": "DETERMINISTIC_NULL_RENDER",
            "returncode": result.returncode,
            "stdout_tail": _redact(result.stdout),
            "stderr_tail": _redact(result.stderr),
            "writes_output_file": False,
        }
    if tool_id == "ffprobe":
        with tempfile.TemporaryDirectory(prefix="aianim-verify-") as directory:
            sample = Path(directory) / "probe.wav"
            _write_probe_wav(sample)
            command = [
                executable, "-v", "error", "-show_entries", "format=format_name",
                "-of", "json", str(sample),
            ]
            result = _run(runner, command, timeout, cwd=directory,
                          env=_isolated_environment(directory))
            parsed = None
            if result.returncode == 0:
                try:
                    parsed = json.loads(result.stdout or "{}")
                except ValueError:
                    parsed = None
            names = (parsed or {}).get("format", {}).get("format_name", "") or ""
            passed = result.returncode == 0 and "wav" in names.split(",")
            return {
                "status": "PASSED" if passed else "FAILED",
                "kind": "TEMPORARY_WAV_PROBE",
                "returncode": result.returncode,
                "format_name": names or None,
                "stdout_tail": _redact(result.stdout),
                "stderr_tail": _redact(result.stderr),
                "temporary_fixture_removed": True,
            }
    if tool_id == "blender":
        expression = "import bpy; assert bpy.app.version; print('AIANIM_SMOKE_OK')"
        command = [
            executable, "--background", "--factory-startup",
            "--python-expr", expression,
        ]
        with tempfile.TemporaryDirectory(prefix="aianim-blender-") as directory:
            result = _run(runner, command, timeout, cwd=directory,
                          env=_isolated_environment(directory))
        passed = result.returncode == 0 and "AIANIM_SMOKE_OK" in (result.stdout or "")
        return {
            "status": "PASSED" if passed else "FAILED",
            "kind": "HEADLESS_FACTORY_STARTUP",
            "returncode": result.returncode,
            "stdout_tail": _redact(result.stdout),
            "stderr_tail": _redact(result.stderr),
            "writes_project_file": False,
        }
    # Krita and OpenToonz expose inconsistent GUI/headless automation contracts.
    # The successful version probe is reported honestly, without claiming a full
    # document/scene launch smoke test.
    return {
        "status": "NOT_AVAILABLE",
        "kind": "VERSION_PROBE_ONLY",
        "note": "A stable, documented headless smoke-test contract is not available for this application.",
    }


def verify_installed_tool(
    tool_id,
    executable=None,
    expected_version=None,
    timeout_seconds=30,
    runner: Callable = subprocess.run,
):
    """Verify an installed tool's version and run its safest available smoke test."""
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)):
        raise ValueError("timeout_seconds must be numeric")
    if not math.isfinite(float(timeout_seconds)) or not 1 <= float(timeout_seconds) <= 1800:
        raise ValueError("timeout_seconds must be between 1 and 1800")
    if expected_version is not None and (
        not isinstance(expected_version, str) or not expected_version.strip()
    ):
        raise ValueError("expected_version must be a non-empty string when supplied")
    if tool_id not in SUPPORTED_TOOLS:
        raise ValueError("Unsupported tool id: " + str(tool_id))

    result = {
        "schema_version": "1.0",
        "verification_type": "post_install_tool_verification",
        "dependency_id": tool_id,
        "status": "NOT_FOUND",
        "verified": False,
        "executable": None,
        "version": None,
        "expected_version": expected_version,
        "version_matches": None,
        "version_probe": {"status": "NOT_RUN"},
        "smoke_test": {"status": "NOT_RUN"},
        "read_only": True,
        "network_accessed": False,
        "installation_performed": False,
        "ai_video_generation": "PROHIBITED",
    }
    path = _resolve_executable(tool_id, executable)
    if not path:
        result["version_probe"] = {"status": "NOT_FOUND"}
        result["smoke_test"] = {"status": "NOT_RUN"}
        return result

    result["executable"] = path
    version_command = [path] + TOOL_COMMANDS[tool_id][1]
    try:
        with tempfile.TemporaryDirectory(prefix="aianim-version-") as directory:
            version_result = _run(
                runner, version_command, float(timeout_seconds), cwd=directory,
                env=_isolated_environment(directory),
            )
    except subprocess.TimeoutExpired:
        result["status"] = "VERSION_PROBE_TIMEOUT"
        result["version_probe"] = {"status": "TIMEOUT"}
        return result
    except OSError as exc:
        result["status"] = "VERSION_PROBE_FAILED"
        result["version_probe"] = {"status": "ERROR", "error_type": type(exc).__name__}
        return result

    version_output = (version_result.stdout or version_result.stderr or "").strip()
    version = version_output.splitlines()[0][:300] if version_output else None
    result["version"] = _redact(version)
    result["version_probe"] = {
        "status": "PASSED" if version_result.returncode == 0 and version else "FAILED",
        "returncode": version_result.returncode,
        "stdout_tail": _redact(version_result.stdout),
        "stderr_tail": _redact(version_result.stderr),
    }
    if result["version_probe"]["status"] != "PASSED":
        result["status"] = "VERSION_PROBE_FAILED"
        return result

    if expected_version is not None:
        result["version_matches"] = expected_version in (version or "")
        if not result["version_matches"]:
            result["status"] = "VERSION_MISMATCH"
    try:
        smoke = _smoke_probe(tool_id, path, float(timeout_seconds), runner)
    except subprocess.TimeoutExpired:
        smoke = {"status": "TIMEOUT", "kind": "TOOL_SMOKE_TEST"}
    except OSError as exc:
        smoke = {"status": "ERROR", "kind": "TOOL_SMOKE_TEST", "error_type": type(exc).__name__}
    result["smoke_test"] = smoke

    if result["status"] == "VERSION_MISMATCH":
        result["verified"] = False
    elif smoke["status"] == "PASSED":
        result["status"] = "VERIFIED"
        result["verified"] = True
    elif smoke["status"] == "NOT_AVAILABLE":
        result["status"] = "PARTIAL_VERSION_ONLY"
        result["verified"] = False
    else:
        result["status"] = "SMOKE_TEST_FAILED"
        result["verified"] = False
    return result


def verify_installation_result(plan_item, execution_result, **kwargs):
    """Only run post-install verification after a successful install result."""
    if not isinstance(plan_item, dict) or not isinstance(execution_result, dict):
        raise ValueError("plan_item and execution_result must be JSON objects")
    dependency_id = plan_item.get("dependency_id")
    if execution_result.get("status") != "SUCCEEDED" or execution_result.get("installation_performed") is not True:
        return {
            "schema_version": "1.0",
            "verification_type": "post_install_tool_verification",
            "dependency_id": dependency_id,
            "status": "NOT_RUN_INSTALLATION_NOT_SUCCEEDED",
            "verified": False,
            "read_only": True,
            "installation_performed": False,
            "ai_video_generation": "PROHIBITED",
        }
    if execution_result.get("dependency_id") != dependency_id:
        return {
            "schema_version": "1.0",
            "verification_type": "post_install_tool_verification",
            "dependency_id": dependency_id,
            "status": "NOT_RUN_DEPENDENCY_MISMATCH",
            "verified": False,
            "read_only": True,
            "installation_performed": False,
            "ai_video_generation": "PROHIBITED",
        }
    return verify_installed_tool(dependency_id, **kwargs)
