r"""Unified V2.0.0 local acceptance runner (offline unit tests + optional live DCC probes).

Usage (Windows cmd.exe):
    D:\360\Python312\python.exe scripts/run_v2_local_acceptance.py

Zero AI video generation; zero network calls; zero credentials required.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLENDER = Path(r"D:\360\Blender\blender.exe")
OPENTOONZ = Path(r"D:\360\OpenToonz\OpenToonz.exe")
TCOMPOSER = Path(r"D:\360\OpenToonz\tcomposer.exe")
FFMPEG = Path(r"D:\360\Krita\bin\ffmpeg.exe")

UNITTEST_SUITES = [
    "tests/test_agent_orchestration.py",
    "tests/test_stage_gates_and_workbench.py",
    "tests/test_ch22_26_core.py",
    "tests/test_voice_director_core.py",
    "tests/test_v2_offline_e2e_acceptance.py",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_unittests() -> dict:
    cmd = [sys.executable, "-m", "unittest", *UNITTEST_SUITES, "-v"]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    return {
        "command": cmd,
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "tail": (proc.stderr or proc.stdout).splitlines()[-10:],
    }


def run_blender_cel_sample(out_dir: Path) -> dict:
    if not BLENDER.exists():
        return {"status": "NOT_FOUND", "path": str(BLENDER)}
    cmd = [
        str(BLENDER),
        "--background",
        "--factory-startup",
        "--python",
        str(ROOT / "scripts" / "blender_cel_sample.py"),
        "--",
        str(out_dir),
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    frames = sorted((out_dir / "frames").glob("*.png")) if (out_dir / "frames").exists() else []
    recipe = out_dir / "cel_recipe.json"
    return {
        "status": "TEST_PASSED" if proc.returncode == 0 and len(frames) == 6 and recipe.exists() else "FAILED",
        "exit_code": proc.returncode,
        "frame_count": len(frames),
        "frames": [{"name": f.name, "bytes": f.stat().st_size, "sha256": sha256_file(f)} for f in frames],
        "recipe_exists": recipe.exists(),
    }


from _output_dir import get_output_root


def main() -> None:
    out_root = get_output_root()
    out_root.mkdir(parents=True, exist_ok=True)
    report = {
        "ai_video_generation": "PROHIBITED",
        "python": sys.executable,
        "unittests": run_unittests(),
        "tools_present": {
            "blender": BLENDER.exists(),
            "opentoonz": OPENTOONZ.exists(),
            "tcomposer": TCOMPOSER.exists(),
            "ffmpeg": FFMPEG.exists(),
        },
        "blender_cel_sample": (
            {"status": "SKIPPED_WITH_FLAG"}
            if "--skip-dcc" in sys.argv
            else run_blender_cel_sample(out_root / "blender_cel_sample")
        ),
    }
    report_path = out_root / "v2_local_acceptance_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Report written: {report_path}")
    print(f"Unittests passed: {report['unittests']['passed']}")
    print(f"Blender cel sample: {report['blender_cel_sample']['status']}")


if __name__ == "__main__":
    main()
