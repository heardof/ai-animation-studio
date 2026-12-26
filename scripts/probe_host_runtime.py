"""Real local host runtime & hardware probe (Python, Git, disk, CPU, RAM, GPU).

Read-only, zero network calls, zero installs.
Writes output/host_runtime_probe.json.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(cmd: list[str]) -> str | None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode == 0:
            return (proc.stdout or proc.stderr).strip()
    except Exception:  # noqa: BLE001
        return None
    return None


def main() -> None:
    disk = shutil.disk_usage(str(ROOT))
    gpu_info = _run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"])
    if not gpu_info:
        gpu_info = _run(["wmic", "path", "win32_VideoController", "get", "Name"])

    report = {
        "ai_video_generation": "PROHIBITED",
        "os": platform.system(),
        "os_release": platform.release(),
        "os_version": platform.version(),
        "machine": platform.machine(),
        "cpu_count_logical": os.cpu_count(),
        "python_executable": sys.executable,
        "python_version": sys.version.split()[0],
        "in_venv": sys.prefix != getattr(sys, "base_prefix", sys.prefix),
        "git_version": _run(["git", "--version"]),
        "disk_root": str(ROOT.anchor),
        "disk_total_gb": round(disk.total / (1024 ** 3), 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "gpu_probe": gpu_info or "UNAVAILABLE",
        "dcc_tools_present": {
            "blender": Path(r"D:\360\Blender\blender.exe").exists(),
            "krita": Path(r"D:\360\Krita\bin\krita.exe").exists(),
            "ffmpeg": Path(r"D:\360\Krita\bin\ffmpeg.exe").exists(),
            "ffprobe": Path(r"D:\360\Krita\bin\ffprobe.exe").exists(),
            "opentoonz": Path(r"D:\360\OpenToonz\OpenToonz.exe").exists(),
            "tcomposer": Path(r"D:\360\OpenToonz\tcomposer.exe").exists(),
        },
    }
    from _output_dir import get_output_root
    out_path = get_output_root() / "host_runtime_probe.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote: {out_path}")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
