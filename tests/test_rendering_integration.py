import json
import shutil
from pathlib import Path
import pytest
from PIL import Image
from studio.core import Studio
from studio.rendering import render_shot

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
    stream = metadata["probe"]["streams"][0]
    assert int(stream["width"]) == 64 and int(stream["height"]) == 48
    assert stream["codec_name"] == "h264"
    duration = float(metadata["probe"]["format"]["duration"])
    assert 0.8 <= duration <= 1.2
