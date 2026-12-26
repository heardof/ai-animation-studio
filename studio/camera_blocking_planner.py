"""Camera blocking, 180-degree axis validation, and camera manifest planner (Chapter 28).

Offline, zero-credential companion to scene_continuity.py.
Generates deterministic DCC-ready (Blender/Krita) camera manifests while strictly
enforcing ai_video_generation = "PROHIBITED".
"""
from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


SHOT_SIZES = ("EWS", "WS", "MLS", "MS", "MCU", "CU", "ECU")
SHOT_SIZE_INDEX = {size: idx for idx, size in enumerate(SHOT_SIZES)}
SUPPORTED_DCC_TARGETS = ("blender", "krita_25d", "opentoonz")


class CameraBlockingError(ValueError):
    """Raised when camera or blocking specs violate spatial or policy rules."""


def _vec3(point: Mapping[str, Any], label: str) -> tuple[float, float, float]:
    try:
        return (
            float(point["x"]),
            float(point["y"]),
            float(point.get("z", 0.0)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise CameraBlockingError(f"Invalid 3D point for {label}: {point!r}") from exc


def _cross_z(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _dist3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _in_bounds(pt: tuple[float, float, float], bounds: Mapping[str, Any]) -> bool:
    return (
        float(bounds["min_x"]) <= pt[0] <= float(bounds["max_x"])
        and float(bounds["min_y"]) <= pt[1] <= float(bounds["max_y"])
        and float(bounds.get("min_z", -1e9)) <= pt[2] <= float(bounds.get("max_z", 1e9))
    )


def _ensure_no_ai_video(shot: Mapping[str, Any]) -> None:
    if str(shot.get("ai_video_generation", "PROHIBITED")).upper() != "PROHIBITED":
        raise CameraBlockingError(
            f"Shot {shot.get('shot_id', '?')}: ai_video_generation must remain PROHIBITED"
        )
    if shot.get("ai_video_allowed"):
        raise CameraBlockingError(
            f"Shot {shot.get('shot_id', '?')}: ai_video_allowed cannot be True"
        )


def validate_axis_rule(
    shots: Sequence[Mapping[str, Any]],
    subject_pair: tuple[str, str],
) -> list[dict[str, Any]]:
    """Check 180-degree line-of-action side consistency across consecutive shots."""
    a_id, b_id = subject_pair
    findings: list[dict[str, Any]] = []
    prev_sign: int | None = None
    prev_shot_id: str | None = None

    for shot in shots:
        shot_id = str(shot.get("shot_id", "unknown"))
        _ensure_no_ai_video(shot)
        actors = shot.get("actor_positions") or {}
        if a_id not in actors or b_id not in actors or "camera_pos" not in shot:
            continue

        if shot.get("is_neutral_bridge"):
            prev_sign = None
            prev_shot_id = shot_id
            continue

        a_pt = _vec3(actors[a_id], f"{shot_id}.{a_id}")
        b_pt = _vec3(actors[b_id], f"{shot_id}.{b_id}")
        c_pt = _vec3(shot["camera_pos"], f"{shot_id}.camera_pos")

        z = _cross_z(b_pt[0] - a_pt[0], b_pt[1] - a_pt[1], c_pt[0] - a_pt[0], c_pt[1] - a_pt[1])
        if abs(z) < 1e-6:
            prev_sign = None
            prev_shot_id = shot_id
            continue

        sign = 1 if z > 0 else -1
        if prev_sign is not None and sign != prev_sign and not shot.get("axis_crossing_motivation"):
            findings.append(
                {
                    "shot_id": shot_id,
                    "previous_shot_id": prev_shot_id,
                    "category": "axis_violation",
                    "severity": "high",
                    "target": f"{a_id}:{b_id}",
                    "message": (
                        f"Camera crossed 180-degree axis between {prev_shot_id} and {shot_id} "
                        f"for ({a_id}, {b_id}) without motivation."
                    ),
                    "full_scene_rebuild": False,
                }
            )
        prev_sign = sign
        prev_shot_id = shot_id

    return findings


def validate_focal_length_and_framing(
    shots: Sequence[Mapping[str, Any]],
    *,
    max_same_framing_run: int = 3,
    min_focal_mm: float = 12.0,
    max_focal_mm: float = 200.0,
) -> list[dict[str, Any]]:
    """Validate lens bounds and detect monotonous framing runs."""
    findings: list[dict[str, Any]] = []
    last_sig: tuple[str, int] | None = None
    run_len = 0

    for shot in shots:
        shot_id = str(shot.get("shot_id", "unknown"))
        _ensure_no_ai_video(shot)

        if "focal_length_mm" in shot:
            focal = float(shot["focal_length_mm"])
            if not (min_focal_mm <= focal <= max_focal_mm):
                findings.append(
                    {
                        "shot_id": shot_id,
                        "category": "lens_out_of_range",
                        "severity": "medium",
                        "target": f"{focal}mm",
                        "message": f"Focal length {focal}mm outside [{min_focal_mm}, {max_focal_mm}]mm.",
                        "full_scene_rebuild": False,
                    }
                )

        shot_size = str(shot.get("shot_size", "")).upper()
        if shot_size and shot_size not in SHOT_SIZE_INDEX:
            findings.append(
                {
                    "shot_id": shot_id,
                    "category": "invalid_shot_size",
                    "severity": "medium",
                    "target": shot_size,
                    "message": f"Unknown shot_size {shot_size!r}; expected one of {SHOT_SIZES}.",
                    "full_scene_rebuild": False,
                }
            )

        if shot_size in SHOT_SIZE_INDEX and "focal_length_mm" in shot:
            sig = (shot_size, round(float(shot["focal_length_mm"])))
            if sig == last_sig:
                run_len += 1
            else:
                last_sig = sig
                run_len = 1
            if run_len >= max_same_framing_run:
                findings.append(
                    {
                        "shot_id": shot_id,
                        "category": "monotonous_framing",
                        "severity": "low",
                        "target": f"{sig[0]}@{sig[1]}mm",
                        "message": f"{run_len} consecutive shots repeat {sig[0]} at {sig[1]}mm.",
                        "full_scene_rebuild": False,
                    }
                )
        else:
            last_sig = None
            run_len = 0

    return findings


def build_camera_setup_manifest(
    scene_graph: Mapping[str, Any],
    shots: Sequence[Mapping[str, Any]],
    *,
    dcc_target: str = "blender",
    default_fps: int = 24,
) -> dict[str, Any]:
    """Build deterministic DCC-compatible camera manifest grounded in scene_graph bounds."""
    if dcc_target not in SUPPORTED_DCC_TARGETS:
        raise CameraBlockingError(
            f"Unsupported dcc_target {dcc_target!r}; expected one of {SUPPORTED_DCC_TARGETS}"
        )
    if default_fps <= 0:
        raise CameraBlockingError("default_fps must be positive")

    bounds = scene_graph["bounds"]
    scene_code = str(scene_graph.get("scene_code", "UNKNOWN"))
    cameras: list[dict[str, Any]] = []

    for idx, shot in enumerate(shots, start=1):
        shot_id = str(shot.get("shot_id", f"SH{idx:02d}"))
        _ensure_no_ai_video(shot)
        cam_pt = _vec3(shot["camera_pos"], f"{shot_id}.camera_pos")
        tgt_pt = _vec3(shot["target_pos"], f"{shot_id}.target_pos")
        if not _in_bounds(cam_pt, bounds):
            raise CameraBlockingError(
                f"Camera position {cam_pt} for {shot_id} is outside scene {scene_code} bounds"
            )
        distance = round(_dist3(cam_pt, tgt_pt), 4)
        frame_range = list(shot.get("frame_range") or [1, default_fps])
        cameras.append(
            {
                "shot_id": shot_id,
                "camera_id": str(shot.get("camera_id", f"CAM_{shot_id}")),
                "position": {"x": cam_pt[0], "y": cam_pt[1], "z": cam_pt[2]},
                "target": {"x": tgt_pt[0], "y": tgt_pt[1], "z": tgt_pt[2]},
                "distance_m": distance,
                "focal_length_mm": float(shot.get("focal_length_mm", 35.0)),
                "shot_size": str(shot.get("shot_size", "MS")).upper(),
                "frame_range": frame_range,
                "fps": int(shot.get("fps", default_fps)),
                "dcc_target": dcc_target,
                "ai_video_generation": "PROHIBITED",
            }
        )

    return {
        "scene_code": scene_code,
        "dcc_target": dcc_target,
        "default_fps": default_fps,
        "camera_count": len(cameras),
        "cameras": cameras,
        "ai_video_generation": "PROHIBITED",
    }


def audit_shot_blocking_plan(
    scene_graph: Mapping[str, Any],
    shots: Sequence[Mapping[str, Any]],
    *,
    subject_pair: tuple[str, str] | None = None,
    dcc_target: str = "blender",
    default_fps: int = 24,
) -> dict[str, Any]:
    """Run unified Ch 28 camera blocking audit and emit manifest + targeted rework hints."""
    findings: list[dict[str, Any]] = []
    if subject_pair is not None:
        findings.extend(validate_axis_rule(shots, subject_pair))
    findings.extend(validate_focal_length_and_framing(shots))

    manifest = build_camera_setup_manifest(
        scene_graph,
        shots,
        dcc_target=dcc_target,
        default_fps=default_fps,
    )
    blocking_errors = [f for f in findings if f["severity"] in ("critical", "high")]
    return {
        "scene_code": scene_graph.get("scene_code"),
        "passed": len(blocking_errors) == 0,
        "finding_count": len(findings),
        "blocking_count": len(blocking_errors),
        "findings": findings,
        "camera_manifest": manifest,
        "ai_video_generation": "PROHIBITED",
    }
