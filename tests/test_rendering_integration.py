import json
import math
import shutil
import struct
import wave
from pathlib import Path
import pytest
from PIL import Image
from studio.core import Studio
from studio.rendering import render_shot


def _write_sine_wav(path: Path, duration_seconds: float = 1.0, sample_rate: int = 16000) -> None:
    count = int(duration_seconds * sample_rate)
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        frames = b"".join(
            struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440.0 * i / sample_rate)))
            for i in range(count)
        )
        wav_file.writeframes(frames)


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg/ffprobe required")
def test_real_ffmpeg_render_and_probe(tmp_path):
    studio = Studio(tmp_path / "studio")
    project = studio.create_project("Platform render")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=2, frame_start=1, frame_end=2)
    project_root = studio.root / studio.config["projects_dir"] / project["id"]
    frames = project_root / "frames"
    frames.mkdir(parents=True)
    colors = [(240, 20, 30), (20, 40, 240)]
    for frame_no, color in enumerate(colors, start=1):
        path = frames / f"{frame_no:04}.png"
        Image.new("RGB", (64, 48), color).save(path)
        studio.add_frame(shot["id"], frame_no, str(path), 64, 48)
    output = tmp_path / "delivery.mp4"
    report = render_shot(studio, shot["id"], output)
    assert report["status"] == "VERIFIED"
    assert report["frame_count"] == 2 and report["width"] == 64 and report["height"] == 48
    assert output.is_file() and output.stat().st_size > 0
    metadata = json.loads(Path(str(output) + ".report.json").read_text(encoding="utf-8"))
    video_streams = [s for s in metadata["probe"]["streams"] if s.get("codec_type", "video") == "video"]
    assert len(video_streams) == 1
    stream = video_streams[0]
    assert int(stream["width"]) == 64 and int(stream["height"]) == 48
    assert stream["codec_name"] == "h264"
    duration = float(metadata["probe"]["format"]["duration"])
    assert 0.8 <= duration <= 1.2


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg/ffprobe required")
def test_real_ffmpeg_render_with_audio_and_crf(tmp_path):
    studio = Studio(tmp_path / "studio_av")
    project = studio.create_project("AV render")
    shot = studio.create_shot(project["id"], "AV Shot", 1, fps=24, frame_start=1, frame_end=24)
    project_root = studio.root / studio.config["projects_dir"] / project["id"]
    frames = project_root / "frames"
    frames.mkdir(parents=True)
    for frame_no in range(1, 25):
        path = frames / f"{frame_no:04}.png"
        Image.new("RGB", (320, 240), (frame_no * 10 % 255, 80, 160)).save(path)
        studio.add_frame(shot["id"], frame_no, str(path), 320, 240)
    audio = project_root / "assets" / "tone.wav"
    _write_sine_wav(audio, duration_seconds=1.2)
    output = tmp_path / "delivery_av.mp4"
    report = render_shot(studio, shot["id"], output, audio_path=audio, crf=20)
    assert report["status"] == "VERIFIED"
    assert report["frame_count"] == 24 and report["crf"] == 20 and report["audio_codec"] == "aac"
    streams = report["probe"]["streams"]
    types = {s["codec_type"]: s for s in streams}
    assert types["video"]["codec_name"] == "h264"
    assert int(types["video"]["width"]) == 320 and int(types["video"]["height"]) == 240
    assert types["audio"]["codec_name"] == "aac"
    duration = float(report["probe"]["format"]["duration"])
    assert 0.9 <= duration <= 1.3
