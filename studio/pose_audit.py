"""Read-only continuity checks over externally supplied pose/keypoint sidecars.

This module does not infer poses from pixels. It validates per-frame annotations
and flags explainable temporal discontinuities for human review.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

MAX_POSE_SIDECAR_BYTES = 1024 * 1024
MAX_POSE_IMAGE_BYTES = 100 * 1024 * 1024
MAX_KEYPOINTS = 256
DEFAULT_JUMP_THRESHOLD = 0.25
DEFAULT_JITTER_THRESHOLD = 0.12
DEFAULT_MIN_CONFIDENCE = 0.25
DEFAULT_MIN_COMMON_KEYPOINTS = 4
DEFAULT_MAX_FRAMES = 500


class PoseAuditError(ValueError):
    pass


def _sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _number(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PoseAuditError("%s must be numeric" % field)
    try:
        value = float(value)
    except (OverflowError, ValueError):
        raise PoseAuditError("%s must be finite and between 0 and 1" % field) from None
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        raise PoseAuditError("%s must be finite and between 0 and 1" % field)
    return value


def _load_pose_sidecar(frame_row):
    image_input = Path(frame_row["path"]).expanduser()
    if image_input.is_symlink():
        raise PoseAuditError("Symbolic-link frame images are not accepted")
    try:
        image_path = image_input.resolve(strict=True)
    except (OSError, RuntimeError):
        raise PoseAuditError("Registered frame image is missing or inaccessible") from None
    if not image_path.is_file():
        raise PoseAuditError("Registered frame path must be a regular file")
    image_size = image_path.stat().st_size
    if image_size <= 0 or image_size > MAX_POSE_IMAGE_BYTES:
        raise PoseAuditError("Registered frame image exceeds the 100 MiB limit")

    sidecar_input = Path(str(image_path) + ".pose.json")
    if sidecar_input.is_symlink():
        raise PoseAuditError("Symbolic-link pose sidecars are not accepted")
    if not sidecar_input.exists():
        return None
    try:
        sidecar_path = sidecar_input.resolve(strict=True)
    except (OSError, RuntimeError):
        raise PoseAuditError("Pose sidecar is missing or inaccessible") from None
    if sidecar_path.parent != image_path.parent:
        raise PoseAuditError("Pose sidecar must be stored beside its registered frame")
    if not sidecar_path.is_file():
        raise PoseAuditError("Pose sidecar must be a regular file")
    sidecar_size = sidecar_path.stat().st_size
    if sidecar_size <= 0 or sidecar_size > MAX_POSE_SIDECAR_BYTES:
        raise PoseAuditError("Pose sidecar must be non-empty and no larger than 1 MiB")

    try:
        with sidecar_path.open("rb") as stream:
            raw_payload = stream.read(MAX_POSE_SIDECAR_BYTES + 1)
        if len(raw_payload) > MAX_POSE_SIDECAR_BYTES:
            raise PoseAuditError("Pose sidecar exceeds the 1 MiB limit")
        payload = json.loads(raw_payload.decode("utf-8"))
    except PoseAuditError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise PoseAuditError("Pose sidecar must contain valid UTF-8 JSON") from None
    if not isinstance(payload, dict):
        raise PoseAuditError("Pose sidecar root must be a JSON object")
    if set(payload) != {"schema_version", "provider", "model_version", "frame_sha256", "keypoints"}:
        raise PoseAuditError("Pose sidecar contains unsupported fields")
    schema_version = payload.get("schema_version")
    if isinstance(schema_version, bool) or not isinstance(schema_version, int) or schema_version != 1:
        raise PoseAuditError("Pose sidecar schema_version must be integer 1")
    provider = payload.get("provider")
    model_version = payload.get("model_version")
    if not isinstance(provider, str) or not provider.strip() or len(provider) > 128:
        raise PoseAuditError("Pose sidecar provider must contain 1-128 characters")
    if not isinstance(model_version, str) or not model_version.strip() or len(model_version) > 128:
        raise PoseAuditError("Pose sidecar model_version must contain 1-128 characters")
    expected_hash = payload.get("frame_sha256")
    if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise PoseAuditError("Pose sidecar frame_sha256 must be a lowercase SHA-256 hex digest")
    actual_hash = _sha256_file(image_path)
    if actual_hash != expected_hash:
        raise PoseAuditError("Pose sidecar frame_sha256 does not match the registered frame")

    raw_keypoints = payload.get("keypoints")
    if not isinstance(raw_keypoints, dict) or not 1 <= len(raw_keypoints) <= MAX_KEYPOINTS:
        raise PoseAuditError("Pose sidecar keypoints must contain 1-256 named points")
    keypoints = {}
    for name, point in raw_keypoints.items():
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            raise PoseAuditError("Pose keypoint names must contain 1-64 characters")
        if not isinstance(point, dict):
            raise PoseAuditError("Each pose keypoint must be a JSON object")
        if set(point) != {"x", "y", "confidence"}:
            raise PoseAuditError("Pose keypoint must contain exactly x, y and confidence")
        keypoints[name] = {
            "x": _number(point.get("x"), "keypoint x"),
            "y": _number(point.get("y"), "keypoint y"),
            "confidence": _number(point.get("confidence"), "keypoint confidence"),
        }
    return {
        "provider": provider.strip(),
        "model_version": model_version.strip(),
        "frame_sha256": actual_hash,
        "keypoints": keypoints,
    }


def _validate_options(jump_threshold, jitter_threshold, min_confidence,
                     min_common_keypoints, max_frames):
    for value, field in (
        (jump_threshold, "jump_threshold"),
        (jitter_threshold, "jitter_threshold"),
        (min_confidence, "min_confidence"),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PoseAuditError("%s must be a finite number from 0 to 1" % field)
        try:
            numeric = float(value)
        except (OverflowError, ValueError):
            raise PoseAuditError("%s must be a finite number from 0 to 1" % field) from None
        if not math.isfinite(numeric) or not 0.0 <= numeric <= 1.0:
            raise PoseAuditError("%s must be a finite number from 0 to 1" % field)
    if (isinstance(min_common_keypoints, bool)
            or not isinstance(min_common_keypoints, int)
            or not 1 <= min_common_keypoints <= MAX_KEYPOINTS):
        raise PoseAuditError("min_common_keypoints must be an integer from 1 to 256")
    if (isinstance(max_frames, bool) or not isinstance(max_frames, int)
            or not 1 <= max_frames <= 5000):
        raise PoseAuditError("max_frames must be an integer from 1 to 5000")


def _visible_common(left, right, min_confidence):
    return [
        name for name in sorted(set(left) & set(right))
        if left[name]["confidence"] >= min_confidence
        and right[name]["confidence"] >= min_confidence
    ]


def _normalized_distance(dx, dy):
    return math.sqrt(dx * dx + dy * dy) / math.sqrt(2.0)


def audit_shot_pose_continuity(studio, shot_id,
                               jump_threshold=DEFAULT_JUMP_THRESHOLD,
                               jitter_threshold=DEFAULT_JITTER_THRESHOLD,
                               min_confidence=DEFAULT_MIN_CONFIDENCE,
                               min_common_keypoints=DEFAULT_MIN_COMMON_KEYPOINTS,
                               max_frames=DEFAULT_MAX_FRAMES):
    """Compare consecutive and three-frame keypoint annotations without editing files."""
    _validate_options(jump_threshold, jitter_threshold, min_confidence,
                      min_common_keypoints, max_frames)
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise PoseAuditError("Shot not found")
    rows = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no,id", (shot_id,)
    )
    if not rows:
        raise PoseAuditError("Shot has no registered frames to audit")
    if len(rows) > max_frames:
        raise PoseAuditError("Shot exceeds max_frames; raise the explicit limit to continue")

    annotated = []
    missing = []
    for row in rows:
        sidecar = _load_pose_sidecar(row)
        if sidecar is None:
            missing.append(int(row["frame_no"]))
        else:
            annotated.append({"frame_no": int(row["frame_no"]), **sidecar})
    if not annotated:
        return {
            "shot_id": shot_id, "provider": "none", "model_version": "none",
            "frame_count": len(rows), "annotated_frame_count": 0,
            "missing_sidecar_frames": missing, "candidates": [],
            "automated_decision": False,
            "note": "No pose sidecars found. Add <frame-image-path>.pose.json annotations to enable this audit.",
        }

    versions = {(item["provider"], item["model_version"]) for item in annotated}
    if len(versions) != 1:
        raise PoseAuditError("Pose provider/model_version must be consistent across the Shot")
    provider_name, model_version = next(iter(versions))
    candidates = []

    for left, right in zip(annotated, annotated[1:]):
        if right["frame_no"] != left["frame_no"] + 1:
            continue
        common = _visible_common(left["keypoints"], right["keypoints"], min_confidence)
        if len(common) < min_common_keypoints:
            continue
        distance = sum(
            _normalized_distance(
                right["keypoints"][name]["x"] - left["keypoints"][name]["x"],
                right["keypoints"][name]["y"] - left["keypoints"][name]["y"],
            )
            for name in common
        ) / float(len(common))
        if distance > float(jump_threshold):
            candidates.append({
                "category": "POSSIBLE_POSE_DISCONTINUITY",
                "frame_no": right["frame_no"],
                "from_frame": left["frame_no"],
                "to_frame": right["frame_no"],
                "common_keypoints": len(common),
                "normalized_mean_displacement": round(distance, 6),
                "threshold": float(jump_threshold),
                "provider": provider_name,
                "model_version": model_version,
                "from_frame_sha256": left["frame_sha256"],
                "to_frame_sha256": right["frame_sha256"],
                "comparison": "mean_normalized_adjacent_keypoint_displacement",
            })

    for previous, middle, following in zip(annotated, annotated[1:], annotated[2:]):
        if not (
            middle["frame_no"] == previous["frame_no"] + 1
            and following["frame_no"] == middle["frame_no"] + 1
        ):
            continue
        common = _visible_common(previous["keypoints"], middle["keypoints"], min_confidence)
        common = [
            name for name in common
            if following["keypoints"].get(name, {}).get("confidence", 0.0) >= min_confidence
        ]
        if len(common) < min_common_keypoints:
            continue
        deviations = []
        for name in common:
            before = previous["keypoints"][name]
            center = middle["keypoints"][name]
            after = following["keypoints"][name]
            expected_x = (before["x"] + after["x"]) / 2.0
            expected_y = (before["y"] + after["y"]) / 2.0
            deviations.append(_normalized_distance(
                center["x"] - expected_x, center["y"] - expected_y
            ))
        distance = sum(deviations) / float(len(deviations))
        if distance > float(jitter_threshold):
            candidates.append({
                "category": "POSSIBLE_POSE_JITTER",
                "frame_no": middle["frame_no"],
                "from_frame": previous["frame_no"],
                "middle_frame": middle["frame_no"],
                "to_frame": following["frame_no"],
                "common_keypoints": len(common),
                "normalized_mean_deviation": round(distance, 6),
                "threshold": float(jitter_threshold),
                "provider": provider_name,
                "model_version": model_version,
                "frame_sha256": middle["frame_sha256"],
                "comparison": "mean_three_frame_midpoint_deviation",
            })

    return {
        "shot_id": shot_id,
        "provider": provider_name,
        "model_version": model_version,
        "frame_count": len(rows),
        "annotated_frame_count": len(annotated),
        "missing_sidecar_frames": missing,
        "candidates": candidates,
        "automated_decision": False,
        "note": "Uses externally supplied keypoint sidecars only; it does not infer pose from pixels. Fast motion, occlusion and intentional pose changes can trigger candidates. Human review is required.",
    }
