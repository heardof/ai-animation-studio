"""Unified offline pipeline & CLI bridge for V2.0 Chapters 28, 30, and 31.

Connects:
- Chapter 28 (scene_continuity): Scene Graph -> multi-camera audit -> targeted rework tasks -> ProductionTaskEngine payloads.
- Chapter 30 (creative_depth_review): depth report + adversarial stress test + complexity fallback gate.
- Chapter 31 (asset_discovery): requirement decomposition -> query expansion -> optional stub search -> dedup/ranking.

Zero external credentials required. Strictly enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from studio import asset_discovery, creative_depth_review, scene_continuity


PROHIBITED_VIDEO_TOKENS = (
    "text_to_video",
    "image_to_video",
    "video_to_video",
    "ai_video",
    "sora",
    "runway",
    "kling",
    "veo",
    "pika",
    "luma_dream_machine",
)

SEVERITY_TO_PRIORITY = {
    "critical": "P0",
    "high": "P1",
    "medium": "P2",
    "low": "P3",
}

CATEGORY_TO_ROLE = {
    "layer_missing": "background_compositor",
    "anchor_drift": "layout_artist",
    "anchor_missing": "layout_artist",
    "flow_discontinuity": "blocking_director",
}


class PipelineBridgeError(ValueError):
    """Raised when pipeline input violates policy or contract rules."""


def _scan_for_prohibited_video(obj: Any, path: str = "$") -> None:
    if isinstance(obj, Mapping):
        for raw_k, raw_v in obj.items():
            key = str(raw_k).lower()
            child_path = f"{path}.{raw_k}"
            if key == "ai_video_generation":
                if str(raw_v).upper() != "PROHIBITED":
                    raise PipelineBridgeError(
                        f"AI video generation policy violation at {child_path}: {raw_v!r}"
                    )
                continue
            if key == "ai_video_allowed":
                if bool(raw_v):
                    raise PipelineBridgeError(
                        f"AI video generation policy violation at {child_path}: {raw_v!r}"
                    )
                continue
            for token in PROHIBITED_VIDEO_TOKENS:
                if token in key and raw_v not in (None, False, "", [], {}):
                    raise PipelineBridgeError(
                        f"Prohibited AI video key detected at {child_path}"
                    )
            _scan_for_prohibited_video(raw_v, child_path)
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _scan_for_prohibited_video(item, f"{path}[{idx}]")
    elif isinstance(obj, str):
        low = obj.lower()
        for token in PROHIBITED_VIDEO_TOKENS:
            if token in low and "prohibited" not in low:
                raise PipelineBridgeError(
                    f"Prohibited AI video token {token!r} detected at {path}"
                )


def ensure_ai_video_prohibited(payload: Any) -> dict[str, Any]:
    """Enforce hard AI video generation ban on any pipeline input payload."""
    asset_discovery.assert_discovery_policy_safe()
    _scan_for_prohibited_video(payload)
    return {"ai_video_generation": "PROHIBITED", "policy_ok": True}


def _deterministic_task_key(project_code: str, scene_code: str, task: Mapping[str, Any]) -> str:
    raw = json.dumps(
        {
            "project_code": project_code,
            "scene_code": scene_code,
            "shot_id": task.get("shot_id", ""),
            "category": task.get("category", ""),
            "target": task.get("target", ""),
            "frame_range": task.get("frame_range", []),
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"rwk_{scene_code}_{task.get('shot_id', 'unknown')}_{digest}"


def rework_tasks_to_engine_payloads(
    rework_tasks: Sequence[Mapping[str, Any]],
    *,
    project_code: str,
    scene_code: str,
    default_assignee_role: str = "layout_artist",
) -> list[dict[str, Any]]:
    """Convert targeted rework tasks into idempotent ProductionTaskEngine-compatible payloads."""
    if not project_code or not str(project_code).strip():
        raise PipelineBridgeError("project_code is required")
    if not scene_code or not str(scene_code).strip():
        raise PipelineBridgeError("scene_code is required")

    payloads: list[dict[str, Any]] = []
    for task in rework_tasks:
        category = str(task.get("category", "generic_rework"))
        severity = str(task.get("severity", "medium")).lower()
        priority = SEVERITY_TO_PRIORITY.get(severity, "P2")
        assignee_role = CATEGORY_TO_ROLE.get(category, default_assignee_role)
        shot_id = str(task.get("shot_id", ""))
        frame_range = list(task.get("frame_range") or [])
        task_key = _deterministic_task_key(project_code, scene_code, task)

        payloads.append(
            {
                "task_key": task_key,
                "project_code": project_code,
                "scene_code": scene_code,
                "shot_id": shot_id,
                "task_type": "targeted_continuity_rework",
                "category": category,
                "priority": priority,
                "assignee_role": assignee_role,
                "full_scene_rebuild": False,
                "frame_range": frame_range,
                "summary": task.get("instruction") or task.get("summary") or f"Fix {category} in {shot_id}",
                "depends_on": list(task.get("depends_on") or []),
                "source_finding": dict(task),
                "ai_video_generation": "PROHIBITED",
            }
        )
    return payloads


def run_scene_continuity_pipeline(
    scene_spec: Mapping[str, Any],
    shots: Sequence[Mapping[str, Any]],
    *,
    project_code: str,
    drift_tolerance: float = 0.25,
    flow_jump_tolerance: float = 1.5,
) -> dict[str, Any]:
    """Run Ch 28 Scene Graph -> multi-camera audit -> targeted rework payloads."""
    ensure_ai_video_prohibited({"scene_spec": scene_spec, "shots": list(shots)})
    scene_code = str(scene_spec.get("scene_code", "")).strip()
    if not scene_code:
        raise PipelineBridgeError("scene_spec.scene_code is required")

    graph = scene_continuity.build_scene_graph(
        scene_code,
        environment_type=scene_spec["environment_type"],
        bounds=scene_spec["bounds"],
        entrances=scene_spec.get("entrances", []),
        exits=scene_spec.get("exits", []),
        circulation_paths=scene_spec.get("circulation_paths", []),
        anchors=scene_spec.get("anchors", []),
    )
    audit = scene_continuity.audit_multicam_continuity(
        graph,
        list(shots),
        drift_tolerance=drift_tolerance,
        flow_jump_tolerance=flow_jump_tolerance,
    )
    rework_tasks = scene_continuity.build_targeted_rework_tasks(audit)
    engine_payloads = rework_tasks_to_engine_payloads(
        rework_tasks,
        project_code=project_code,
        scene_code=scene_code,
    )
    return {
        "pipeline": "ch28_scene_continuity",
        "project_code": project_code,
        "scene_code": scene_code,
        "ai_video_generation": "PROHIBITED",
        "passed": bool(audit.get("passed", False)),
        "finding_count": len(audit.get("findings", [])),
        "rework_task_count": len(engine_payloads),
        "full_scene_rebuild_count": sum(1 for t in engine_payloads if t["full_scene_rebuild"]),
        "scene_graph": graph,
        "audit_report": audit,
        "engine_task_payloads": engine_payloads,
    }


def run_creative_depth_pipeline(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Run Ch 30 CreativeDepthReport + optional stress test & complexity fallback gate."""
    ensure_ai_video_prohibited(payload)

    report = creative_depth_review.build_creative_depth_report(
        payload["brief_id"],
        author_id=payload["author_id"],
        reviewer_id=payload["reviewer_id"],
        perspective=payload["perspective"],
        dimension_scores=payload["dimension_scores"],
        pass_threshold=float(payload.get("pass_threshold", 7.0)),
    )

    stress_test = None
    if "direction_spec" in payload and payload["direction_spec"] is not None:
        stress_test = creative_depth_review.run_adversarial_stress_test(payload["direction_spec"])

    fallback_gate = None
    if "complexity_fallback" in payload and payload["complexity_fallback"] is not None:
        fb = payload["complexity_fallback"]
        fallback_gate = creative_depth_review.evaluate_complexity_fallback(
            original_elements=fb.get("original_elements", []),
            proposed_elements=fb.get("proposed_elements", []),
            alternative_route=fb.get("alternative_route", ""),
            approved_by=fb.get("approved_by", ""),
        )

    blockers: list[str] = []
    if not report.get("passed", False):
        blockers.append("creative_depth_below_threshold_or_floor")
    if stress_test is not None and not stress_test.get("passed", False):
        blockers.append("adversarial_stress_test_failed")
    if fallback_gate is not None and not fallback_gate.get("allowed", False):
        blockers.append("silent_complexity_downgrade_blocked")

    return {
        "pipeline": "ch30_creative_depth",
        "ai_video_generation": "PROHIBITED",
        "gate_status": "PASS" if not blockers else "BLOCKED",
        "blockers": blockers,
        "depth_report": report,
        "stress_test": stress_test,
        "complexity_fallback": fallback_gate,
    }


def run_asset_discovery_dry_run(
    spec: Mapping[str, Any],
    *,
    max_queries: int = 5,
    require_commercial: bool = True,
    preferred_formats: Sequence[str] | None = None,
    candidate_records: Sequence[Mapping[str, Any]] | None = None,
    use_stub_provider: bool = False,
) -> dict[str, Any]:
    """Run Ch 31 offline asset requirement decomposition, query expansion & candidate ranking."""
    ensure_ai_video_prohibited({"spec": spec, "candidates": list(candidate_records or [])})
    requirements = asset_discovery.decompose_asset_requirements(dict(spec))

    expanded_plan: list[dict[str, Any]] = []
    for req in requirements:
        queries = asset_discovery.expand_discovery_queries(req, max_queries=max_queries)
        expanded_plan.append(
            {
                "asset_kind": req.asset_kind,
                "label": getattr(req, "label", getattr(req, "description", "")),
                "queries": queries,
            }
        )

    raw_candidates = [
        asset_discovery.DiscoveryCandidate(**dict(rec))
        for rec in (candidate_records or [])
    ]
    ranked_result: dict[str, Any] | None = None
    stub_hits: list[dict[str, Any]] = []

    if use_stub_provider and raw_candidates:
        provider = asset_discovery.StubAssetDiscoveryProvider(
            asset_discovery.ProviderCapabilities(
                provider_id="offline_stub",
                display_name="Offline Stub Provider",
                supports_download=False,
            ),
            raw_candidates,
        )
        seen_ids: set[tuple[str, str]] = set()
        matched: list[asset_discovery.DiscoveryCandidate] = []
        for entry in expanded_plan:
            for q in entry["queries"]:
                for hit in provider.search(q, {"asset_kind": entry["asset_kind"]}):
                    key = (hit.provider_id, hit.external_id)
                    if key not in seen_ids:
                        seen_ids.add(key)
                        matched.append(hit)
                        stub_hits.append({"provider_id": hit.provider_id, "external_id": hit.external_id, "title": hit.title})
        ranked_result = asset_discovery.deduplicate_and_rank_candidates(
            matched,
            require_commercial=require_commercial,
            preferred_formats=tuple(preferred_formats or ()),
        )
    elif raw_candidates:
        ranked_result = asset_discovery.deduplicate_and_rank_candidates(
            raw_candidates,
            require_commercial=require_commercial,
            preferred_formats=tuple(preferred_formats or ()),
        )

    return {
        "pipeline": "ch31_asset_discovery_dry_run",
        "network_accessed": False,
        "ai_video_generation": "PROHIBITED",
        "requirement_count": len(expanded_plan),
        "expanded_plan": expanded_plan,
        "stub_hit_count": len(stub_hits),
        "ranked_candidates": ranked_result,
    }


def _load_json(path_str: str) -> Any:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def _write_or_print(data: Mapping[str, Any], out_path: str | None) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
    else:
        print(text)


def build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="v2_ch28_31_pipeline",
        description="Offline V2.0 Ch 28/30/31 pipeline bridge (AI video generation strictly PROHIBITED).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ch28 = sub.add_parser("scene-continuity-pipeline", help="Run Ch 28 scene continuity audit & rework task bridge.")
    p_ch28.add_argument("--input", required=True, help="JSON file with project_code, scene_spec, shots.")
    p_ch28.add_argument("--output", help="Optional output JSON file path.")

    p_ch30 = sub.add_parser("creative-depth-pipeline", help="Run Ch 30 creative depth & stress-test gate.")
    p_ch30.add_argument("--input", required=True, help="JSON file with creative depth review payload.")
    p_ch30.add_argument("--output", help="Optional output JSON file path.")

    p_ch31 = sub.add_parser("asset-discovery-dry-run", help="Run Ch 31 offline asset discovery planner.")
    p_ch31.add_argument("--input", required=True, help="JSON file with spec and optional candidate_records.")
    p_ch31.add_argument("--output", help="Optional output JSON file path.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_cli_parser().parse_args(argv)
    data = _load_json(args.input)

    if args.command == "scene-continuity-pipeline":
        result = run_scene_continuity_pipeline(
            data["scene_spec"],
            data["shots"],
            project_code=data["project_code"],
            drift_tolerance=float(data.get("drift_tolerance", 0.25)),
            flow_jump_tolerance=float(data.get("flow_jump_tolerance", 1.5)),
        )
    elif args.command == "creative-depth-pipeline":
        result = run_creative_depth_pipeline(data)
    elif args.command == "asset-discovery-dry-run":
        result = run_asset_discovery_dry_run(
            data["spec"],
            max_queries=int(data.get("max_queries", 5)),
            require_commercial=bool(data.get("require_commercial", True)),
            preferred_formats=data.get("preferred_formats"),
            candidate_records=data.get("candidate_records"),
            use_stub_provider=bool(data.get("use_stub_provider", False)),
        )
    else:
        raise PipelineBridgeError(f"Unsupported command: {args.command}")

    _write_or_print(result, args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
