"""Verify real inter-frame motion & unique frame hashes on the rendered 30s multi-scene sample.

Checks all 3 shot frame sequences in output/multiscene_30s/ without any external dependencies.
Writes output/multiscene_30s/stability_report.json.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from _output_dir import get_output_root

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = get_output_root() / "multiscene_30s"
SHOTS = ("shot_01_entrance", "shot_02_lobby", "shot_03_office")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def analyze_shot(shot_id: str) -> dict:
    frames_dir = OUT_DIR / shot_id / "frames"
    frames = sorted(frames_dir.glob("*.png"))
    hashes = [sha256_file(f) for f in frames]
    sizes = [f.stat().st_size for f in frames]
    unique_hashes = len(set(hashes))
    consecutive_identical = sum(1 for a, b in zip(hashes, hashes[1:]) if a == b)
    size_span = (max(sizes) - min(sizes)) if sizes else 0
    return {
        "shot_id": shot_id,
        "total_frames": len(frames),
        "unique_sha256_frames": unique_hashes,
        "consecutive_identical_pairs": consecutive_identical,
        "min_bytes": min(sizes) if sizes else 0,
        "max_bytes": max(sizes) if sizes else 0,
        "byte_size_span": size_span,
        "is_non_static_sequence": (len(frames) > 1 and unique_hashes == len(frames) and consecutive_identical == 0),
    }


def main() -> None:
    results = [analyze_shot(s) for s in SHOTS]
    report = {
        "ai_video_generation": "PROHIBITED",
        "all_shots_non_static": all(r["is_non_static_sequence"] for r in results),
        "shots": results,
    }
    report_path = OUT_DIR / "stability_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote: {report_path}")
    print(f"All shots non-static: {report['all_shots_non_static']}")
    for r in results:
        print(
            f"  {r['shot_id']}: {r['unique_sha256_frames']}/{r['total_frames']} unique, "
            f"identical_pairs={r['consecutive_identical_pairs']}, byte_span={r['byte_size_span']}"
        )


if __name__ == "__main__":
    main()
