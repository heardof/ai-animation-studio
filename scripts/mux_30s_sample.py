"""Generate 30.0s procedural WAV audio bed and mux the 3 rendered shots into a valid MP4."""
from __future__ import annotations

import math
import struct
import subprocess
import wave
from pathlib import Path

from _output_dir import get_output_root

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = get_output_root() / "multiscene_30s"
FFMPEG = Path(r"D:\360\Krita\bin\ffmpeg.exe")


def write_bed_wav(path: Path, duration: int = 30, sample_rate: int = 24000) -> None:
    total = sample_rate * duration
    buf = bytearray()
    for i in range(total):
        scene_idx = (i // (sample_rate * 10)) % 3
        freq = 220.0 + 110.0 * scene_idx
        env = 0.25 + (0.45 if (i % (sample_rate * 10)) < int(sample_rate * 0.25) else 0.0)
        sample = int(3000.0 * math.sin(2.0 * math.pi * freq * i / sample_rate) * env)
        buf.extend(struct.pack("<h", sample))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(buf)


def main() -> None:
    wav_path = OUT_DIR / "bed_30s.wav"
    concat_txt = OUT_DIR / "concat_list.txt"
    final_mp4 = OUT_DIR / "morning_office_30s.mp4"
    write_bed_wav(wav_path)
    concat_txt.write_text(
        "file 'shot_01_entrance.mp4'\nfile 'shot_02_lobby.mp4'\nfile 'shot_03_office.mp4'\n",
        encoding="utf-8",
    )
    cmd = [
        str(FFMPEG),
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_txt),
        "-i",
        str(wav_path),
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
        str(final_mp4),
    ]
    proc = subprocess.run(cmd, cwd=str(OUT_DIR), capture_output=True, text=True, check=False)
    print("WAV bytes:", wav_path.stat().st_size)
    print("FFmpeg exit:", proc.returncode)
    print("MP4 bytes:", final_mp4.stat().st_size if final_mp4.exists() else 0)
    if proc.returncode != 0:
        print(proc.stderr[-600:])


if __name__ == "__main__":
    main()
