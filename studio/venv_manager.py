"""Explicit, project-local Python virtual environment setup.

The default operation is a read-only plan. Applying creates only the project's
.venv directory and installs the project into that environment; it never uses
a system package manager, shell command, administrator privilege or global pip.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

VENV_NAME = ".venv"
COMMAND_TIMEOUT_SECONDS = 300


def _layout(root):
    project_root = Path(root).expanduser().resolve()
    if not project_root.exists() or not project_root.is_dir():
        raise ValueError("Project root must be an existing directory")
    target = project_root / VENV_NAME
    if target.is_symlink():
        raise ValueError("Refusing to use a symlink as the project virtual environment")
    if target.exists() and not (target / "pyvenv.cfg").is_file():
        raise ValueError("The project .venv path exists but is not a Python virtual environment")
    scripts = "Scripts" if os.name == "nt" else "bin"
    executable = target / scripts / ("python.exe" if os.name == "nt" else "python")
    if target.exists() and not executable.is_file():
        raise ValueError("The existing project .venv is missing its Python interpreter")
    return project_root, target, executable


def build_venv_plan(root=".", with_images=False, with_signatures=False):
    """Return a deterministic setup plan without creating files or running pip."""
    project_root, target, executable = _layout(root)
    extras = []
    if with_images:
        extras.append("images")
    if with_signatures:
        extras.append("signatures")
    install_target = ".[" + ",".join(extras) + "]" if extras else "."
    install_args = ["-m", "pip", "install", "--no-input", "--disable-pip-version-check", "-e", install_target]
    exists = (target / "pyvenv.cfg").is_file()
    return {
        "schema_version": "1.0",
        "plan_type": "project_python_venv_setup",
        "status": "READY_TO_APPLY",
        "ai_video_generation": "PROHIBITED",
        "project_root": str(project_root),
        "environment_path": str(target),
        "environment_exists": exists,
        "source_python": sys.executable,
        "environment_python": str(executable),
        "install_target": install_target,
        "commands": (
            [] if exists else [[sys.executable, "-m", "venv", str(target)]]
        ) + [[str(executable)] + install_args],
        "dry_run": True,
        "apply_required": True,
        "system_python_modified": False,
        "system_package_manager_used": False,
        "administrator_required": False,
        "network_may_be_required": True,
        "notes": [
            "No files or packages are changed until --apply is explicitly supplied.",
            "All project packages are installed through the new project's .venv Python.",
            "Optional extras are installed only when explicitly selected with --with-images or --with-signatures.",
            "An existing valid .venv is reused; an unrelated or symlinked .venv path is rejected.",
            "Package source/hash/signature verification is handled by the separate supply-chain task.",
            "No AI video-generation model, service or dependency is installed or enabled by this workflow.",
        ],
    }


def apply_venv_setup(root=".", with_images=False, with_signatures=False, apply=False, timeout=COMMAND_TIMEOUT_SECONDS):
    """Apply a planned local setup only when the caller explicitly opts in."""
    plan = build_venv_plan(root, with_images=with_images, with_signatures=with_signatures)
    if not apply:
        return plan
    project_root = Path(plan["project_root"])
    target = Path(plan["environment_path"])
    executable = Path(plan["environment_python"])
    commands = plan["commands"]
    results = []
    for command in commands:
        try:
            completed = subprocess.run(
                command,
                cwd=str(project_root),
                shell=False,
                check=False,
                capture_output=True,
                text=True,
                timeout=max(1, min(float(timeout), COMMAND_TIMEOUT_SECONDS)),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {
                **plan,
                "status": "FAILED",
                "dry_run": False,
                "installation_performed": bool(results),
                "failed_command": command,
                "error": str(exc),
                "command_results": results,
                "recovery": "The project-local .venv is retained for inspection/retry; no global rollback is attempted.",
            }
        results.append({
            "command": command,
            "returncode": completed.returncode,
            "stdout_tail": (completed.stdout or "")[-4000:],
            "stderr_tail": (completed.stderr or "")[-4000:],
        })
        if completed.returncode == 0 and command[1:3] == ["-m", "venv"] and not executable.is_file():
            return {
                **plan,
                "status": "FAILED",
                "dry_run": False,
                "installation_performed": False,
                "failed_command": command,
                "error": "Virtual environment creation returned success but its Python interpreter is missing",
                "command_results": results,
                "recovery": "The incomplete project-local .venv is retained for inspection; no pip install was attempted.",
            }
        if completed.returncode != 0:
            return {
                **plan,
                "status": "FAILED",
                "dry_run": False,
                "installation_performed": True,
                "failed_command": command,
                "command_results": results,
                "recovery": "The project-local .venv is retained for inspection/retry; no global rollback is attempted.",
            }
    return {
        **plan,
        "status": "APPLIED",
        "dry_run": False,
        "installation_performed": True,
        "environment_python_exists": executable.is_file(),
        "command_results": results,
        "system_python_modified": False,
        "system_package_manager_used": False,
    }
