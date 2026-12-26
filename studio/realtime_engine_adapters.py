"""V2.0.0 Chapter 29 realtime engine & Web 3D adapter specs (V2-1793..V2-1807).

Covers offline versioned project manifests, capability matrices, deterministic
frame-sequence schedules, and reopen/re-render checks for:
- Babylon.js (V2-1793..V2-1795)
- Unreal Engine (V2-1796..V2-1800)
- Unity (V2-1801..V2-1804)
- Godot (V2-1805..V2-1807)

Hard policy: Real-time engine deterministic offline frame rendering is NOT
AI video generation. ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

ENGINE_CAPABILITY_PROFILES: Dict[str, Dict[str, object]] = {
    "babylonjs": {
        "task_ids": ("V2-1793", "V2-1794", "V2-1795"),
        "primary_api": "Scene / NodeMaterial / FrameGraph / WebGPU",
        "asset_formats": ("gltf", "glb", "env"),
        "deterministic_mode": "manual_render_loop_fixed_delta",
        "license_type": "Apache-2.0",
        "skill_ceiling_without_benchmark": "L2",
    },
    "unreal": {
        "task_ids": ("V2-1796", "V2-1797", "V2-1798", "V2-1799", "V2-1800"),
        "primary_api": "Sequencer / CineCamera / ControlRig / Niagara / MRQ / USD",
        "asset_formats": ("usd", "fbx", "alembic", "exr"),
        "deterministic_mode": "movie_render_queue_frame_step",
        "license_type": "Commercial/EULA",
        "skill_ceiling_without_benchmark": "L2",
    },
    "unity": {
        "task_ids": ("V2-1801", "V2-1802", "V2-1803", "V2-1804"),
        "primary_api": "Timeline / Cinemachine / Animator / ShaderGraph / VFXGraph / Recorder",
        "asset_formats": ("fbx", "gltf", "usd", "exr"),
        "deterministic_mode": "unity_recorder_fixed_timestep",
        "license_type": "Commercial/Personal",
        "skill_ceiling_without_benchmark": "L2",
    },
    "godot": {
        "task_ids": ("V2-1805", "V2-1806", "V2-1807"),
        "primary_api": "SceneTree / AnimationPlayer / Skeleton2D_3D / Shaders / Parallax",
        "asset_formats": ("gltf", "glb", "png", "tscn"),
        "deterministic_mode": "movie_maker_fixed_fps",
        "license_type": "MIT",
        "skill_ceiling_without_benchmark": "L2",
    },
}


@dataclass(frozen=True)
class EngineProjectSpec:
    engine: str
    engine_version: str
    project_name: str
    render_pipeline: str  # e.g., WebGPU, Lumen/MRQ, URP/HDRP, Forward+
    width: int
    height: int
    fps: float
    frame_count: int
    output_format: str = "exr"  # exr | png
    requires_reopen_check: bool = True
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        key = self.engine.strip().lower()
        if key not in ENGINE_CAPABILITY_PROFILES:
            raise ValueError(f"Unsupported engine '{self.engine}'; expected {sorted(ENGINE_CAPABILITY_PROFILES)}")
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.width <= 0 or self.height <= 0 or self.fps <= 0 or self.frame_count <= 0:
            raise ValueError("width, height, fps, and frame_count must be positive")
        if self.output_format.lower() not in ("exr", "png"):
            raise ValueError("output_format must be 'exr' or 'png' (live screen recording forbidden)")


def build_engine_render_plan(spec: EngineProjectSpec) -> Dict[str, object]:
    """Generate a deterministic offline frame-sequence plan for any supported engine."""
    profile = ENGINE_CAPABILITY_PROFILES[spec.engine.strip().lower()]
    ext = spec.output_format.lower()
    frames: List[str] = [f"renders/{spec.project_name}_{i:05d}.{ext}" for i in range(spec.frame_count)]
    return {
        "engine": spec.engine.strip().lower(),
        "engine_version": spec.engine_version,
        "render_pipeline": spec.render_pipeline,
        "deterministic_mode": profile["deterministic_mode"],
        "license_type": profile["license_type"],
        "skill_ceiling_without_benchmark": profile["skill_ceiling_without_benchmark"],
        "task_ids": profile["task_ids"],
        "frame_count": spec.frame_count,
        "resolution": f"{spec.width}x{spec.height}",
        "fps": spec.fps,
        "sample_frames": tuple(frames[:3]),
        "last_frame": frames[-1],
        "screen_recording_allowed": False,
        "requires_reopen_check": spec.requires_reopen_check,
        "ai_video_generation": POLICY_AI_VIDEO,
    }


def evaluate_engine_readiness(
    engine: str,
    *,
    installed: bool,
    license_approved: bool,
    benchmark_passed: bool = False,
) -> Dict[str, object]:
    """Determine allowed skill level (L0-L4) strictly from verified evidence."""
    key = engine.strip().lower()
    if key not in ENGINE_CAPABILITY_PROFILES:
        raise ValueError(f"Unsupported engine: {engine}")
    if not installed:
        level = "L0"
    elif not license_approved:
        level = "L1"
    elif not benchmark_passed:
        level = "L2"
    else:
        level = "L3"
    return {
        "engine": key,
        "installed": installed,
        "license_approved": license_approved,
        "benchmark_passed": benchmark_passed,
        "skill_level": level,
        "ai_video_generation": POLICY_AI_VIDEO,
    }
