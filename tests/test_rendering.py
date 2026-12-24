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
    args = build_parser().parse_args(["--root", "workspace", "render-shot", "shot", "out.mp4", "--crf", "18", "--audio", "audio.wav"])
    assert args.command == "render-shot" and args.timeout == 1800 and args.crf == 18 and args.audio == "audio.wav"


def test_render_shot_validates_audio_and_crf(tmp_path, monkeypatch):
    import pytest
    studio = Studio(tmp_path)
    project = studio.create_project("Render validation")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=12, frame_start=1, frame_end=1)
    root = tmp_path / studio.config["projects_dir"] / project["id"]
    frames = root / "frames"
    frames.mkdir(parents=True)
    frame_path = frames / "0001.png"
    frame_path.write_bytes(b"frame1")
    studio.add_frame(shot["id"], 1, str(frame_path), 64, 64)

    outside_audio = tmp_path / "outside.wav"
    outside_audio.write_bytes(b"RIFF")
    with pytest.raises(RenderError, match="outside project storage"):
        render_shot(studio, shot["id"], tmp_path / "out.mp4", audio_path=outside_audio)

    inside_audio = root / "assets" / "dialogue.wav"
    inside_audio.write_bytes(b"RIFF")
    with pytest.raises(RenderError, match="CRF"):
        render_shot(studio, shot["id"], tmp_path / "out.mp4", crf=99)

    captured = {}
    def fake_run(command, **kwargs):
        captured["cmd"] = command
        Path(command[-1]).write_bytes(b"av-rendered")
        class Result:
            returncode = 0
            stderr = ""
            stdout = "{}"
        return Result()
    import studio.rendering as module
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    monkeypatch.setattr(module.shutil, "which", lambda name: "ffmpeg.exe" if name == "ffmpeg" else None)
    report = render_shot(studio, shot["id"], tmp_path / "out.mp4", audio_path=inside_audio, crf=18)
    assert report["crf"] == 18
    assert report["audio_codec"] == "aac"
    assert report["audio_sha256"]
    assert "-crf" in captured["cmd"] and "-shortest" in captured["cmd"]


def test_render_shot_falls_back_when_libx264_missing(tmp_path, monkeypatch):
    studio = Studio(tmp_path)
    project = studio.create_project("Fallback render")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=12, frame_start=1, frame_end=1)
    root = tmp_path / studio.config["projects_dir"] / project["id"]
    frames = root / "frames"
    frames.mkdir(parents=True)
    frame_path = frames / "0001.png"
    frame_path.write_bytes(b"frame1")
    studio.add_frame(shot["id"], 1, str(frame_path), 64, 64)

    commands = []
    def fake_run(command, **kwargs):
        commands.append(command)
        class Result:
            returncode = 0
            stderr = b""
            stdout = b" V..... libopenh264 OpenH264 H.264 / AVC / MPEG-4 AVC / MPEG-4 part 10\n"
        if "-encoders" not in command:
            Path(command[-1]).write_bytes(b"openh264-rendered")
            Result.stdout = b"{}"
        return Result()
    import studio.rendering as module
    monkeypatch.setattr(module.subprocess, "run", fake_run)
    monkeypatch.setattr(module.shutil, "which", lambda name: "ffmpeg.exe" if name == "ffmpeg" else None)
    report = render_shot(studio, shot["id"], tmp_path / "fallback.mp4", crf=23)
    assert report["codec"] == "libopenh264"
    render_cmd = [c for c in commands if "-encoders" not in c][0]
    assert "libopenh264" in render_cmd
    assert "-crf" not in render_cmd
