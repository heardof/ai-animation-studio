"""OpenToonz discovery and version probing; no undocumented automation commands."""
from __future__ import annotations
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable
from .util import decoded


def find_opentoonz(executable: str | None = None) -> str | None:
    candidates = [executable] if executable else ["opentoonz", "OpenToonz", "OpenToonz.exe"]
    for item in candidates:
        if not item:
            continue
        candidate = Path(os.path.expandvars(str(item))).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(str(item).strip())
        if found:
            return str(Path(found).resolve())
    return None


def probe_opentoonz(executable: str | None = None, timeout: int = 8,
                    runner: Callable = subprocess.run) -> dict:
    path = find_opentoonz(executable)
    if not path:
        return {"status": "NOT_FOUND", "path": None, "version": None, "tested": False,
                "automation": "NOT_IMPLEMENTED"}
    # --version is not consistently supported by all OpenToonz builds; report
    # the probe result honestly and never open/create a scene as a side effect.
    try:
        result = decoded(runner([path, "--version"], capture_output=True, timeout=timeout))
        output = (result.stdout or result.stderr or "").strip().splitlines()
        if result.returncode == 0 and output:
            status = "TEST_PASSED"
        elif result.returncode == 0:
            status = "LAUNCHABLE_VERSION_UNREPORTED"
        else:
            status = "INSTALLED_PROBE_UNSUPPORTED"
        return {"status": status, "path": path,
                "version": output[0][:300] if output else None,
                "tested": result.returncode == 0 and bool(output),
                "return_code": result.returncode,
                "automation": "NOT_IMPLEMENTED",
                "note": "OpenToonz CLI version behavior varies by build; no scene automation was attempted."}
    except subprocess.TimeoutExpired:
        return {"status": "INSTALLED_PROBE_TIMEOUT", "path": path, "version": None,
                "tested": False, "automation": "NOT_IMPLEMENTED"}
    except OSError as exc:
        return {"status": "ERROR", "path": path, "version": None,
                "tested": False, "automation": "NOT_IMPLEMENTED", "note": str(exc)}
