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


def _validate_thresholds(duplicate_distance: int, abrupt_threshold: float,
                        flicker_threshold: float, color_drift_threshold: float,
                        local_flicker_threshold: float):
    if isinstance(duplicate_distance, bool) or not isinstance(duplicate_distance, int):
        raise ContinuityAuditError("duplicate_distance must be an integer from 0 to 16")
    if not 0 <= duplicate_distance <= 16:
        raise ContinuityAuditError("duplicate_distance must be an integer from 0 to 16")
    if (isinstance(abrupt_threshold, bool)
            or not isinstance(abrupt_threshold, (int, float))
            or not math.isfinite(abrupt_threshold)
            or not 0.05 <= abrupt_threshold <= 1.0):
        raise ContinuityAuditError("abrupt_threshold must be between 0.05 and 1.0")
    if (isinstance(flicker_threshold, bool)
            or not isinstance(flicker_threshold, (int, float))
            or not math.isfinite(flicker_threshold)
            or not 0.05 <= flicker_threshold <= 0.80):
        raise ContinuityAuditError("flicker_threshold must be between 0.05 and 0.80")
    if (isinstance(color_drift_threshold, bool)
            or not isinstance(color_drift_threshold, (int, float))
            or not math.isfinite(color_drift_threshold)
            or not 0.05 <= color_drift_threshold <= 0.80):
        raise ContinuityAuditError("color_drift_threshold must be between 0.05 and 0.80")
    if (isinstance(local_flicker_threshold, bool)
            or not isinstance(local_flicker_threshold, (int, float))
            or not math.isfinite(local_flicker_threshold)
            or not 0.05 <= local_flicker_threshold <= 0.80):
        raise ContinuityAuditError("local_flicker_threshold must be between 0.05 and 0.80")
    return (duplicate_distance, float(abrupt_threshold), float(flicker_threshold),
            float(color_drift_threshold), float(local_flicker_threshold))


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
            sampled = normalized.resize((_SAMPLE_SIZE, _SAMPLE_SIZE), Image.Resampling.LANCZOS)
            gray = sampled.convert("L")
            values = list(gray.tobytes())
            rgb_values = list(sampled.tobytes())
            channel_means = [round(sum(rgb_values[offset::3]) / (_SAMPLE_SIZE * _SAMPLE_SIZE), 6)
                              for offset in range(3)]
            tile_means = []
            tile_size = _SAMPLE_SIZE // 4
            for tile_y in range(4):
                for tile_x in range(4):
                    tile_values = [values[y * _SAMPLE_SIZE + x]
                                   for y in range(tile_y * tile_size, (tile_y + 1) * tile_size)
                                   for x in range(tile_x * tile_size, (tile_x + 1) * tile_size)]
                    tile_means.append(round(sum(tile_values) / (len(tile_values) * 255.0), 6))
    except ContinuityAuditError:
        raise
    except Exception as exc:
        raise ContinuityAuditError("Cannot decode registered frame %s: %s" % (path.name, exc)) from None
    if (actual_width, actual_height) != (stored_width, stored_height):
        mismatch = {"registered": [stored_width, stored_height],
                    "actual": [actual_width, actual_height]}
    else:
        mismatch = None
    return values, _dct_hash(values), actual_width, actual_height, mismatch, channel_means, tile_means


def _hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def audit_shot_continuity(studio, shot_id: str, duplicate_distance: int = 2,
                          abrupt_threshold: float = 0.40,
                          flicker_threshold: float = 0.20,
                          color_drift_threshold: float = 0.18,
                          local_flicker_threshold: float = 0.22) -> dict:
    (duplicate_distance, abrupt_threshold, flicker_threshold,
     color_drift_threshold, local_flicker_threshold) = _validate_thresholds(
        duplicate_distance, abrupt_threshold, flicker_threshold,
        color_drift_threshold, local_flicker_threshold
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
        values, phash, width, height, mismatch, channel_means, tile_means = _load_frame(
            row["path"], int(row["width"]), int(row["height"])
        )
        inspected.append({
            "frame_no": int(row["frame_no"]),
            "path": str(row["path"]),
            "width": width,
            "height": height,
            "registered_dimensions": [int(row["width"]), int(row["height"])],
            "dimension_mismatch": mismatch,
            "mean_luminance": round(sum(values) / (len(values) * 255.0), 6),
            "mean_rgb": channel_means,
            "_tile_luminance": tile_means,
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
    color_drift = []
    for previous, current in zip(inspected, inspected[1:]):
        if current["frame_no"] - previous["frame_no"] != 1:
            continue
        channel_delta = [current["mean_rgb"][i] - previous["mean_rgb"][i] for i in range(3)]
        gray_axis = sum(channel_delta) / 3.0
        chroma_delta = math.sqrt(sum((delta - gray_axis) ** 2 for delta in channel_delta)) / (255.0 * math.sqrt(3.0))
        if chroma_delta >= color_drift_threshold:
            color_drift.append({
                "from_frame": previous["frame_no"],
                "to_frame": current["frame_no"],
                "mean_rgb_before": previous["mean_rgb"],
                "mean_rgb_after": current["mean_rgb"],
                "normalized_chroma_delta": round(chroma_delta, 6),
            })

    flicker = []
    for previous, current, following in zip(inspected, inspected[1:], inspected[2:]):
        if (current["frame_no"] - previous["frame_no"] != 1
                or following["frame_no"] - current["frame_no"] != 1):
            continue
        before = previous["mean_luminance"]
        center = current["mean_luminance"]
        after = following["mean_luminance"]
        neighbor_delta = abs(before - after)
        spike = abs(center - ((before + after) / 2.0))
        if neighbor_delta <= flicker_threshold * 0.5 and spike >= flicker_threshold:
            flicker.append({
                "from_frame": previous["frame_no"],
                "frame_no": current["frame_no"],
                "to_frame": following["frame_no"],
                "mean_luminance_before": before,
                "mean_luminance_center": center,
                "mean_luminance_after": after,
                "isolated_luminance_spike": round(spike, 6),
                "neighbor_luminance_delta": round(neighbor_delta, 6),
            })

    local_flicker = []
    for previous, current, following in zip(inspected, inspected[1:], inspected[2:]):
        if (current["frame_no"] - previous["frame_no"] != 1
                or following["frame_no"] - current["frame_no"] != 1):
            continue
        affected = []
        for tile_index, (before, center, after) in enumerate(zip(
                previous["_tile_luminance"], current["_tile_luminance"],
                following["_tile_luminance"])):
            neighbor_delta = abs(before - after)
            spike = abs(center - ((before + after) / 2.0))
            if neighbor_delta <= local_flicker_threshold * 0.5 and spike >= local_flicker_threshold:
                affected.append({
                    "tile": tile_index,
                    "row": tile_index // 4,
                    "column": tile_index % 4,
                    "luminance_before": before,
                    "luminance_center": center,
                    "luminance_after": after,
                    "isolated_spike": round(spike, 6),
                })
        # A global flash is already covered by the global luminance detector.
        if 0 < len(affected) < 8:
            local_flicker.append({
                "from_frame": previous["frame_no"],
                "frame_no": current["frame_no"],
                "to_frame": following["frame_no"],
                "affected_tile_count": len(affected),
                "affected_tiles": affected,
            })

    mismatches = [frame["frame_no"] for frame in inspected if frame["dimension_mismatch"]]
    unexpected = [number for number in sorted(registered)
                  if number < shot["frame_start"] or number > shot["frame_end"]]
    for frame in inspected:
        frame.pop("_pixels")
        frame.pop("_phash")
        frame.pop("_tile_luminance")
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
    if flicker:
        flags.append("POSSIBLE_TEMPORAL_LUMINANCE_FLICKER")
    if color_drift:
        flags.append("POSSIBLE_COLOR_DRIFT")
    if local_flicker:
        flags.append("POSSIBLE_LOCALIZED_FLICKER")
    return {
        "shot_id": shot_id,
        "frame_range": [shot["frame_start"], shot["frame_end"]],
        "registered_frame_count": len(rows),
        "adjacent_pairs_compared": len(pairs),
        "thresholds": {
            "duplicate_phash_distance_max": duplicate_distance,
            "abrupt_normalized_pixel_mae_min": abrupt_threshold,
            "isolated_luminance_spike_min": flicker_threshold,
            "normalized_chroma_delta_min": color_drift_threshold,
            "local_luminance_spike_min": local_flicker_threshold,
        },
        "missing_frame_numbers": missing,
        "dimension_mismatch_frames": mismatches,
        "unexpected_frame_numbers": unexpected,
        "duplicate_candidates": duplicates,
        "abrupt_change_candidates": abrupt,
        "flicker_candidates": flicker,
        "color_drift_candidates": color_drift,
        "local_flicker_candidates": local_flicker,
        "frame_details": inspected,
        "flags": flags,
        "status": "REVIEW_REQUIRED" if flags else "NO_AUTOMATED_FLAGS",
        "read_only": True,
        "limitations": [
            "Pixel similarity is not semantic understanding of characters, poses, motion or story.",
            "Intentional cuts, flashes, fast movement and similar backgrounds can create false positives or false negatives.",
            "Temporal luminance-spike detection is a sampled grayscale heuristic; it cannot distinguish intentional flashes from unwanted flicker or detect all forms of color/exposure instability.",
            "Color drift uses frame-wide RGB channel means with the neutral-gray component removed; it can miss localized color changes and can flag intentional palette changes.",
            "Localized flicker uses a coarse 4x4 luminance grid; small details and movement across tile boundaries can create false positives or false negatives.",
            "Thresholds must be calibrated against the project's actual animation style.",
        ],
    }
