"""Scene Graph, Multi-Camera Spatial Continuity & Targeted Rework (Chapter 28).

Implements:
- V2-1755: Indoor/outdoor Scene Graph with bounds, entrances, exits, circulation paths, and anchors.
- V2-1764: Multi-angle architectural structure, prop placement, and environment consistency audit.
- V2-1772: Cross-shot spatial position, crowd flow, and layer continuity audit.
- V2-1773: Targeted Scene/Shot/Frame rework task generator (avoids unnecessary full-scene rebuilds).

Pure stdlib, offline-safe, zero external credentials required.
"""
from __future__ import annotations

import math
from typing import Any

REQUIRED_LAYERS = ("foreground", "midground", "background")
FIXED_ANCHOR_KINDS = ("architecture", "entrance", "exit", "furniture_fixed", "landmark", "signage")


class SceneContinuityError(ValueError):
    """Raised on invalid Scene Graph or multi-camera audit input."""


def _pos3(anchor: dict[str, Any]) -> tuple[float, float, float]:
    return (float(anchor.get("x", 0.0)), float(anchor.get("y", 0.0)), float(anchor.get("z", 0.0)))


def _dist3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _in_bounds(pt: tuple[float, float, float], bounds: dict[str, Any]) -> bool:
    return (
        float(bounds["min_x"]) <= pt[0] <= float(bounds["max_x"])
        and float(bounds["min_y"]) <= pt[1] <= float(bounds["max_y"])
        and float(bounds.get("min_z", -1e6)) <= pt[2] <= float(bounds.get("max_z", 1e6))
    )


def build_scene_graph(
    scene_code: str,
    *,
    environment_type: str,
    bounds: dict[str, Any],
    entrances: list[str],
    exits: list[str],
    circulation_paths: list[dict[str, str]],
    anchors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and construct a structured Scene Graph (V2-1755)."""
    code = str(scene_code or "").strip().upper()
    if not code:
        raise SceneContinuityError("scene_code is required")
    env = str(environment_type or "").strip().lower()
    if env not in ("indoor", "outdoor", "mixed"):
        raise SceneContinuityError("environment_type must be 'indoor', 'outdoor', or 'mixed'")
    for key in ("min_x", "max_x", "min_y", "max_y"):
        if key not in bounds:
            raise SceneContinuityError(f"bounds missing required key: {key}")
    if float(bounds["min_x"]) >= float(bounds["max_x"]) or float(bounds["min_y"]) >= float(bounds["max_y"]):
        raise SceneContinuityError("bounds min values must be strictly less than max values")

    anchor_map: dict[str, dict[str, Any]] = {}
    out_of_bounds: list[str] = []
    for raw in anchors:
        aid = str(raw.get("id") or "").strip()
        if not aid:
            raise SceneContinuityError("Each anchor requires a non-empty 'id'")
        if aid in anchor_map:
            raise SceneContinuityError(f"Duplicate anchor id: {aid}")
        pt = _pos3(raw)
        if not _in_bounds(pt, bounds):
            out_of_bounds.append(aid)
        anchor_map[aid] = {
            "id": aid,
            "kind": str(raw.get("kind") or "prop").strip().lower(),
            "zone": str(raw.get("zone") or "main").strip(),
            "x": pt[0],
            "y": pt[1],
            "z": pt[2],
            "fixed": bool(raw.get("fixed", raw.get("kind") in FIXED_ANCHOR_KINDS)),
        }

    if out_of_bounds:
        raise SceneContinuityError(f"Anchor(s) outside scene bounds: {', '.join(out_of_bounds)}")

    known_nodes = set(anchor_map.keys()) | {str(e).strip() for e in entrances} | {str(e).strip() for e in exits}
    valid_paths: list[dict[str, str]] = []
    for p in circulation_paths:
        src = str(p.get("from") or "").strip()
        dst = str(p.get("to") or "").strip()
        if src not in known_nodes or dst not in known_nodes:
            raise SceneContinuityError(f"Circulation path references unknown node(s): {src} -> {dst}")
        valid_paths.append({"from": src, "to": dst, "flow_type": str(p.get("flow_type") or "pedestrian")})

    return {
        "scene_code": code,
        "environment_type": env,
        "bounds": {k: float(v) for k, v in bounds.items()},
        "entrances": [str(e).strip() for e in entrances],
        "exits": [str(e).strip() for e in exits],
        "circulation_paths": valid_paths,
        "anchors": anchor_map,
    }


def audit_multicam_continuity(
    scene_graph: dict[str, Any],
    shots: list[dict[str, Any]],
    *,
    drift_tolerance: float = 0.25,
    flow_jump_tolerance: float = 2.5,
) -> dict[str, Any]:
    """Audit architectural, anchor, layer, and crowd-flow continuity across camera shots (V2-1764/1772)."""
    if not shots:
        raise SceneContinuityError("At least one shot is required for continuity audit")

    ref_anchors: dict[str, dict[str, Any]] = scene_graph.get("anchors") or {}
    findings: list[dict[str, Any]] = []
    prev_actors: dict[str, tuple[float, float, float]] | None = None
    prev_shot_id: str | None = None

    for shot in shots:
        shot_id = str(shot.get("shot_id") or "").strip()
        if not shot_id:
            raise SceneContinuityError("Each shot requires a non-empty 'shot_id'")
        frame_range = list(shot.get("frame_range") or [1, 1])

        layers = {str(x).strip().lower() for x in (shot.get("layers_present") or [])}
        missing_layers = [l for l in REQUIRED_LAYERS if l not in layers]
        if missing_layers:
            findings.append({
                "scene_code": scene_graph["scene_code"],
                "shot_id": shot_id,
                "frame_range": frame_range,
                "category": "layer_missing",
                "severity": "MAJOR",
                "target": ",".join(missing_layers),
                "message": f"Shot {shot_id} is missing required environment layer(s): {', '.join(missing_layers)}.",
            })

        observed = shot.get("observed_anchors") or {}
        for aid, ref in ref_anchors.items():
            if ref.get("fixed") and aid not in observed and aid in (shot.get("expected_visible_anchors") or ref_anchors.keys()):
                findings.append({
                    "scene_code": scene_graph["scene_code"],
                    "shot_id": shot_id,
                    "frame_range": frame_range,
                    "category": "anchor_missing",
                    "severity": "MAJOR",
                    "target": aid,
                    "message": f"Fixed anchor '{aid}' missing in shot {shot_id}.",
                })
            elif aid in observed:
                drift = _dist3(_pos3(ref), _pos3(observed[aid]))
                if drift > drift_tolerance:
                    findings.append({
                        "scene_code": scene_graph["scene_code"],
                        "shot_id": shot_id,
                        "frame_range": frame_range,
                        "category": "anchor_drift",
                        "severity": "MAJOR" if ref.get("fixed") else "WARNING",
                        "target": aid,
                        "drift": round(drift, 3),
                        "message": f"Anchor '{aid}' drifted by {drift:.3f}m (tolerance {drift_tolerance}m) in shot {shot_id}.",
                    })

        cur_actors: dict[str, tuple[float, float, float]] = {
            str(k): _pos3(v) for k, v in (shot.get("actor_positions") or {}).items()
        }
        if prev_actors is not None and not shot.get("time_jump"):
            for actor_id in set(prev_actors) & set(cur_actors):
                jump = _dist3(prev_actors[actor_id], cur_actors[actor_id])
                if jump > flow_jump_tolerance:
                    findings.append({
                        "scene_code": scene_graph["scene_code"],
                        "shot_id": shot_id,
                        "frame_range": frame_range,
                        "category": "flow_discontinuity",
                        "severity": "WARNING",
                        "target": actor_id,
                        "jump": round(jump, 3),
                        "message": (
                            f"Actor '{actor_id}' jumped {jump:.3f}m between {prev_shot_id} and {shot_id} "
                            f"(tolerance {flow_jump_tolerance}m)."
                        ),
                    })
        prev_actors = cur_actors
        prev_shot_id = shot_id

    major_count = sum(1 for f in findings if f["severity"] == "MAJOR")
    return {
        "scene_code": scene_graph["scene_code"],
        "shot_count": len(shots),
        "passed": major_count == 0,
        "major_count": major_count,
        "warning_count": len(findings) - major_count,
        "findings": findings,
    }


def build_targeted_rework_tasks(audit_report: dict[str, Any]) -> list[dict[str, Any]]:
    """Generate localized Scene/Shot/Frame rework tasks from continuity findings (V2-1773)."""
    tasks: list[dict[str, Any]] = []
    for idx, f in enumerate(audit_report.get("findings") or [], start=1):
        cat = f["category"]
        scope = "ENVIRONMENT_LAYER" if cat == "layer_missing" else ("CHARACTER_BLOCKING" if cat == "flow_discontinuity" else "SET_DRESSING_ANCHOR")
        priority = "HIGH" if f["severity"] == "MAJOR" else "NORMAL"
        tasks.append({
            "task_ref": f"rwk_{f['scene_code'].lower()}_{idx:03d}",
            "scene_code": f["scene_code"],
            "shot_id": f["shot_id"],
            "frame_range": f["frame_range"],
            "rework_scope": scope,
            "priority": priority,
            "target": f["target"],
            "full_scene_rebuild": False,
            "reason": f["message"],
            "acceptance_criteria": f"Re-audit {f['shot_id']} with 0 MAJOR findings on '{f['target']}'.",
        })
    return tasks
