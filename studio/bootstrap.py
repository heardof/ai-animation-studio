from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import threading
import queue
import sys
from datetime import datetime, timezone
from pathlib import Path

from .environment import detect_environment
from .tools import detect_tools
from .dependencies import build_dependency_report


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


def detect_linux_distribution(os_release_path="/etc/os-release"):
    """Read Linux distribution metadata without executing or sourcing the file."""
    if platform.system() != "Linux":
        return None
    values = {}
    try:
        with open(os_release_path, "r", encoding="utf-8") as stream:
            for line in stream:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key not in {"ID", "ID_LIKE", "VERSION_ID", "PRETTY_NAME"}:
                    continue
                value = value.strip().strip('"').strip("'")
                values[key.lower()] = value[:200]
    except OSError:
        return {"status": "UNAVAILABLE", "id": None, "id_like": [], "version_id": None, "pretty_name": None}
    distro_id = values.get("id", "").lower()
    id_like = values.get("id_like", "").lower().split()
    return {
        "status": "AVAILABLE" if distro_id else "PARTIAL",
        "id": distro_id or None,
        "id_like": id_like,
        "version_id": values.get("version_id"),
        "pretty_name": values.get("pretty_name"),
    }


def detect_package_managers(timeout=3):
    system = platform.system()
    candidates = {
        "Windows": {"winget": ["winget", "--version"], "choco": ["choco", "--version"], "scoop": ["scoop", "--version"]},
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


def _resolve_with_timeout(host, timeout):
    """Resolve DNS with a bounded wait; a stuck resolver thread is daemonized."""
    result = queue.Queue(maxsize=1)

    def resolve():
        try:
            result.put((True, socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)))
        except OSError:
            result.put((False, None))

    worker = threading.Thread(target=resolve, name="aianim-dns-probe", daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        return "TIMEOUT", None
    try:
        ok, addresses = result.get_nowait()
    except queue.Empty:
        return "FAILED", None
    if not ok or not addresses:
        return "FAILED", None
    return "RESOLVED", addresses[0][4]


def detect_network(targets=None, timeout=1.5):
    """Optionally test DNS and TCP reachability; sends no application payload."""
    if not targets:
        return {"status": "NOT_REQUESTED", "dns_resolution": "NOT_PROBED",
                "connectivity": "NOT_TESTED", "targets": [],
                "reason": "Pass explicit host:port targets to enable bounded network probes."}
    bounded_timeout = max(0.1, min(float(timeout), 5.0))
    results = []
    for target in list(targets)[:5]:
        value = str(target).strip()
        host, separator, raw_port = value.rpartition(":")
        try:
            port = int(raw_port) if separator else 0
        except ValueError:
            port = 0
        if not host or any(ch.isspace() for ch in host) or not 1 <= port <= 65535:
            results.append({"target": value[:160], "dns_resolution": "INVALID_TARGET",
                            "connectivity": "NOT_TESTED"})
            continue
        dns_status, sockaddr = _resolve_with_timeout(host, bounded_timeout)
        item = {"target": value[:160], "dns_resolution": dns_status,
                "connectivity": "NOT_TESTED"}
        if sockaddr:
            family = socket.AF_INET6 if len(sockaddr) >= 4 else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            try:
                sock.settimeout(bounded_timeout)
                address = (sockaddr[0], port, 0, 0) if family == socket.AF_INET6 else (sockaddr[0], port)
                sock.connect(address)
                item["connectivity"] = "REACHABLE"
            except OSError:
                item["connectivity"] = "UNREACHABLE"
            finally:
                sock.close()
        elif dns_status == "TIMEOUT":
            item["connectivity"] = "NOT_TESTED"
        else:
            item["connectivity"] = "DNS_FAILED"
        results.append(item)
    states = [item["connectivity"] for item in results]
    overall = "REACHABLE" if "REACHABLE" in states else ("UNREACHABLE" if states and all(x in {"UNREACHABLE", "DNS_FAILED"} for x in states) else "PARTIAL")
    return {"status": overall, "dns_resolution": "COMPLETED",
            "connectivity": overall, "timeout_seconds": bounded_timeout,
            "targets": results, "payload_sent": False}


def detect_development_runtime(root=None, timeout=3, network_targets=None, network_timeout=1.5):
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
    network = detect_network(network_targets, network_timeout)
    return {"python": python, "git": git, "disk": disk, "network": network}


def build_environment_report(root=None, timeout=5, network_targets=None, network_timeout=1.5):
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
            "linux_distribution": detect_linux_distribution(),
        },
        "runtime": detect_development_runtime(root_path, min(timeout, 3), network_targets, network_timeout),
        "hardware": {
            "cpu_count": environment.get("cpu_count"),
            "memory": environment.get("memory", {}),
            "gpu": environment.get("gpu", []),
            "backends": environment.get("backends", {}),
        },
        "tools": tools,
        "dependencies": build_dependency_report(tools),
        "environment": environment,
        "safety": {
            "installation_performed": False,
            "system_configuration_changed": False,
            "ai_video_generation": "PROHIBITED",
        },
    }
