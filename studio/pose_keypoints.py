"""Validated pose/keypoint provider contracts and read-only Shot pose audit.

The bundled JSON sidecar adapter is for fixtures/manual landmark exports. It is
not a pose estimator. External models may implement PoseKeypointProvider.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import statistics
from pathlib import Path
from typing import Protocol

MAX_POSE_SIDECAR_BYTES = 1024 * 1024
MAX_POSE_KEYPOINTS = 128
DEFAULT_POSE_THRESHOLD = 0.12


class PoseKeypointError(ValueError):
    pass


class PoseKeypointProvider(Protocol):
    name: str
    version: str

    def describe(self, image_path: Path) -> dict:
        """Return schema-versioned normalized landmarks for one frame."""
        ...


def validate_pose_result(result):
    if (not isinstance(result, dict) or isinstance(result.get("schema_version"), bool)
            or result.get("schema_version") != 1):
        raise PoseKeypointError("Pose result must use schema_version 1")
    if set(result) != {"schema_version", "provider", "model", "keypoints"}:
        raise PoseKeypointError("Pose result contains unsupported fields")
    provider = result.get("provider")
    model = result.get("model")
    if not isinstance(provider, str) or not provider.strip() or len(provider) > 128:
        raise PoseKeypointError("Pose provider metadata is invalid")
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise PoseKeypointError("Pose model metadata is invalid")
    points = result.get("keypoints")
    if not isinstance(points, list) or not 3 <= len(points) <= MAX_POSE_KEYPOINTS:
        raise PoseKeypointError("Pose result must contain 3-128 keypoints")
    normalized = {}
    for point in points:
        if not isinstance(point, dict):
            raise PoseKeypointError("Each keypoint must be an object")
        if set(point) - {"name", "x", "y", "confidence"}:
            raise PoseKeypointError("Keypoint contains unsupported fields")
        name = point.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", name):
            raise PoseKeypointError("Keypoint name is invalid")
        if name in normalized:
            raise PoseKeypointError("Keypoint names must be unique")
        coords = []
        for key in ("x", "y"):
            value = point.get(key)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PoseKeypointError("Keypoint coordinates must be numeric")
            try:
                value = float(value)
            except (OverflowError, ValueError):
                raise PoseKeypointError("Keypoint coordinates must be finite and normalized to 0..1") from None
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise PoseKeypointError("Keypoint coordinates must be finite and normalized to 0..1")
            coords.append(value)
        confidence = point.get("confidence")
        if confidence is not None:
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
                raise PoseKeypointError("Keypoint confidence must be between 0 and 1")
            try:
                confidence = float(confidence)
            except (OverflowError, ValueError):
                raise PoseKeypointError("Keypoint confidence must be between 0 and 1") from None
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise PoseKeypointError("Keypoint confidence must be between 0 and 1")
        normalized[name] = {"x": coords[0], "y": coords[1], "confidence": confidence}
    return {"schema_version": 1, "provider": provider.strip(),
            "model": model.strip(), "keypoints": normalized}


class JSONSidecarPoseProvider:
    """Read <frame-path>.pose.json exports; never invokes or downloads a model."""

    name = "json-sidecar-pose"

    def __init__(self, version="1"):
        self.version = version

    def describe(self, image_path):
        sidecar = Path(str(image_path) + ".pose.json")
        try:
            if sidecar.is_symlink() or not sidecar.is_file():
                raise PoseKeypointError("Pose sidecar is missing or is not a regular file")
            if sidecar.stat().st_size <= 0 or sidecar.stat().st_size > MAX_POSE_SIDECAR_BYTES:
                raise PoseKeypointError("Pose sidecar must be 1 byte to 1 MiB")
            with sidecar.open("rb") as stream:
                raw = stream.read(MAX_POSE_SIDECAR_BYTES + 1)
            if len(raw) > MAX_POSE_SIDECAR_BYTES:
                raise PoseKeypointError("Pose sidecar exceeds the 1 MiB limit")
            result = json.loads(raw.decode("utf-8"))
        except PoseKeypointError:
            raise
        except (OSError, UnicodeError, ValueError):
            raise PoseKeypointError("Unable to read valid UTF-8 pose sidecar JSON") from None
        return validate_pose_result(result)


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_shot_pose_consistency(studio, shot_id, threshold=DEFAULT_POSE_THRESHOLD,
                                max_frames=500, provider=None):
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise PoseKeypointError("threshold must be a finite number from 0 to 1")
    threshold = float(threshold)
    if not math.isfinite(threshold) or not 0.0 <= threshold <= 1.0:
        raise PoseKeypointError("threshold must be a finite number from 0 to 1")
    if isinstance(max_frames, bool) or not isinstance(max_frames, int) or not 2 <= max_frames <= 5000:
        raise PoseKeypointError("max_frames must be an integer from 2 to 5000")
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise PoseKeypointError("Shot not found")
    rows = studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no,id", (shot_id,))
    if len(rows) < 2:
        raise PoseKeypointError("Pose consistency audit requires at least two registered frames")
    if len(rows) > max_frames:
        raise PoseKeypointError("Shot exceeds max_frames; raise the explicit limit to continue")
    provider = provider or JSONSidecarPoseProvider()
    results = []
    adapter_name = getattr(provider, "name", provider.__class__.__name__)
    adapter_version = getattr(provider, "version", "unspecified")
    result_provider = model_name = None
    for row in rows:
        raw_result = provider.describe(Path(row["path"]))
        result = validate_pose_result(raw_result)
        if result_provider is None:
            result_provider, model_name = result["provider"], result["model"]
        if (getattr(provider, "name", provider.__class__.__name__) != adapter_name
                or getattr(provider, "version", "unspecified") != adapter_version
                or result["provider"] != result_provider or result["model"] != model_name):
            raise PoseKeypointError("Pose provider/model identity changed during audit")
        results.append((int(row["frame_no"]), result["keypoints"], _sha256(row["path"])))
    common = set(results[0][1])
    for _, points, _ in results[1:]:
        common.intersection_update(points)
    if len(common) < 3:
        raise PoseKeypointError("At least three common keypoints are required across audited frames")
    baselines = {}
    for name in sorted(common):
        baselines[name] = (
            statistics.median(points[name]["x"] for _, points, _ in results),
            statistics.median(points[name]["y"] for _, points, _ in results),
        )
    candidates = []
    for frame_no, points, frame_digest in results:
        distances = [
            math.sqrt((points[name]["x"] - baselines[name][0]) ** 2
                      + (points[name]["y"] - baselines[name][1]) ** 2)
            for name in common
        ]
        deviation = sum(distances) / len(distances)
        if deviation > threshold:
            candidates.append({
                "category": "POSSIBLE_POSE_DEVIATION",
                "frame_no": frame_no,
                "pose_provider": result_provider,
                "provider_adapter": adapter_name,
                "provider_version": str(adapter_version)[:64],
                "model": model_name,
                "keypoint_count": len(common),
                "mean_normalized_displacement": round(deviation, 6),
                "threshold": threshold,
                "frame_sha256": frame_digest,
            })
    return {
        "shot_id": shot_id, "provider": result_provider, "provider_adapter": adapter_name,
        "provider_version": adapter_version, "model": model_name,
        "frame_count": len(rows), "keypoint_count": len(common),
        "threshold": threshold, "candidates": candidates,
        "automated_decision": False,
        "note": "Pose landmarks are compared with the Shot-wide median pose. Motion, perspective and intentional pose changes can trigger candidates; this is not identity or semantic recognition. Human review is required; source frames are read-only.",
    }
