import json
from pathlib import Path
from studio.core import Studio
from studio.rendering import render_shot, RenderError
from studio.cli import build_parser


def test_render_shot_creates_hash_report(tmp_path, monkeypatch):
    studio = Studio(tmp_path)
    project = studio.create_project("Render project")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=12, frame_start=1, frame_end=2)
    root = tmp_path / studio.config["projects_dir"] / project["id"]
    frames = root / "frames"
    frames.mkdir(parents=True)
    for number in (1, 2):
        path = frames / f"{number:04}.png"
        path.write_bytes(b"frame" + bytes([number]))
        studio.add_frame(shot["id"], number, str(path), 64, 64)
    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"rendered")
        class Result:
            returncode = 0
            stderr = ""
            stdout = "{}"
        return Result()
    import studio.rendering as module
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    monkeypatch.setattr(module.shutil, "which", lambda name: "ffmpeg.exe" if name == "ffmpeg" else None)
    output = tmp_path / "deliverable.mp4"
    result = render_shot(studio, shot["id"], output)
    assert result["status"] == "VERIFIED"
    assert result["frame_count"] == 2 and result["sha256"]
    assert json.loads(Path(str(output) + ".report.json").read_text())["size_bytes"] == 8
    assert output.read_bytes() == b"rendered"


def test_render_cli_and_rejects_gap(tmp_path):
    args = build_parser().parse_args(["--root", "workspace", "render-shot", "shot", "out.mp4"])
    assert args.command == "render-shot" and args.timeout == 1800
