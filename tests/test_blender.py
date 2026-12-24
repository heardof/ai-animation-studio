import json
import subprocess
from pathlib import Path
import pytest

from studio.blender import (
    BlenderError,
    JSON_SENTINEL,
    find_blender,
    inspect_blend,
    probe_blender,
    render_blend_frames,
)
from studio.cli import build_parser


def test_probe_blender_not_found(monkeypatch):
    monkeypatch.setattr("studio.blender.find_blender", lambda executable=None: None)
    assert probe_blender()["status"] == "NOT_FOUND"


def test_probe_blender_ok(monkeypatch):
    monkeypatch.setattr("studio.blender.find_blender", lambda executable=None: "/fake/blender")
    def fake_run(command, **kwargs):
        return type("Result", (), {"returncode": 0, "stdout": b"Blender 5.3.1\n", "stderr": b""})()
    result = probe_blender(runner=fake_run)
    assert result["status"] == "TEST_PASSED"
    assert result["version"] == "Blender 5.3.1"


def test_inspect_blend_validates_and_parses(tmp_path, monkeypatch):
    blend = tmp_path / "scene.blend"
    blend.write_bytes(b"BLENDER-fake")
    monkeypatch.setattr("studio.blender.find_blender", lambda executable=None: "/fake/blender")
    payload = {"blender_version": "5.3.1", "resolution_x": 640, "resolution_y": 360, "fps": 24.0}
    def fake_run(command, **kwargs):
        assert "--disable-autoexec" in command
        return type("Result", (), {"returncode": 0, "stdout": f"{JSON_SENTINEL}{json.dumps(payload)}\n", "stderr": ""})()
    result = inspect_blend(blend, runner=fake_run)
    assert result["status"] == "INSPECTED_READ_ONLY"
    assert result["scene"]["resolution_x"] == 640
    assert result["ai_video_generation"] == "PROHIBITED"

    bad = tmp_path / "scene.txt"
    bad.write_text("nope", encoding="utf-8")
    with pytest.raises(BlenderError, match=".blend"):
        inspect_blend(bad, runner=fake_run)


def test_render_blend_frames_uses_safe_copy(tmp_path, monkeypatch):
    blend = tmp_path / "anim.blend"
    blend.write_bytes(b"original-blend")
    project = tmp_path / "project"
    monkeypatch.setattr("studio.blender.find_blender", lambda executable=None: "/fake/blender")
    def fake_run(command, **kwargs):
        assert "anim-source-copy.blend" in command[command.index("--disable-autoexec") + 1]
        out_dir = project / "exports" / "blender_frames" / "anim"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "frame_0001.png").write_bytes(b"png1")
        (out_dir / "frame_0002.png").write_bytes(b"png2")
        return type("Result", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()
    result = render_blend_frames(blend, project, frame_start=1, frame_end=2, runner=fake_run)
    assert result["status"] == "RENDERED"
    assert result["frame_count"] == 2
    assert result["source_preserved"] is True
    assert blend.read_bytes() == b"original-blend"
    assert Path(result["manifest_path"]).is_file()

    with pytest.raises(FileExistsError):
        render_blend_frames(blend, project, runner=fake_run)


def test_render_blend_rejects_mismatched_range(tmp_path, monkeypatch):
    blend = tmp_path / "a.blend"
    blend.write_bytes(b"x")
    monkeypatch.setattr("studio.blender.find_blender", lambda executable=None: "/fake/blender")
    with pytest.raises(BlenderError, match="together"):
        render_blend_frames(blend, tmp_path / "p", frame_start=1)


def test_blender_cli_parsers():
    args = build_parser().parse_args(["blender-check", "--executable", "blender"])
    assert args.command == "blender-check"
    args2 = build_parser().parse_args(["blender-inspect", "shot.blend"])
    assert args2.command == "blender-inspect"
    args3 = build_parser().parse_args(["blender-render", "prj_1", "shot.blend", "--frame-start", "1", "--frame-end", "2"])
    assert args3.command == "blender-render" and args3.frame_end == 2


def test_real_blender_inspect_and_render(tmp_path):
    exe = find_blender()
    if not exe:
        pytest.skip("Blender executable not installed")
    blend = tmp_path / "cube.blend"
    script = (
        "import bpy; "
        "bpy.ops.wm.read_factory_settings(use_empty=True); "
        "s = bpy.context.scene; "
        "s.render.resolution_x = 160; s.render.resolution_y = 120; s.render.fps = 24; "
        "s.frame_start = 1; s.frame_end = 2; "
        "bpy.ops.mesh.primitive_cube_add(location=(0,0,0)); "
        "cube = bpy.context.active_object; "
        "cube.keyframe_insert(data_path='rotation_euler', frame=1); "
        "cube.rotation_euler = (0.0, 0.0, 0.9); "
        "cube.keyframe_insert(data_path='rotation_euler', frame=2); "
        "bpy.ops.object.camera_add(location=(4, -4, 3), rotation=(1.1, 0, 0.785)); "
        "s.camera = bpy.context.active_object; "
        f"bpy.ops.wm.save_as_mainfile(filepath={str(blend)!r})"
    )
    res = subprocess.run([exe, "--background", "--factory-startup", "--python-expr", script],
                         capture_output=True, timeout=60, check=False)
    assert res.returncode == 0 and blend.is_file()

    info = inspect_blend(blend, executable=exe, timeout=60)
    assert info["status"] == "INSPECTED_READ_ONLY"
    assert info["scene"]["resolution_x"] == 160
    assert info["scene"]["resolution_y"] == 120
    assert info["scene"]["frame_end"] == 2

    rendered = render_blend_frames(blend, tmp_path / "project", frame_start=1, frame_end=2, executable=exe, timeout=120)
    assert rendered["status"] == "RENDERED"
    assert rendered["frame_count"] == 2
    assert rendered["source_preserved"] is True
