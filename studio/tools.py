from __future__ import annotations

import shutil
import subprocess

from .blender import probe_blender
from .krita import probe_krita
from .opentoonz import probe_opentoonz
from .util import run_text


CANDIDATES = {
    "blender": ["blender", "blender.exe"],
    "ffmpeg": ["ffmpeg", "ffmpeg.exe"],
    "ffprobe": ["ffprobe", "ffprobe.exe"],
}
# FFmpeg and ffprobe document a single-dash "-version"; current builds reject the
# GNU-style "--version" as an unknown option. Blender uses "--version".
VERSION_FLAGS = {"blender": "--version", "ffmpeg": "-version", "ffprobe": "-version"}


def _probe_generic(name, candidates, timeout):
    path = next((shutil.which(candidate) for candidate in candidates if shutil.which(candidate)), None)
    item = {"name": name, "status": "NOT_FOUND", "path": path,
            "version": None, "tested": False, "capabilities": {"status": "NOT_PROBED"}}
    if not path:
        return item
    try:
        result = run_text([path, VERSION_FLAGS[name]], timeout)
        output = (result.stdout or result.stderr or "").strip().splitlines()
        item.update({
            "status": "TEST_PASSED" if result.returncode == 0 else "LAUNCHABLE",
            "version": output[0][:300] if output else None,
            "tested": result.returncode == 0,
            "return_code": result.returncode,
        })
    except subprocess.TimeoutExpired:
        item["status"] = "INSTALLED"
        item["note"] = "Version probe timed out; application not confirmed launchable."
        return item
    except OSError as exc:
        item["status"] = "ERROR"
        item["note"] = type(exc).__name__
        return item

    if name == "ffmpeg" and result.returncode == 0:
        try:
            encoders = run_text([path, "-hide_banner", "-encoders"], timeout)
            if encoders.returncode == 0:
                output = encoders.stdout or encoders.stderr or ""
                item["capabilities"] = {
                    "status": "PROBED",
                    "encoders": {
                        codec: codec in output
                        for codec in ("libx264", "libx265", "libvpx-vp9", "libaom-av1",
                                      "prores_ks", "gif", "png", "ffv1")
                    },
                }
            else:
                item["capabilities"] = {"status": "PROBE_FAILED"}
        except (OSError, subprocess.TimeoutExpired):
            item["capabilities"] = {"status": "PROBE_FAILED"}
    return item


def detect_tools(timeout: int = 5) -> list[dict]:
    """Inventory creative tools using their existing safe probes where available."""
    krita = {"name": "krita", **probe_krita(timeout=timeout)}
    opentoonz = {"name": "opentoonz", **probe_opentoonz(timeout=timeout)}
    blender = {"name": "blender", "capabilities": {"status": "NOT_PROBED"}, **probe_blender(timeout=timeout)}
    ffmpeg = _probe_generic("ffmpeg", CANDIDATES["ffmpeg"], timeout)
    ffprobe = _probe_generic("ffprobe", CANDIDATES["ffprobe"], timeout)
    return [krita, opentoonz, blender, ffmpeg, ffprobe]
