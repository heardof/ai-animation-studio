import json
import pytest

from studio.asset_library import AssetLibraryError, UnifiedAssetLibrary
from studio.cli import build_parser
from studio.core import Studio
from studio.quality_pipeline import QualityPipeline, QualityPipelineError
from studio.reference_assets import add_reference_asset
from studio.review_model import evaluate_script_scores, list_review_perspectives
from studio.visual_style import VisualStyleSystem
from studio.voice_production import VoiceProductionError, VoiceProductionSystem


def test_unified_asset_library_lifecycle_lock_and_legacy_sync(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("V2 Assets")
    p1 = tmp_path / "hero_v1.png"
    p2 = tmp_path / "hero_v2.png"
    p1.write_bytes(b"v1-bytes")
    p2.write_bytes(b"v2-bytes")

    lib = UnifiedAssetLibrary(studio)
    asset = lib.register(
        project["id"], "character", "Hero Sheet", p1,
        tags=["lead", "hero"],
        license_info={"license_name": "CC-BY-4.0", "author": "Studio", "attribution_required": True, "commercial_use_allowed": True},
    )
    assert asset["version"] == 1 and asset["attribution_required"] is True and asset["commercial_use_allowed"] is True

    revised = lib.revise(asset["id"], p2, "clean ink pass")
    assert revised["version"] == 2 and len(revised["versions"]) == 2

    restored = lib.restore_version(asset["id"], 1, "rollback to approved v1")
    assert restored["version"] == 3 and restored["sha256"] == asset["sha256"]

    lib.set_lock(asset["id"], True)
    with pytest.raises(PermissionError, match="USER_LOCKED"):
        lib.revise(asset["id"], p2, "should fail")
    with pytest.raises(PermissionError, match="USER_LOCKED"):
        lib.set_status(asset["id"], "ARCHIVED")
    lib.set_lock(asset["id"], False)
    archived = lib.set_status(asset["id"], "ARCHIVED", "done")
    assert archived["status"] == "ARCHIVED"

    # Legacy sync idempotency
    legacy_file = tmp_path / "legacy.png"
    legacy_file.write_bytes(b"legacy-bytes")
    studio.register_asset(project["id"], "sketch", legacy_file)
    add_reference_asset(studio, project["id"], "style", "Cel Style", legacy_file, "desc", ["cel"], {"k": "v"})
    first = lib.sync_legacy_assets(project["id"])
    second = lib.sync_legacy_assets(project["id"])
    assert first["imported"] == {"assets": 1, "reference_assets": 1}
    assert second["imported"] == {"assets": 0, "reference_assets": 0}


def test_unified_quality_pipeline_three_tiers_recheck_and_gate(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("V2 Quality")
    pipe = QualityPipeline(studio)

    f1 = pipe.create_finding(project["id"], "TECHNICAL", "MISSING_FRAME", "CRITICAL", "Missing frame 12")
    f2 = pipe.create_finding(project["id"], "ARTISTIC", "PACING", "WARNING", "Slow opening beat")
    assert f1["subjective"] is False and f2["subjective"] is True
    assert pipe.gate_summary(project["id"])["hard_gate_passed"] is False

    with pytest.raises(QualityPipelineError, match="note is required"):
        pipe.decide(f2["id"], "REJECTED", "Director", "")
    pipe.decide(f1["id"], "RESOLVED", "Animator", "Fixed frame 12")
    failed = pipe.recheck(f1["id"], "QA", passed=False, note="Still black")
    assert failed["status"] == "RECHECK_FAILED"
    assert pipe.gate_summary(project["id"])["hard_gate_passed"] is False

    passed = pipe.recheck(f1["id"], "QA", passed=True, note="Verified frame 12")
    assert passed["status"] == "RECHECK_PASSED"
    assert pipe.gate_summary(project["id"])["hard_gate_passed"] is True
    assert len(passed["events"]) == 4

    studio.add_defect(project["id"], "MAJOR", "color_drift", "Shift in scene 2")
    assert pipe.sync_legacy_findings(project["id"])["imported"]["defects"] == 1
    assert pipe.sync_legacy_findings(project["id"])["imported"]["defects"] == 0


def test_visual_style_system_and_legacy_mapping(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("V2 Style")
    ref_file = tmp_path / "style.png"
    ref_file.write_bytes(b"style-img")
    add_reference_asset(studio, project["id"], "style", "Painted Ink", ref_file, "Legacy style", ["ink"], {})

    sys = VisualStyleSystem(studio)
    style = sys.create(
        project["id"],
        "Ghibli-inspired 2D",
        style={"palette": "warm-daylight"},
        technique={"medium": "2d-hand-drawn"},
        render_recipe={"tool": "krita+ffmpeg", "fps": 24},
    )
    assert style["status"] == "DRAFT"
    assert sys.approve(style["id"])["status"] == "APPROVED"

    mapped = sys.map_legacy_style_references(project["id"])
    assert mapped["mapped_count"] == 1
    assert sys.map_legacy_style_references(project["id"])["mapped_count"] == 0


def test_four_review_perspectives_and_five_dim_script_score():
    perspectives = list_review_perspectives()
    assert {p["id"] for p in perspectives} == {"creative_director", "screenwriter", "animation_director", "audience"}
    report = evaluate_script_scores(
        {"story_structure": 90, "character_arc": 85, "dialogue_voice": 88, "visual_storytelling": 92, "production_feasibility": 80},
        evidence_tags={"dialogue_voice": ["natural_opening"]},
        reviewer_perspective="creative_director",
    )
    assert report["passed"] is True and report["subjective"] is True
    assert 85 <= report["weighted_score"] <= 90


def test_voice_production_four_modules(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("V2 Voice")
    shot = studio.create_shot(project["id"], "Opening", 1, fps=24, frame_start=1, frame_end=48)
    proj_dir = tmp_path / studio.config["projects_dir"] / project["id"]
    clip_file = proj_dir / "assets" / "line01.wav"
    clip_file.write_bytes(b"RIFF-fake-wav")

    outside = tmp_path / "outside.wav"
    outside.write_bytes(b"RIFF-bad")

    voice = VoiceProductionSystem(studio)
    profile = voice.design_profile(
        project["id"], "Narrator",
        language="zh-CN", accent="standard",
        style_tags=["warm", "calm"],
        auditions=["take_a", "take_b", "take_c"],
        license_notes="in-house recording",
    )
    approved = voice.approve_profile(profile["id"], "take_b")
    assert approved["status"] == "APPROVED" and approved["approved_audition"] == "take_b"

    with pytest.raises(VoiceProductionError, match="project storage"):
        voice.import_clip(profile["id"], outside, "你好，欢迎。")

    clip = voice.import_clip(profile["id"], clip_file, "你好，欢迎。", shot_id=shot["id"], duration_ms=1200)
    assert clip["asset_id"].startswith("ast2_")
    edited = voice.set_pronunciation(clip["id"], {"你好": "ni3 hao3"})
    synced = voice.set_sync(clip["id"], 1, 29, [{"frame": 1, "viseme": "open"}])
    assert edited["pronunciation"]["你好"] == "ni3 hao3"
    assert synced["start_frame"] == 1 and synced["end_frame"] == 29 and len(synced["lip_sync"]) == 1
    assert len(voice.list_clips(project["id"], shot["id"])) == 1


def test_v2_cli_parsers():
    p = build_parser()
    assert p.parse_args(["asset-library-list"]).command == "asset-library-list"
    assert p.parse_args(["quality-pipeline-gate", "prj_1"]).command == "quality-pipeline-gate"
    assert p.parse_args(["visual-style-list"]).command == "visual-style-list"
    assert p.parse_args(["review-perspectives"]).command == "review-perspectives"
    assert p.parse_args(["script-score", json.dumps({"story_structure": 80})]).command == "script-score"
    assert p.parse_args(["voice-clip-list", "prj_1"]).command == "voice-clip-list"
