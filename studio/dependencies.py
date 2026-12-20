from __future__ import annotations

from importlib.util import find_spec


DEPENDENCIES = (
    {"id": "python", "tier": "required", "kind": "runtime",
     "required_for": ["studio_runtime"], "requires": []},
    {"id": "ffmpeg", "tier": "required", "kind": "external_tool",
     "required_for": ["video_rendering", "audio_muxing"], "requires": []},
    {"id": "ffprobe", "tier": "required", "kind": "external_tool",
     "required_for": ["render_validation", "media_metadata"], "requires": []},
    {"id": "krita", "tier": "recommended", "kind": "external_tool",
     "recommended_for": ["raster_drawing"], "requires": []},
    {"id": "opentoonz", "tier": "recommended", "kind": "external_tool",
     "recommended_for": ["2d_animation"], "requires": []},
    {"id": "blender", "tier": "recommended", "kind": "external_tool",
     "recommended_for": ["3d_animation"], "requires": []},
    {"id": "pillow", "tier": "optional", "kind": "python_package",
     "optional_for": ["image_preview", "image_processing"], "requires": []},
)


CAPABILITIES = {
    "studio_runtime": {"requires": ["python"]},
    "video_rendering": {"requires": ["ffmpeg"]},
    "audio_muxing": {"requires": ["ffmpeg"]},
    "render_validation": {"requires": ["ffprobe"]},
    "media_metadata": {"requires": ["ffprobe"]},
    "raster_drawing": {"recommends": ["krita"]},
    "2d_animation": {"recommends": ["opentoonz"]},
    "3d_animation": {"recommends": ["blender"]},
    "image_preview": {"optional": ["pillow"]},
    "image_processing": {"optional": ["pillow"]},
}


def build_dependency_report(tools, python_available=True, pillow_available=None):
    """Resolve capability dependencies without installing or changing the host."""
    if pillow_available is None:
        pillow_available = find_spec("PIL") is not None
    available = {item.get("name"): item.get("status") in {"TEST_PASSED", "INSTALLED", "LAUNCHABLE",
                 "LAUNCHABLE_VERSION_UNREPORTED", "INSTALLED_PROBE_UNSUPPORTED"}
                 for item in tools}
    available["python"] = bool(python_available)
    available["pillow"] = bool(pillow_available)
    inventory = []
    for dependency in DEPENDENCIES:
        item = dict(dependency)
        item["available"] = available.get(item["id"], False)
        item["status"] = "AVAILABLE" if item["available"] else "MISSING"
        inventory.append(item)
    by_id = {item["id"]: item for item in inventory}
    capability_report = {}
    for name, rules in CAPABILITIES.items():
        required = rules.get("requires", [])
        recommended = rules.get("recommends", [])
        optional = rules.get("optional", [])
        missing_required = [item for item in required if not by_id[item]["available"]]
        missing_recommended = [item for item in recommended if not by_id[item]["available"]]
        missing_optional = [item for item in optional if not by_id[item]["available"]]
        capability_report[name] = {
            "status": "UNAVAILABLE" if missing_required else (
                "DEGRADED" if missing_recommended else "READY"),
            "missing_required": missing_required,
            "missing_recommended": missing_recommended,
            "missing_optional": missing_optional,
        }
    return {
        "schema_version": "1.0",
        "installation_performed": False,
        "inventory": inventory,
        "capabilities": capability_report,
        "ai_video_generation": "PROHIBITED",
    }
