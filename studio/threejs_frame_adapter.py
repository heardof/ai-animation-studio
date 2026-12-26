"""V2.0.0 Chapter 29 Three.js deterministic frame-sampling adapter specification.

Covers offline contracts for V2-1788..V2-1792:
- V2-1788: Project manifest, asset loading list & script execution spec.
- V2-1789: Scene, camera rig, lighting, PBR, procedural geometry & skeletal animation spec.
- V2-1790: GLSL/TSL/WGSL shader, WebGL/WebGPU backend & post-processing config.
- V2-1791: Deterministic frame sampling renderFrame(frameIndex) -> frame sequence plan.
- V2-1792: Multi-shot reproducible benchmark comparison via frame hashes.

Hard policy: Three.js deterministic frame rendering is traditional procedural
graphics output, NOT AI video generation. ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"
ALLOWED_BACKENDS = ("webgl2", "webgpu")
ALLOWED_SHADER_LANGS = ("glsl", "tsl", "wgsl")


@dataclass(frozen=True)
class ThreeJsShaderSpec:
    shader_id: str
    language: str  # glsl | tsl | wgsl
    backend: str  # webgl2 | webgpu
    entry_point: str
    uniforms: Tuple[str, ...] = ("uTime", "uResolution", "uFrameIndex")

    def __post_init__(self) -> None:
        if self.language not in ALLOWED_SHADER_LANGS:
            raise ValueError(f"Unsupported shader language: {self.language}")
        if self.backend not in ALLOWED_BACKENDS:
            raise ValueError(f"Unsupported backend: {self.backend}")
        if self.language == "wgsl" and self.backend != "webgpu":
            raise ValueError("WGSL shaders require backend='webgpu'")


@dataclass(frozen=True)
class ThreeJsShotSpec:
    shot_id: str
    start_frame: int
    end_frame: int
    camera_fov_deg: float
    camera_position: Tuple[float, float, float]
    camera_target: Tuple[float, float, float]
    uses_skeletal_anim: bool = False
    procedural_elements: Tuple[str, ...] = ()

    @property
    def frame_count(self) -> int:
        return self.end_frame - self.start_frame + 1


@dataclass(frozen=True)
class ThreeJsProjectManifest:
    project_id: str
    three_version: str
    backend: str
    width: int
    height: int
    fps: float
    color_space: str
    shots: Tuple[ThreeJsShotSpec, ...]
    shaders: Tuple[ThreeJsShaderSpec, ...]
    assets_gltf: Tuple[str, ...]
    post_processing: Tuple[str, ...] = ("aces_filmic_tonemapping", "smaa")
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.backend not in ALLOWED_BACKENDS:
            raise ValueError(f"Unsupported backend: {self.backend}")
        if self.width <= 0 or self.height <= 0 or self.fps <= 0:
            raise ValueError("width, height, and fps must be positive")
        if not self.shots:
            raise ValueError("At least one shot is required")


def build_frame_sampling_plan(manifest: ThreeJsProjectManifest) -> List[Dict[str, object]]:
    """V2-1791: Generate deterministic absolute-time renderFrame(frameIndex) schedule."""
    plan: List[Dict[str, object]] = []
    for shot in manifest.shots:
        if shot.end_frame < shot.start_frame:
            raise ValueError(f"Invalid frame range in shot '{shot.shot_id}'")
        for frame_idx in range(shot.start_frame, shot.end_frame + 1):
            abs_time_s = round(frame_idx / manifest.fps, 6)
            plan.append(
                {
                    "shot_id": shot.shot_id,
                    "frame_index": frame_idx,
                    "abs_time_s": abs_time_s,
                    "output_file": f"frames/{shot.shot_id}_{frame_idx:05d}.png",
                    "render_call": f"renderFrame({frame_idx})",
                    "color_space": manifest.color_space,
                    "resolution": f"{manifest.width}x{manifest.height}",
                }
            )
    return plan


def compute_manifest_digest(manifest: ThreeJsProjectManifest) -> str:
    """Compute a stable SHA-256 digest of the render manifest for reproducibility checks."""
    canonical = json.dumps(
        {
            "project_id": manifest.project_id,
            "three_version": manifest.three_version,
            "backend": manifest.backend,
            "width": manifest.width,
            "height": manifest.height,
            "fps": manifest.fps,
            "color_space": manifest.color_space,
            "shots": [
                {
                    "shot_id": s.shot_id,
                    "start_frame": s.start_frame,
                    "end_frame": s.end_frame,
                    "fov": s.camera_fov_deg,
                    "pos": s.camera_position,
                    "target": s.camera_target,
                }
                for s in manifest.shots
            ],
            "shaders": [(sh.shader_id, sh.language, sh.backend, sh.entry_point) for sh in manifest.shaders],
            "assets_gltf": list(manifest.assets_gltf),
            "post_processing": list(manifest.post_processing),
        },
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def verify_benchmark_reproducibility(
    manifest: ThreeJsProjectManifest,
    run_a_hashes: Dict[str, str],
    run_b_hashes: Dict[str, str],
) -> Dict[str, object]:
    """V2-1792: Compare two deterministic render passes for frame-identical outputs."""
    mismatched = sorted(
        frame for frame in set(run_a_hashes) | set(run_b_hashes) if run_a_hashes.get(frame) != run_b_hashes.get(frame)
    )
    has_shader = len(manifest.shaders) >= 1
    has_anim = any(s.uses_skeletal_anim for s in manifest.shots)
    has_multi_shot = len(manifest.shots) >= 3
    return {
        "passed": len(mismatched) == 0 and has_shader and has_anim and has_multi_shot,
        "ai_video_generation": POLICY_AI_VIDEO,
        "manifest_digest": compute_manifest_digest(manifest),
        "frames_compared": len(set(run_a_hashes) | set(run_b_hashes)),
        "mismatched_frames": tuple(mismatched),
        "has_custom_shader": has_shader,
        "has_skeletal_animation": has_anim,
        "has_three_plus_shots": has_multi_shot,
    }
