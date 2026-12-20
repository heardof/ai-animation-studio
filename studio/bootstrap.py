from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .environment import detect_environment
from .tools import detect_tools


def _probe_version(command, timeout):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        output = (result.stdout or result.stderr or "").strip().splitlines()
        return {"status": "AVAILABLE" if result.returncode == 0 else "PROBE_FAILED",
                "version": output[0][:300] if output else None, "return_code": result.returncode}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "PROBE_FAILED", "version": None, "error": type(exc).__name__}


def detect_shell(timeout=3):
    system = platform.system()
    candidates = []
    if system == "Windows":
        for name in ("pwsh", "powershell"):
            path = shutil.which(name)
            if path:
                candidates.append((name, path, [path, "-NoLogo", "-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]))
        command = os.environ.get("COMSPEC") or shutil.which("cmd")
        if command:
            candidates.append(("cmd", command, [command, "/c", "ver"]))
    else:
        configured = os.environ.get("SHELL")
        if configured:
            path = shutil.which(configured) or (configured if Path(configured).is_file() else None)
            if path:
                candidates.append((Path(path).name, path, [path, "--version"]))
        for name in ("bash", "zsh", "fish", "sh"):
            path = shutil.which(name)
            if path and all(item[1] != path for item in candidates):
                candidates.append((name, path, [path, "--version"]))
    results = []
    for name, path, command in candidates:
        results.append({"name": name, "path": str(path), **_probe_version(command, timeout)})
    return {"detected": bool(results), "active_shell": os.environ.get("SHELL") or os.environ.get("COMSPEC"), "available": results}


def detect_package_managers(timeout=3):
    system = platform.system()
    candidates = {
        "Windows": {"winget": ["winget", "--version"], "choco": ["choco", "--version"], "scoop": ["scoop", "--version"]},
        "Darwin": {"brew": ["brew", "--version"]},
        "Linux": {
            "apt": ["apt-get", "--version"], "dnf": ["dnf", "--version"],
            "yum": ["yum", "--version"], "pacman": ["pacman", "--version"],
            "zypper": ["zypper", "--version"], "apk": ["apk", "--version"],
            "flatpak": ["flatpak", "--version"], "snap": ["snap", "version"],
        },
    }.get(system, {})
    found = []
    for name, command in candidates.items():
        executable = shutil.which(command[0])
        if executable:
            found.append({"name": name, "path": executable, **_probe_version([executable] + command[1:], timeout)})
    return {"platform": system, "available": found}


def detect_development_runtime(root=None, timeout=3):
    root_path = Path(root or Path.cwd()).expanduser().resolve()
    base_prefix = getattr(sys, "base_prefix", sys.prefix)
    python = {"version": platform.python_version(), "executable": sys.executable,
              "prefix": sys.prefix, "base_prefix": base_prefix,
              "virtual_environment": sys.prefix != base_prefix}
    git_path = shutil.which("git")
    git = {"status": "NOT_FOUND", "path": None, "version": None}
    if git_path:
        git = {"path": git_path, **_probe_version([git_path, "--version"], timeout)}
    try:
        usage = shutil.disk_usage(root_path)
        disk = {"path": str(root_path), "total_bytes": usage.total,
                "used_bytes": usage.used, "free_bytes": usage.free}
    except OSError as exc:
        disk = {"path": str(root_path), "status": "UNAVAILABLE", "error": type(exc).__name__}
    try:
        socket.getaddrinfo("pypi.org", 443, type=socket.SOCK_STREAM)
        network = {"dns_resolution": "AVAILABLE", "target": "pypi.org:443", "connectivity": "NOT_TESTED"}
    except OSError as exc:
        network = {"dns_resolution": "UNAVAILABLE", "target": "pypi.org:443",
                   "connectivity": "NOT_TESTED", "error": type(exc).__name__}
    return {"python": python, "git": git, "disk": disk, "network": network}


def build_environment_report(root=None, timeout=5):
    """Compose existing detectors into the versioned, read-only bootstrap contract."""
    environment = detect_environment(timeout)
    tools = detect_tools(timeout)
    root_path = Path(root or Path.cwd()).expanduser().resolve()
    return {
        "schema_version": "1.0",
        "report_type": "environment_bootstrap",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(root_path),
        "host": {
            "os": environment.get("os"), "system": environment.get("system"),
            "release": environment.get("release"), "architecture": environment.get("machine"),
            "shell": detect_shell(min(timeout, 3)),
            "package_managers": detect_package_managers(min(timeout, 3)),
        },
        "runtime": detect_development_runtime(root_path, min(timeout, 3)),
        "hardware": {
            "cpu_count": environment.get("cpu_count"),
            "memory": environment.get("memory", {}),
            "gpu": environment.get("gpu", []),
            "backends": environment.get("backends", {}),
        },
        "tools": tools,
        "environment": environment,
        "safety": {
            "installation_performed": False,
            "system_configuration_changed": False,
            "ai_video_generation": "PROHIBITED",
        },
    }
