from __future__ import annotations
import shutil, subprocess

CANDIDATES = {
 "krita": ["krita"], "opentoonz": ["opentoonz", "OpenToonz"],
 "blender": ["blender"], "ffmpeg": ["ffmpeg"], "ffprobe": ["ffprobe"]
}

def detect_tools(timeout: int = 5) -> list[dict]:
    results = []
    for name, candidates in CANDIDATES.items():
        path = next((shutil.which(c) for c in candidates if shutil.which(c)), None)
        item = {"name": name, "status": "NOT_FOUND", "path": path, "version": None, "tested": False}
        if path:
            item["status"] = "INSTALLED"
            try:
                p = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=timeout)
                output = (p.stdout or p.stderr).strip().splitlines()
                item["version"] = output[0][:300] if output else None
                item["tested"] = p.returncode == 0
                item["status"] = "TEST_PASSED" if item["tested"] else "LAUNCHABLE"
                item["return_code"] = p.returncode
            except subprocess.TimeoutExpired:
                item["status"] = "INSTALLED"
                item["note"] = "Version probe timed out; application not confirmed launchable."
            except Exception as exc:
                item["note"] = str(exc)
        results.append(item)
    return results
