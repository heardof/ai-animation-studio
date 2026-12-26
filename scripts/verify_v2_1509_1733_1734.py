"""Live local verification for V2-1733, V2-1734, and V2-1509 full-chain evidence.

Runs strictly read-only / isolated temp-dir probes against real Windows tools
in D:\\360\\ and verifies all real manifests produced in D:\\ai-animation-studio-output.
Zero AI video generation; zero network calls.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio.alternative_routes import recommend_alternative_routes  # noqa: E402
from studio.install_verification import verify_installed_tool  # noqa: E402

REAL_TOOLS = {
    "ffmpeg": r"D:\360\Krita\bin\ffmpeg.exe",
    "ffprobe": r"D:\360\Krita\bin\ffprobe.exe",
    "blender": r"D:\360\Blender\blender.exe",
    "krita": r"D:\360\Krita\bin\krita.exe",
    "opentoonz": r"D:\360\OpenToonz\OpenToonz.exe",
}


def check_v2_1734() -> dict:
    cases = [
        ("opentoonz", ["blender", "krita"], "allow_reduced"),
        ("blender", ["opentoonz", "krita"], "allow_reduced"),
        ("ffmpeg", ["blender", "krita"], "allow_deferred"),
        ("ffprobe", ["ffmpeg"], "allow_reduced"),
    ]
    results = []
    for missing, available, floor in cases:
        rec = recommend_alternative_routes(missing, available, quality_floor=floor)
        text_blob = json.dumps(rec, ensure_ascii=False).lower()
        assert "sora" not in text_blob and "runway" not in text_blob
        assert rec.get("approval_required", True) is True
        results.append({
            "missing": missing,
            "quality_floor": floor,
            "route_count": len(rec.get("recommended_routes", rec.get("routes", []))),
            "status": "PASSED",
        })
    return {"status": "TEST_PASSED", "cases": results}


def check_v2_1733() -> dict:
    reports = {}
    for tool_id, exe in REAL_TOOLS.items():
        if not Path(exe).is_file():
            reports[tool_id] = {"status": "MISSING_BINARY", "executable": exe}
            continue
        res = verify_installed_tool(tool_id, executable=exe, timeout_seconds=45)
        reports[tool_id] = {
            "status": res.get("status"),
            "version_probe": (res.get("version_probe") or {}).get("status"),
            "smoke_probe": (res.get("smoke_probe") or {}).get("status"),
            "smoke_kind": (res.get("smoke_probe") or {}).get("kind"),
        }
    core_ok = all(
        reports[t]["smoke_probe"] == "PASSED" or reports[t]["status"] in {"VERIFIED", "VERSION_ONLY", "PASSED"}
        for t in ("ffmpeg", "ffprobe", "blender")
        if t in reports
    )
    return {"status": "TEST_PASSED" if core_ok else "PARTIAL", "tools": reports}


def check_v2_1509() -> dict:
    d_out = Path(r"D:\ai-animation-studio-output")
    repo_out = ROOT / "output"
    required = {
        "public_asset_probe": repo_out / "public_assets_live_probe.json",
        "public_asset_e2e": d_out / "public_asset_e2e" / "public_asset_e2e_manifest.json",
        "multiscene_30s": d_out / "multiscene_30s" / "multiscene_manifest.json",
        "motion_stability": d_out / "multiscene_30s" / "stability_report.json",
        "sample_2d_10s": d_out / "sample_2d_10s" / "sample_2d_manifest.json",
        "multistyle_3ways": d_out / "multistyle_3ways" / "multistyle_manifest.json",
        "pilot_dossier": repo_out / "morning_office_pilot_dossier.json",
    }
    fallback_dirs = {
        "multiscene_30s": repo_out / "multiscene_30s" / "multiscene_manifest.json",
        "motion_stability": repo_out / "multiscene_30s" / "stability_report.json",
    }
    stages = {}
    for name, path in required.items():
        actual = path if path.exists() else fallback_dirs.get(name, path)
        if not actual.exists():
            stages[name] = {"exists": False, "path": str(actual)}
            continue
        data = json.loads(actual.read_text(encoding="utf-8"))
        stages[name] = {
            "exists": True,
            "path": str(actual),
            "bytes": actual.stat().st_size,
            "ai_video_generation": data.get("ai_video_generation", "NOT_SET"),
            "status": data.get("status", "PRESENT"),
        }
    all_present = all(v["exists"] for v in stages.values())
    return {"status": "TEST_PASSED" if all_present else "PARTIAL", "stages": stages}


def main() -> None:
    report = {
        "ai_video_generation": "PROHIBITED",
        "v2_1734_alternative_routes": check_v2_1734(),
        "v2_1733_install_verification": check_v2_1733(),
        "v2_1509_full_chain_evidence": check_v2_1509(),
    }
    out_file = ROOT / "output" / "v2_remaining_local_verification.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
