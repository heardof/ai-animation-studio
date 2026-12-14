from __future__ import annotations
import os, platform, shutil, subprocess, sys
from datetime import datetime, timezone

def detect_environment(timeout: int = 5) -> dict:
    info = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(), "system": platform.system(), "release": platform.release(),
        "machine": platform.machine(), "python": sys.version.split()[0],
        "python_executable": sys.executable, "cpu_count": os.cpu_count(),
        "memory": {"total_bytes": None, "available_bytes": None},
        "gpu": [], "backends": {"cuda": False, "rocm": False, "directml": False}
    }
    try:
        if platform.system() == "Windows":
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEMORYSTATUSEX(); m.dwLength = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                info["memory"] = {"total_bytes": m.ullTotalPhys, "available_bytes": m.ullAvailPhys}
        else:
            pages = os.sysconf("SC_PHYS_PAGES"); page_size = os.sysconf("SC_PAGE_SIZE")
            info["memory"]["total_bytes"] = pages * page_size
            info["memory"]["available_bytes"] = None
    except Exception as exc:
        info["memory_error"] = str(exc)
    for cmd in (["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"] ,):
        if shutil.which(cmd[0]):
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                if p.returncode == 0:
                    info["gpu"].extend([{"name": x.strip(), "source": "nvidia-smi"} for x in p.stdout.splitlines() if x.strip()])
                    info["backends"]["cuda"] = bool(info["gpu"])
                else: info["gpu_detection_error"] = p.stderr.strip()
            except Exception as exc: info["gpu_detection_error"] = str(exc)
    return info
