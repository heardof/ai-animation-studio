"""Read-only visual-change audit for registered animation frames.

The metrics are intentionally heuristic: they flag review candidates and do not
claim semantic understanding of character identity, pose, action or shot intent.
"""
from __future__ import annotations

import math
from pathlib import Path

MAX_DECODE_PIXELS = 100_000_000
_MAX_IMAGE_BYTES = 100 * 1024 * 1024
_SAMPLE_SIZE = 32


class ContinuityAuditError(ValueError):
    pass


def _validate_thresholds(duplicate_distance: int, abrupt_threshold: float):
    if isinstance(duplicate_distance, bool) or not isinstance(duplicate_distance, int):
        raise ContinuityAuditError("duplicate_distance must be an integer from 0 to 16")
    if not 0 <= duplicate_distance <= 16:
        raise ContinuityAuditError("duplicate_distance must be an integer from 0 to 16")
    if (isinstance(abrupt_threshold, bool)
            or not isinstance(abrupt_threshold, (int, float))
            or not math.isfinite(abrupt_threshold)
            or not 0.05 <= abrupt_threshold <= 1.0):
        raise ContinuityAuditError("abrupt_threshold must be between 0.05 and 1.0")
    return duplicate_distance, float(abrupt_threshold)


def _dct_hash(gray_values):
    """Compute a compact 8x8 low-frequency DCT hash from a 32x32 grayscale matrix."""
    import math

    size = _SAMPLE_SIZE
    coefficients = []
    cos_x = [[math.cos((2 * x + 1) * u * math.pi / (2 * size))
              for x in range(size)] for u in range(8)]
    cos_y = [[math.cos((2 * y + 1) * v * math.pi / (2 * size))
              for y in range(size)] for v in range(8)]
    for v in range(8):
        cv = math.sqrt(1.0 / size) if v == 0 else math.sqrt(2.0 / size)
        for u in range(8):
            cu = math.sqrt(1.0 / size) if u == 0 else math.sqrt(2.0 / size)
            total = 0.0
            for y in range(size):
                row_offset = y * size
                cy = cos_y[v][y]
                for x in range(size):
                    total += gray_values[row_offset + x] * cos_x[u][x] * cy
            coefficients.append(total * cu * cv)
    # Exclude DC. The median of AC coefficients is robust against brightness shifts.
    ac = coefficients[1:]
    ordered = sorted(ac)
    median = ordered[len(ordered) // 2]
    value = 0
    for coefficient in ac:
        value = (value << 1) | int(coefficient > median)
    return value


def _load_frame(path_value, stored_width: int, stored_height: int):
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise ContinuityAuditError(
            "Pillow is required for Shot continuity audits; install with: python -m pip install -e .[images]"
        ) from exc
    path = Path(path_value).expanduser()
    if path.is_symlink():
        raise ContinuityAuditError("Symbolic-link frame paths are not accepted")
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            raise ContinuityAuditError("Registered frame path is not a regular file")
        if resolved.stat().st_size <= 0 or resolved.stat().st_size > _MAX_IMAGE_BYTES:
            raise ContinuityAuditError("Frame file is empty or exceeds the 100 MiB audit limit")
        with Image.open(resolved) as source:
            width, height = source.size
            if width < 1 or height < 1 or width * height > MAX_DECODE_PIXELS:
                raise ContinuityAuditError("Frame exceeds the 100 MP image decode limit")
            source.seek(0)
            normalized = ImageOps.exif_transpose(source).convert("RGB")
            actual_width, actual_height = normalized.size
            gray = normalized.convert("L").resize((_SAMPLE_SIZE, _SAMPLE_SIZE), Image.Resampling.LANCZOS)
            values = list(gray.getdata())
    except ContinuityAuditError:
        raise
    except Exception as exc:
        raise ContinuityAuditError("Cannot decode registered frame %s: %s" % (path.name, exc)) from None
    if (actual_width, actual_height) != (stored_width, stored_height):
        mismatch = {"registered": [stored_width, stored_height],
                    "actual": [actual_width, actual_height]}
    else:
        mismatch = None
    return values, _dct_hash(values), actual_width, actual_height, mismatch


def _hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def audit_shot_continuity(studio, shot_id: str, duplicate_distance: int = 2,
                          abrupt_threshold: float = 0.40) -> dict:
    duplicate_distance, abrupt_threshold = _validate_thresholds(
        duplicate_distance, abrupt_threshold
    )
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ContinuityAuditError("Shot not found")
    rows = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no,id", (shot_id,)
    )
    if not rows:
        raise ContinuityAuditError("Shot has no registered frames to audit")

    registered = {int(row["frame_no"]) for row in rows}
    missing = [number for number in range(shot["frame_start"], shot["frame_end"] + 1)
               if number not in registered]
    inspected = []
    for row in rows:
        values, phash, width, height, mismatch = _load_frame(
            row["path"], int(row["width"]), int(row["height"])
        )
        inspected.append({
            "frame_no": int(row["frame_no"]),
            "path": str(row["path"]),
            "width": width,
            "height": height,
            "registered_dimensions": [int(row["width"]), int(row["height"])],
            "dimension_mismatch": mismatch,
            "_pixels": values,
            "_phash": phash,
        })

    pairs = []
    for previous, current in zip(inspected, inspected[1:]):
        gap = current["frame_no"] - previous["frame_no"]
        if gap <= 0:
            raise ContinuityAuditError("Registered Shot frame numbers are not strictly increasing")
        if gap != 1:
            continue
        distance = _hamming_distance(previous["_phash"], current["_phash"])
        mae = sum(abs(a - b) for a, b in zip(previous["_pixels"], current["_pixels"])) / (
            len(previous["_pixels"]) * 255.0
        )
        pairs.append({
            "from_frame": previous["frame_no"],
            "to_frame": current["frame_no"],
            "phash_distance": distance,
            "normalized_pixel_mae": round(mae, 6),
            "duplicate_candidate": distance <= duplicate_distance and mae < 0.08,
            "abrupt_change_candidate": mae >= abrupt_threshold,
        })

    duplicates = [pair for pair in pairs if pair["duplicate_candidate"]]
    abrupt = [pair for pair in pairs if pair["abrupt_change_candidate"]]
    mismatches = [frame["frame_no"] for frame in inspected if frame["dimension_mismatch"]]
    unexpected = [number for number in sorted(registered)
                  if number < shot["frame_start"] or number > shot["frame_end"]]
    for frame in inspected:
        frame.pop("_pixels")
        frame.pop("_phash")
    flags = []
    if missing:
        flags.append("MISSING_FRAMES")
    if mismatches:
        flags.append("DIMENSION_MISMATCH")
    if unexpected:
        flags.append("FRAME_OUTSIDE_DECLARED_RANGE")
    if duplicates:
        flags.append("POSSIBLE_DUPLICATE_FRAMES")
    if abrupt:
        flags.append("POSSIBLE_ABRUPT_VISUAL_CHANGES")
    return {
        "shot_id": shot_id,
        "frame_range": [shot["frame_start"], shot["frame_end"]],
        "registered_frame_count": len(rows),
        "adjacent_pairs_compared": len(pairs),
        "thresholds": {
            "duplicate_phash_distance_max": duplicate_distance,
            "abrupt_normalized_pixel_mae_min": abrupt_threshold,
        },
        "missing_frame_numbers": missing,
        "dimension_mismatch_frames": mismatches,
        "unexpected_frame_numbers": unexpected,
        "duplicate_candidates": duplicates,
        "abrupt_change_candidates": abrupt,
        "frame_details": inspected,
        "flags": flags,
        "status": "REVIEW_REQUIRED" if flags else "NO_AUTOMATED_FLAGS",
        "read_only": True,
        "limitations": [
            "Pixel similarity is not semantic understanding of characters, poses, motion or story.",
            "Intentional cuts, flashes, fast movement and similar backgrounds can create false positives or false negatives.",
            "Thresholds must be calibrated against the project's actual animation style.",
        ],
    }
