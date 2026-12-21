"""Deterministic fallback-route decisions for missing production tools.

This module never installs, downloads, launches or silently substitutes tools.
Every route reports capability gaps and quality impact, and requires user approval.
"""
from __future__ import annotations

from copy import deepcopy

QUALITY_FLOORS = {"preserve", "allow_reduced", "allow_deferred"}
DEFAULT_REQUIREMENTS = {
    "python": ["studio_runtime"],
    "ffmpeg": ["video_encoding", "audio_muxing"],
    "ffprobe": ["media_metadata", "stream_probe"],
    "krita": ["raster_drawing"],
    "opentoonz": ["2d_animation", "frame_sequence"],
    "blender": ["3d_modeling", "3d_rendering"],
    "pillow": ["image_resize", "image_preview"],
}

ROUTE_CATALOG = {
    "opentoonz": [
        {
            "route_id": "opentoonz_to_blender_2d", "fallback_tool": "blender",
            "supports": ["2d_animation", "frame_sequence", "camera_motion", "compositing"],
            "excludes": ["opentoonz_scene_compatibility", "xsheet_workflow"],
            "quality_impact": "WORKFLOW_CHANGE",
            "limitations": [
                "Existing .tnz scenes do not become Blender projects automatically.",
                "The animation scene must be rebuilt or exported through an explicit interchange workflow.",
            ],
            "priority": 1,
        },
        {
            "route_id": "opentoonz_to_krita_frames", "fallback_tool": "krita",
            "supports": ["raster_drawing", "frame_sequence"],
            "excludes": ["timeline_xsheet", "camera_animation", "cutout_rigging"],
            "quality_impact": "REDUCED",
            "limitations": [
                "Use a manually managed numbered frame sequence.",
                "Timeline, camera and cutout-rig features are not equivalent.",
            ],
            "priority": 2,
        },
    ],
    "blender": [
        {
            "route_id": "blender_to_opentoonz_2d", "fallback_tool": "opentoonz",
            "supports": ["2d_animation", "frame_sequence", "xsheet_workflow"],
            "excludes": ["3d_modeling", "3d_rendering", "3d_rigging", "physics"],
            "quality_impact": "REDUCED",
            "limitations": [
                "This route is suitable only when the shot can be redesigned as 2D animation.",
                "3D geometry, lighting, rigging and simulation are not preserved.",
            ],
            "priority": 1,
        },
        {
            "route_id": "blender_to_krita_frames", "fallback_tool": "krita",
            "supports": ["raster_drawing", "frame_sequence"],
            "excludes": ["3d_modeling", "3d_rendering", "3d_rigging", "physics", "camera_motion"],
            "quality_impact": "REDUCED",
            "limitations": ["A manually drawn 2D replacement is required; 3D scene data is not portable."],
            "priority": 2,
        },
    ],
    "krita": [
        {
            "route_id": "krita_to_opentoonz_drawing", "fallback_tool": "opentoonz",
            "supports": ["raster_drawing", "frame_sequence", "2d_animation"],
            "excludes": ["advanced_raster_brushes", "photo_editing", "krita_document_compatibility"],
            "quality_impact": "REDUCED",
            "limitations": ["Brush behavior, layer effects and .kra document fidelity are not guaranteed."],
            "priority": 1,
        },
        {
            "route_id": "krita_to_blender_texture_paint", "fallback_tool": "blender",
            "supports": ["texture_painting", "3d_asset_painting", "frame_sequence"],
            "excludes": ["advanced_raster_brushes", "photo_editing", "krita_document_compatibility"],
            "quality_impact": "REDUCED",
            "limitations": ["Blender texture painting is not a general replacement for a raster painting application."],
            "priority": 2,
        },
    ],
    "ffprobe": [
        {
            "route_id": "ffprobe_to_ffmpeg_metadata", "fallback_tool": "ffmpeg",
            "supports": ["media_metadata", "stream_probe"],
            "excludes": ["structured_metadata_json", "dedicated_probe_binary"],
            "quality_impact": "REDUCED",
            "limitations": ["Metadata must be parsed from FFmpeg diagnostic output; prefer ffprobe JSON when available."],
            "priority": 1,
        },
    ],
    "ffmpeg": [
        {
            "route_id": "ffmpeg_defer_encoded_delivery", "fallback_tool": None,
            "supports": ["frame_sequence_export", "separate_audio_assets", "project_archive"],
            "excludes": ["encoded_video_delivery", "audio_muxing"],
            "quality_impact": "DEFERRED",
            "limitations": [
                "Keep the verified frame sequence and audio assets; defer MP4/WebM encoding.",
                "Do not replace missing FFmpeg with an AI video-generation service.",
            ],
            "priority": 1,
        },
    ],
    "pillow": [
        {
            "route_id": "pillow_builtin_basic_metadata", "fallback_tool": None,
            "supports": ["basic_image_metadata", "file_inventory", "sha256"],
            "excludes": ["image_resize", "image_filters", "thumbnail_generation"],
            "quality_impact": "REDUCED",
            "limitations": ["Python standard-library inspection is not a replacement for image decoding or processing."],
            "priority": 1,
        },
    ],
    "python": [],
}


def _normalize_available_tools(available_tools):
    if isinstance(available_tools, dict):
        return {str(name).lower() for name, available in available_tools.items() if available is True}
    if not isinstance(available_tools, (list, tuple, set)):
        raise ValueError("available_tools must be a list of tool ids or a boolean mapping")
    available = set()
    for item in available_tools:
        if isinstance(item, str):
            available.add(item.lower())
        elif isinstance(item, dict):
            name = item.get("id") or item.get("name")
            status = item.get("available")
            if status is None:
                status_value = item.get("status")
                status = isinstance(status_value, str) and status_value in {
                    "AVAILABLE", "TEST_PASSED", "INSTALLED", "LAUNCHABLE", "READY", "VERIFIED"
                }
            if isinstance(name, str) and status is True:
                available.add(name.lower())
        else:
            raise ValueError("available_tools entries must be strings or objects")
    return available


def recommend_alternative_routes(
    missing_dependency, available_tools, required_capabilities=None, quality_floor="preserve"
):
    """Return deterministic alternatives and explicit blockers without side effects."""
    if not isinstance(missing_dependency, str) or missing_dependency.lower() not in ROUTE_CATALOG:
        raise ValueError("Unsupported dependency id")
    missing_dependency = missing_dependency.lower()
    if not isinstance(quality_floor, str) or quality_floor not in QUALITY_FLOORS:
        raise ValueError("quality_floor must be one of: " + ", ".join(sorted(QUALITY_FLOORS)))
    available = _normalize_available_tools(available_tools)
    required = DEFAULT_REQUIREMENTS.get(missing_dependency, []) if required_capabilities is None else required_capabilities
    if not isinstance(required, (list, tuple, set)) or any(
        not isinstance(capability, str) or not capability.strip() for capability in required
    ):
        raise ValueError("required_capabilities must be a collection of non-empty strings")
    required = sorted(set(required))
    allowed_impacts = {
        "preserve": {"NONE", "WORKFLOW_CHANGE"},
        "allow_reduced": {"NONE", "WORKFLOW_CHANGE", "REDUCED"},
        "allow_deferred": {"NONE", "WORKFLOW_CHANGE", "REDUCED", "DEFERRED"},
    }[quality_floor]
    candidates = []
    for route in sorted(ROUTE_CATALOG[missing_dependency], key=lambda item: (item["priority"], item["route_id"])):
        item = deepcopy(route)
        fallback = item["fallback_tool"]
        fallback_available = fallback is None or fallback in available
        missing_capabilities = sorted(set(required) - set(item["supports"]))
        blockers = []
        if not fallback_available:
            blockers.append("FALLBACK_TOOL_NOT_AVAILABLE")
        if missing_capabilities:
            blockers.append("REQUIRED_CAPABILITIES_NOT_COVERED")
        if item["quality_impact"] not in allowed_impacts:
            blockers.append("QUALITY_FLOOR_NOT_MET")
        item.update({
            "status": "READY_FOR_USER_APPROVAL" if not blockers else "BLOCKED",
            "fallback_available": fallback_available,
            "required_capabilities": required,
            "missing_capabilities": missing_capabilities,
            "quality_floor": quality_floor,
            "blockers": blockers,
            "user_approval_required": True,
            "automatic_switch_allowed": False,
            "installation_performed": False,
        })
        candidates.append(item)
    ready = [item for item in candidates if item["status"] == "READY_FOR_USER_APPROVAL"]
    return {
        "schema_version": "1.0",
        "decision_type": "alternative_production_route",
        "missing_dependency": missing_dependency,
        "required_capabilities": required,
        "available_tools": sorted(available),
        "quality_floor": quality_floor,
        "status": "ALTERNATIVE_AVAILABLE" if ready else "NO_SAFE_ALTERNATIVE",
        "recommended_routes": ready,
        "blocked_candidates": [item for item in candidates if item["status"] == "BLOCKED"],
        "automatic_switch_allowed": False,
        "user_approval_required": True,
        "installation_performed": False,
        "network_accessed": False,
        "ai_video_generation": "PROHIBITED",
    }
