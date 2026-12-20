from __future__ import annotations

import csv
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone


def detect_environment(timeout: int = 5) -> dict:
    info = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "cpu_count": os.cpu_count(),
        "memory": {"total_bytes": None, "available_bytes": None},
        "gpu": [],
        "backends": {"cuda": False, "rocm": False, "directml": False, "vulkan": False},
    }
    try:
        if platform.system() == "Windows":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            memory = MEMORYSTATUSEX()
            memory.dwLength = ctypes.sizeof(memory)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
                info["memory"] = {
                    "total_bytes": memory.ullTotalPhys,
                    "available_bytes": memory.ullAvailPhys,
                }
        else:
            pages = os.sysconf("SC_PHYS_PAGES")
            page_size = os.sysconf("SC_PAGE_SIZE")
            info["memory"]["total_bytes"] = pages * page_size
            if platform.system() == "Linux":
                available = {}
                with open("/proc/meminfo", "r", encoding="ascii") as stream:
                    for line in stream:
                        key, value = line.split(":", 1)
                        if key in ("MemAvailable", "MemFree"):
                            available[key] = int(value.strip().split()[0]) * 1024
                info["memory"]["available_bytes"] = available.get(
                    "MemAvailable", available.get("MemFree")
                )
    except Exception as exc:
        info["memory_error"] = type(exc).__name__

    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        command = [
            nvidia_smi,
            "--query-gpu=name,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
            if result.returncode == 0:
                for row in csv.reader(result.stdout.splitlines(), skipinitialspace=True):
                    if not row:
                        continue
                    try:
                        vram_bytes = int(float(row[1].strip())) * 1024 * 1024
                    except (IndexError, ValueError):
                        vram_bytes = None
                    info["gpu"].append({
                        "name": row[0].strip(),
                        "vendor": "NVIDIA",
                        "vram_bytes": vram_bytes,
                        "driver_version": row[2].strip() if len(row) > 2 else None,
                        "source": "nvidia-smi",
                    })
                info["backends"]["cuda"] = bool(info["gpu"])
            else:
                info["gpu_detection_error"] = "nvidia-smi returned a non-zero status"
        except (OSError, subprocess.TimeoutExpired) as exc:
            info["gpu_detection_error"] = type(exc).__name__

    info["backends"]["rocm"] = bool(shutil.which("rocminfo") or shutil.which("rocm-smi"))
    info["backends"]["directml"] = importlib.util.find_spec("torch_directml") is not None
    info["backends"]["vulkan"] = bool(shutil.which("vulkaninfo"))
    info["hardware_probe_status"] = {
        "cpu": "AVAILABLE" if info["cpu_count"] else "UNAVAILABLE",
        "memory": "AVAILABLE" if info["memory"]["total_bytes"] else "PARTIAL",
        "gpu": "AVAILABLE" if info["gpu"] else "NOT_DETECTED",
        "backend_detection": "BINARY_OR_MODULE_PRESENCE_ONLY",
    }
    return info
