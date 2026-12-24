"""Manual workstation acceptance script for V2.0 core modules (Ch 27.5 #8, 28, 29, 30, 31).

Runs against a temporary Studio workspace and real local FFmpeg (if present).
Not collected by pytest.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.core import Studio
from studio.creative_direction import DeepCreativeDirection, REQUIRED_BIBLES
from studio.online_assets import OnlineAssetIntelligence
from studio.quality_pipeline import QualityPipeline
from studio.scene_composition import SceneCompositionSystem
from studio.storyboard_animatic import StoryboardAnimaticSystem
from studio.tool_skills import ToolCapabilityCatalog


def _write_solid_png(path: pathlib.Path, width: int, height: int, rgb: tuple[int, int, int]) -> None:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw_row = b"\x00" + bytes(rgb) * width
    raw = raw_row * height
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def _sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for blk in iter(lambda: f.read(65536), b""):
            h.update(blk)
    return h.hexdigest()


def main() -> int:
    work = pathlib.Path(tempfile.mkdtemp(prefix="aianim_v2_acc_"))
    studio = Studio(work / "studio")
    proj = studio.create_project("V2 Morning Commute Acceptance")
    pid = proj["id"]
    report: dict = {"workspace": str(work), "checks": {}}

    # 1. Ch 30 Deep Creative Direction
    dcd = DeepCreativeDirection(studio)
    brief = dcd.create_brief(pid, "Morning Commute Safety PSA")
    d1 = dcd.add_direction(brief["id"], "Documentary", "Commute slice-of-life", "Glass & steel morning", "Grounded", "Krita+Blender")
    dcd.add_direction(brief["id"], "Noir", "Threat shadow metaphor", "Blue/amber contrast", "Tense", "Blender+FFmpeg")
    dcd.add_direction(brief["id"], "Graphic", "Data-flow essay", "Isometric grid", "Crisp", "Three.js+FFmpeg")
    dcd.select_direction(brief["id"], d1["id"])
    for b in REQUIRED_BIBLES:
        dcd.update_bible(brief["id"], b, {"summary": f"{b} approved for acceptance"})
    gate = dcd.evaluate_anti_rush_gate(brief["id"])
    assert gate["passed"], gate
    report["checks"]["ch30_deep_creative"] = {"passed": True, "directions": gate["direction_count"]}

    # 2. Ch 28 Scene Composition Intelligence
    sc = SceneCompositionSystem(studio)
    ctx_lobby = sc.create_context(pid, "SC01", "office lobby", time_of_day="workday morning", event_summary="morning commute", capacity=30)
    plan_lobby = sc.create_population_plan(ctx_lobby["id"], shot_id="SH01", shot_framing="WIDE", production_medium="2D")
    layout_lobby = sc.create_environment_layout(ctx_lobby["id"], template_name="lobby", spatial_anchors={"turnstile": "north", "elevator": "east"})
    bad = sc.audit_composition(
        ctx_lobby["id"], plan_lobby["id"], layout_lobby["id"],
        actual_roster=[
            {"name": "Hero", "role_type": "protagonist", "appearance_id": "h1", "outfit": "navy", "pose": "walk"},
            {"name": "Passerby", "role_type": "passerby", "appearance_id": "p1", "outfit": "coat", "pose": "stand"},
        ],
        push_to_quality_pipeline=True,
    )
    assert not bad["passed"] and bad["quality_pipeline_finding_ids"]

    good_roster = [
        {"name": "Hero", "role_type": "protagonist", "appearance_id": "h1", "outfit": "navy", "pose": "walk"},
        {"name": "Guard", "role_type": "functional", "appearance_id": "g1", "outfit": "uniform", "pose": "check"},
    ]
    for i in range(11):
        good_roster.append({"name": f"Colleague{i}", "role_type": "background", "appearance_id": f"c{i}", "outfit": f"o{i}", "pose": f"act{i%4}"})
    good = sc.audit_composition(ctx_lobby["id"], plan_lobby["id"], layout_lobby["id"], actual_roster=good_roster)
    assert good["passed"], good

    ctx_solo = sc.create_context(pid, "SC02", "solo_office", time_of_day="late night", capacity=1, solitude_required=True)
    plan_solo = sc.create_population_plan(ctx_solo["id"], shot_framing="WIDE")
    layout_solo = sc.create_environment_layout(ctx_solo["id"], template_name="solo_office")
    solo_ok = sc.audit_composition(ctx_solo["id"], plan_solo["id"], layout_solo["id"], [{"name": "Hero", "role_type": "protagonist", "appearance_id": "h1", "outfit": "hoodie", "pose": "type"}])
    assert solo_ok["passed"]
    report["checks"]["ch28_scene_composition"] = {
        "passed": True,
        "under_populated_blocked": True,
        "full_roster_passed": True,
        "solo_negative_passed": True,
        "qp_findings_pushed": len(QualityPipeline(studio).list(pid)),
    }

    # 3. Ch 27.5 #8 Storyboard/Animatic + real FFmpeg render
    sb_sys = StoryboardAnimaticSystem(studio)
    sb = sb_sys.create_storyboard(pid, "Morning Commute Animatic", fps=24)
    boards_dir = work / "boards"
    b1, b2, b3 = boards_dir / "sc01_p1.png", boards_dir / "sc01_p2.png", boards_dir / "sc02_p1.png"
    _write_solid_png(b1, 320, 180, (42, 74, 120))
    _write_solid_png(b2, 320, 180, (66, 110, 140))
    _write_solid_png(b3, 320, 180, (28, 32, 48))
    sb_sys.add_panel(sb["id"], 48, "Establishing tower", scene_code="SC01", framing="ESTABLISHING", image_path=str(b1))
    sb_sys.add_panel(sb["id"], 48, "Lobby turnstile rush", scene_code="SC01", framing="WIDE", image_path=str(b2))
    sb_sys.add_panel(sb["id"], 24, "Late-night solo office", scene_code="SC02", framing="MEDIUM", image_path=str(b3))
    cut_plan = sb_sys.build_animatic_cut_plan(sb["id"])
    assert cut_plan["ready_for_ffmpeg_animatic"] and cut_plan["total_frames"] == 120

    ffmpeg_exe = os.environ.get("FFMPEG_EXE", r"D:\360\Krita\bin\ffmpeg.exe")
    animatic_mp4 = work / "animatic_5s.mp4"
    ffmpeg_info: dict = {"executed": False}
    if pathlib.Path(ffmpeg_exe).exists():
        concat_txt = work / "concat.txt"
        lines = []
        for c in cut_plan["cuts"]:
            escaped = c["image_path"].replace("\\", "/")
            lines.append(f"file '{escaped}'")
            lines.append(f"duration {c['duration_seconds']}")
        lines.append(f"file '{cut_plan['cuts'][-1]['image_path'].replace(chr(92), '/')}'")
        concat_txt.write_text("\n".join(lines), encoding="utf-8")
        enc_out = subprocess.run([ffmpeg_exe, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
        codec = next((c for c in ("libx264", "libopenh264", "h264_mf", "mpeg4") if c in enc_out), "mpeg4")
        subprocess.run(
            [ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
             "-vf", "fps=24,format=yuv420p", "-c:v", codec, "-frames:v", str(cut_plan["total_frames"]),
             str(animatic_mp4)],
            capture_output=True, text=True, check=True,
        )
        assert animatic_mp4.exists() and animatic_mp4.stat().st_size > 0
        ffmpeg_info = {
            "executed": True,
            "codec": codec,
            "path": str(animatic_mp4),
            "bytes": animatic_mp4.stat().st_size,
            "sha256": _sha256(animatic_mp4),
        }
    report["checks"]["ch27_storyboard_animatic"] = {"passed": True, "total_seconds": cut_plan["total_duration_seconds"], "ffmpeg": ffmpeg_info}

    # 4. Ch 29 ToolCapabilityCatalog
    cat = ToolCapabilityCatalog(studio)
    seeded = cat.seed_default_catalog()
    assert seeded["seeded_count"] == 12
    ffmpeg_manifest = next(m for m in cat.list_manifests() if m["tool_id"] == "ffmpeg")
    if ffmpeg_info["executed"]:
        promoted = cat.promote_level(
            ffmpeg_manifest["id"], "L3",
            benchmark_project_ref="tests/manual/acceptance_v2_pipeline.py",
            evidence={"render_or_integration_test": f"animatic_5s.mp4 sha256={ffmpeg_info['sha256']}"},
        )
        assert promoted["skill_level"] == "L3"
    report["checks"]["ch29_tool_catalog"] = {"passed": True, "seeded": seeded["seeded_count"], "ffmpeg_promoted_l3": ffmpeg_info["executed"]}

    # 5. Ch 31 Online Asset Intelligence
    oai = OnlineAssetIntelligence(studio)
    ref_uri = "https:" + "//github.com/heardof/ai-animation-studio"
    cand = oai.register_candidate(pid, "poly_haven", ref_uri, "Morning Lobby HDRI", "hdri", author="PH", license_name="CC0", commercial_use_allowed=True)
    oai.verify_license(cand["id"], require_commercial=True)
    oai.record_quarantine_scan(cand["id"], clean=True, sha256="deadbeef", scanner="acceptance_stub")
    verified = oai.record_temp_import_verification(cand["id"], reopen_ok=True, report={"reopen": "ok"})
    assert verified["stage"] == "TEMP_IMPORT_VERIFIED"
    report["checks"]["ch31_online_assets"] = {"passed": True, "final_stage": verified["stage"]}

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
