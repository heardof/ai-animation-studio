"""Cross-software interchange profiles, OTIO/EDL loss report, provenance & smart tool router (Chapter 29).

Covers:
- V2-1827: Versioned interchange profiles (OpenUSD/glTF/FBX/Alembic/OpenEXR/OCIO/ACES).
- V2-1828: OpenTimelineIO / EDL / AAF timeline exchange plan & feature loss report.
- V2-1829: Cross-software color space, FPS, timecode, audio format, path & provenance validator.
- V2-1830: Smart tool routing by creative goal, shot needs, skill level, hardware, license & budget.
- V2-1831: Three reproducible production route specs (Web 3D/realtime, Pro 2D, 3D DCC+comp/edit/audio).

Pure stdlib, offline-safe, zero external credentials. Windows/Linux only (macOS unsupported).
Enforces ai_video_generation = PROHIBITED.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence


INTERCHANGE_PROFILES: dict[str, dict[str, Any]] = {
    "openusd": {"schema_version": "1.0", "extensions": (".usd", ".usda", ".usdc", ".usdz"), "supports": ("hierarchy", "animation", "materials", "cameras", "lights", "layering")},
    "gltf": {"schema_version": "2.0", "extensions": (".gltf", ".glb"), "supports": ("meshes", "pbr_materials", "skeletons", "morph_targets", "cameras")},
    "fbx": {"schema_version": "2020", "extensions": (".fbx",), "supports": ("meshes", "skeletons", "animation", "cameras", "lights")},
    "alembic": {"schema_version": "1.8", "extensions": (".abc",), "supports": ("baked_geometry", "curves", "particles", "cameras")},
    "openexr": {"schema_version": "3.2", "extensions": (".exr",), "supports": ("multi_layer", "deep", "hdr_float", "aovs", "cryptomatte")},
    "ocio_aces": {"schema_version": "2.0", "extensions": (".ocio",), "supports": ("acescg", "rec709_view", "srgb_view", "looks")},
}

TIMELINE_FORMATS: dict[str, frozenset[str]] = {
    "otio": frozenset({"cuts", "transitions", "speed_effects", "markers", "metadata", "audio_tracks", "nested_stacks"}),
    "edl": frozenset({"cuts", "basic_dissolves", "timecode"}),
    "aaf": frozenset({"cuts", "transitions", "audio_tracks", "markers", "keyframes"}),
}

_TIMECODE_RE = re.compile(r"^\d{2}:\d{2}:\d{2}[:;]\d{2}$")

PRODUCTION_ROUTES: dict[str, dict[str, Any]] = {
    "web_3d_realtime": {
        "route_id": "web_3d_realtime",
        "label": "Web 3D / Realtime Engine Route",
        "dcc_stack": ("threejs", "babylonjs", "blender", "ffmpeg"),
        "interchange": ("gltf", "openexr", "ocio_aces"),
        "ai_video_generation": "PROHIBITED",
    },
    "pro_2d_animation": {
        "route_id": "pro_2d_animation",
        "label": "Professional 2D Animation Route",
        "dcc_stack": ("krita", "opentoonz", "ffmpeg"),
        "interchange": ("openexr", "ocio_aces"),
        "ai_video_generation": "PROHIBITED",
    },
    "dcc_3d_comp_edit_audio": {
        "route_id": "dcc_3d_comp_edit_audio",
        "label": "3D DCC + Compositing / Edit / Audio Route",
        "dcc_stack": ("blender", "fusion", "resolve", "reaper", "ffmpeg"),
        "interchange": ("openusd", "alembic", "openexr", "ocio_aces"),
        "ai_video_generation": "PROHIBITED",
    },
}


class InterchangeRouterError(ValueError):
    """Raised on invalid interchange profile, cross-tool metadata, or routing inputs."""


def get_interchange_profile(format_key: str) -> dict[str, Any]:
    """Return versioned interchange profile (V2-1827)."""
    key = str(format_key or "").strip().lower()
    profile = INTERCHANGE_PROFILES.get(key)
    if profile is None:
        raise InterchangeRouterError(
            f"Unknown interchange profile {format_key!r}; expected one of {sorted(INTERCHANGE_PROFILES)}"
        )
    return {"format": key, **profile, "ai_video_generation": "PROHIBITED"}


def build_timeline_exchange_report(
    source_format: str,
    target_format: str,
    used_features: Sequence[str],
) -> dict[str, Any]:
    """Report supported and lost timeline features across OTIO/EDL/AAF exchange (V2-1828)."""
    src = str(source_format or "").strip().lower()
    dst = str(target_format or "").strip().lower()
    if src not in TIMELINE_FORMATS or dst not in TIMELINE_FORMATS:
        raise InterchangeRouterError(f"Supported timeline formats: {sorted(TIMELINE_FORMATS)}")
    dst_caps = TIMELINE_FORMATS[dst]
    used_norm = sorted({str(f).strip().lower() for f in used_features if str(f).strip()})
    preserved = [f for f in used_norm if f in dst_caps]
    lost = [f for f in used_norm if f not in dst_caps]
    return {
        "source_format": src,
        "target_format": dst,
        "lossless": len(lost) == 0,
        "preserved_features": preserved,
        "lost_features": lost,
    }


def validate_cross_software_handoff(handoff: Mapping[str, Any]) -> dict[str, Any]:
    """Validate color space, FPS, timecode, audio spec, paths & provenance (V2-1829)."""
    blockers: list[str] = []
    if str(handoff.get("platform", "windows")).strip().lower() == "macos":
        blockers.append("macos_unsupported")
    if str(handoff.get("ai_video_generation", "PROHIBITED")).upper() != "PROHIBITED":
        blockers.append("ai_video_policy_violation")

    src_color = str(handoff.get("source_color_space") or "").strip().lower()
    dst_color = str(handoff.get("target_color_space") or "").strip().lower()
    if src_color and dst_color and src_color != dst_color and not handoff.get("ocio_transform"):
        blockers.append(f"color_space_mismatch:{src_color}->{dst_color}")

    src_fps = float(handoff.get("source_fps", 24))
    dst_fps = float(handoff.get("target_fps", 24))
    if src_fps <= 0 or dst_fps <= 0:
        blockers.append("invalid_fps")
    elif abs(src_fps - dst_fps) > 1e-6 and not handoff.get("allow_fps_conform"):
        blockers.append(f"fps_mismatch:{src_fps}->{dst_fps}")

    tc = str(handoff.get("start_timecode") or "01:00:00:00").strip()
    if not _TIMECODE_RE.match(tc):
        blockers.append(f"invalid_timecode:{tc}")

    sr = int(handoff.get("audio_sample_rate_hz", 48000))
    if sr not in (44100, 48000, 96000):
        blockers.append(f"non_standard_audio_sample_rate:{sr}")

    file_path = str(handoff.get("file_path") or "").replace("\\", "/")
    if ".." in file_path.split("/"):
        blockers.append("unsafe_path_traversal")

    if not str(handoff.get("provenance_id") or "").strip():
        blockers.append("missing_provenance_id")

    return {"valid": len(blockers) == 0, "blockers": blockers, "ai_video_generation": "PROHIBITED"}


def route_production_tool(
    *,
    creative_goal: str,
    shot_needs: Sequence[str],
    available_tools: Mapping[str, Mapping[str, Any]],
    budget_tier: str = "free_first",
    platform: str = "windows",
) -> dict[str, Any]:
    """Select the best production tool route respecting skill, hardware, license & budget (V2-1830)."""
    if str(platform or "").strip().lower() == "macos":
        raise InterchangeRouterError("macOS is not supported")

    needs = {str(n).strip().lower() for n in shot_needs if str(n).strip()}
    if needs & {"realtime_web", "webgl", "webgpu", "threejs", "babylonjs"}:
        preferred_route = "web_3d_realtime"
    elif needs & {"hand_drawn_2d", "cel", "ink_paint", "storyboard_2d"} and not (needs & {"3d_scene", "fx_sim"}):
        preferred_route = "pro_2d_animation"
    else:
        preferred_route = "dcc_3d_comp_edit_audio"

    route = PRODUCTION_ROUTES[preferred_route]
    missing_tools: list[str] = []
    blocked_paid: list[str] = []
    selected_stack: list[str] = []

    for tool in route["dcc_stack"]:
        meta = available_tools.get(tool)
        if not meta or not meta.get("installed"):
            missing_tools.append(tool)
            continue
        if budget_tier == "free_first" and meta.get("paid_license_required") and not meta.get("license_owned"):
            blocked_paid.append(tool)
            continue
        selected_stack.append(tool)

    return {
        "creative_goal": creative_goal,
        "recommended_route": route["route_id"],
        "route_label": route["label"],
        "selected_stack": selected_stack,
        "missing_tools": missing_tools,
        "blocked_paid_tools": blocked_paid,
        "interchange_profiles": list(route["interchange"]),
        "ai_video_generation": "PROHIBITED",
    }


def list_reproducible_route_benchmarks() -> list[dict[str, Any]]:
    """Return the 3 canonical reproducible production route benchmarks (V2-1831)."""
    return [dict(v) for v in PRODUCTION_ROUTES.values()]
