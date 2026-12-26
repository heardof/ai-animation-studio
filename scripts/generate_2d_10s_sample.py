"""Generate a real 10.0s, 24fps (240 unique frames) 2D layered animated sample + audio MP4.

Uses pure Python stdlib (zlib + struct PNG writer + wave audio) and FFmpeg for muxing.
Outputs to D:\\ai-animation-studio-output\\sample_2d_10s (via scripts._output_dir).
Zero AI video generation; zero external API keys; zero third-party Python deps.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import subprocess
import wave
import zlib
from pathlib import Path

from _output_dir import get_output_root

FFMPEG = Path(r"D:\360\Krita\bin\ffmpeg.exe")
FFPROBE = Path(r"D:\360\Krita\bin\ffprobe.exe")
WIDTH, HEIGHT = 320, 180
FPS = 24
DURATION = 10
TOTAL_FRAMES = FPS * DURATION


def write_png_rgb(path: Path, width: int, height: int, rgb_rows: bytes) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb_rows[y * stride : (y + 1) * stride])
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 1)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def _build_base_bg() -> bytes:
    buf = bytearray(WIDTH * HEIGHT * 3)
    for y in range(HEIGHT):
        if y < 130:
            r = 160 + (y * 55) // 130
            g = 205 + (y * 30) // 130
            b = 242
        else:
            r, g, b = 98, 128, 102
        row = bytes((r, g, b)) * WIDTH
        off = y * WIDTH * 3
        buf[off : off + WIDTH * 3] = row
    return bytes(buf)


BASE_BG = _build_base_bg()
BLDG_DARK = bytes((112, 132, 160))
BLDG_LIGHT = bytes((132, 148, 172))
LANE_COLOR = bytes((230, 232, 224))
BODY_COLOR = bytes((44, 108, 210))
HEAD_COLOR = bytes((245, 206, 176))
ARM_COLOR = bytes((34, 88, 180))


def _fill_rect(buf: bytearray, x0: int, y0: int, x1: int, y1: int, color: bytes) -> None:
    cx0 = max(0, x0)
    cx1 = min(WIDTH, x1)
    if cx1 <= cx0:
        return
    span = color * (cx1 - cx0)
    for y in range(max(0, y0), min(HEIGHT, y1)):
        off = (y * WIDTH + cx0) * 3
        buf[off : off + len(span)] = span


def render_frame(idx: int) -> bytes:
    t = idx / FPS
    cam_shift = int(t * 14.0)
    char_x = int(40 + t * 23.0)
    char_y = int(112 - abs(math.sin(t * 5.0)) * 18.0)
    arm_swing = int(math.sin(t * 8.0) * 10.0)
    buf = bytearray(BASE_BG)

    # Parallax building silhouettes (drawn as fast horizontal spans)
    start_tile = -(cam_shift % 120)
    for tile_x in range(start_tile - 120, WIDTH + 120, 120):
        _fill_rect(buf, tile_x + 15, 55, tile_x + 63, 130, BLDG_DARK)
        _fill_rect(buf, tile_x + 72, 78, tile_x + 109, 130, BLDG_LIGHT)

    # Moving ground lane dashes
    lane_start = -((cam_shift * 2) % 36)
    for lx in range(lane_start - 36, WIDTH + 36, 36):
        _fill_rect(buf, lx, 148, lx + 18, 153, LANE_COLOR)

    # 2D stylized character (body + head + swinging arm)
    _fill_rect(buf, char_x - 10, char_y, char_x + 11, char_y + 29, BODY_COLOR)
    head_cy = char_y - 11
    for dy in range(-9, 10):
        rem = 90 - dy * dy
        if rem >= 0:
            half_w = int(math.isqrt(rem))
            py = head_cy + dy
            if 0 <= py < HEIGHT:
                _fill_rect(buf, char_x - half_w, py, char_x + half_w + 1, py + 1, HEAD_COLOR)
    arm_x = char_x + 10 + arm_swing // 2
    _fill_rect(buf, arm_x - 3, char_y + 4, arm_x + 4, char_y + 21, ARM_COLOR)
    return bytes(buf)


def write_wav(path: Path) -> None:
    sr = 24000
    buf = bytearray()
    for i in range(sr * DURATION):
        freq = 261.63 if (i // (sr * 5)) % 2 == 0 else 329.63
        sample = int(2800.0 * math.sin(2.0 * math.pi * freq * i / sr) * (0.25 + 0.2 * math.sin(2.0 * math.pi * 2.0 * i / sr)))
        buf.extend(struct.pack("<h", sample))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(buf)


def main() -> None:
    out_dir = get_output_root() / "sample_2d_10s"
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    hashes: set[str] = set()
    print(f"Generating {TOTAL_FRAMES} frames -> {frames_dir}", flush=True)
    for i in range(TOTAL_FRAMES):
        p = frames_dir / f"frame_{i + 1:04d}.png"
        write_png_rgb(p, WIDTH, HEIGHT, render_frame(i))
        hashes.add(hashlib.sha256(p.read_bytes()).hexdigest())
        if (i + 1) % 24 == 0 or i + 1 == TOTAL_FRAMES:
            print(f"  [{i + 1:3d}/{TOTAL_FRAMES}] frames rendered ({(i + 1) // 24}s)", flush=True)
    print("Generating 10s WAV audio...", flush=True)
    wav_path = out_dir / "audio_10s.wav"
    write_wav(wav_path)
    mp4_path = out_dir / "sample_2d_10s.mp4"
    cmd = [
        str(FFMPEG), "-y",
        "-framerate", str(FPS),
        "-i", str(frames_dir / "frame_%04d.png"),
        "-i", str(wav_path),
        "-c:v", "libopenh264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-shortest",
        str(mp4_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        cmd[cmd.index("libopenh264")] = "mpeg4"
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    manifest = {
        "ai_video_generation": "PROHIBITED",
        "output_dir": str(out_dir),
        "total_frames": TOTAL_FRAMES,
        "unique_sha256_frames": len(hashes),
        "fps": FPS,
        "duration_seconds": DURATION,
        "resolution": [WIDTH, HEIGHT],
        "ffmpeg_exit": proc.returncode,
        "mp4_bytes": mp4_path.stat().st_size if mp4_path.exists() else 0,
    }
    (out_dir / "sample_2d_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
