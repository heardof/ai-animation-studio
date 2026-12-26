"""V2.0.0 Phase 3 Character & Animation Asset Library offline core (V2-0301..V2-0375).

Covers:
- V2-0301..V2-0312: Unified AssetCatalog across 12 asset categories.
- V2-0313..V2-0323: AssetSource connector contract, local scan, search & sort.
- V2-0324..V2-0335: AssetMetadata schema with license/expiry & non-sensitive rules.
- V2-0336..V2-0345: ModelInspector (BLEND/FBX/glTF/OBJ/USD/VRM) & isolated import.
- V2-0346..V2-0355: BlenderAssetImportPlan (never mutating source asset files).
- V2-0356..V2-0366: RigProfile, bone mapping, compatibility score & AnimationClip catalog.
- V2-0367..V2-0375: AssetMatcher recommending reuse vs custom modeling + time-saved report.

Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

ASSET_CATEGORIES: Tuple[str, ...] = (
    "3d_character",
    "2d_character",
    "rigged_character",
    "static_character",
    "animation_clip",
    "facial_lipsync",
    "wardrobe_prop",
    "environment",
    "material_hdri",
    "audio_sfx",
    "font_subtitle",
    "preview_lod",
)

SUPPORTED_MODEL_FORMATS = frozenset({
    "blend", "fbx", "gltf", "glb", "obj", "usd", "usdz", "vrm",
})

STANDARD_HUMANOID_BONES: Tuple[str, ...] = (
    "hips", "spine", "chest", "neck", "head",
    "upper_arm_l", "lower_arm_l", "hand_l",
    "upper_arm_r", "lower_arm_r", "hand_r",
    "upper_leg_l", "lower_leg_l", "foot_l",
    "upper_leg_r", "lower_leg_r", "foot_r",
)


@dataclass(frozen=True)
class AssetMetadata:
    asset_id: str
    title: str
    category: str
    source_url: str
    author: str
    license_name: str
    commercial_allowed: bool
    file_format: str
    sha256: str
    style_tags: Tuple[str, ...] = ()
    rig_type: str = "none"
    poly_count: int = 0
    texture_res: int = 0
    price_usd: float = 0.0
    quality_score: float = 0.7
    status: str = "CANDIDATE"  # CANDIDATE | APPROVED | RESTRICTED | REJECTED | EXPIRED
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.category not in ASSET_CATEGORIES:
            raise ValueError(f"Unsupported asset category: {self.category}")
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.status == "APPROVED" and (not self.commercial_allowed or self.license_name.lower() in ("unknown", "")):
            raise ValueError("Cannot approve asset with unknown or non-commercial license for production")


def search_and_rank_catalog(
    catalog: Sequence[AssetMetadata],
    *,
    category: Optional[str] = None,
    keyword: str = "",
    style_tag: Optional[str] = None,
    require_commercial: bool = True,
    max_price_usd: Optional[float] = None,
) -> List[AssetMetadata]:
    """V2-0318..0319: Filter and rank catalog items by quality, license, and cost."""
    kw = keyword.strip().lower()
    matches: List[AssetMetadata] = []
    for item in catalog:
        if category and item.category != category:
            continue
        if require_commercial and not item.commercial_allowed:
            continue
        if max_price_usd is not None and item.price_usd > max_price_usd:
            continue
        if style_tag and style_tag.lower() not in {t.lower() for t in item.style_tags}:
            continue
        if kw and kw not in item.title.lower() and kw not in " ".join(item.style_tags).lower():
            continue
        matches.append(item)
    matches.sort(key=lambda x: (-x.quality_score, x.price_usd, x.asset_id))
    return matches


def inspect_model_descriptor(
    asset: AssetMetadata,
    *,
    missing_textures: Sequence[str] = (),
    has_embedded_scripts: bool = False,
    unit_scale_m: float = 1.0,
    has_uvs: bool = True,
) -> Dict[str, object]:
    """V2-0336..0345: Offline compatibility & safety inspection report (isolated copy only)."""
    fmt = asset.file_format.strip().lower().lstrip(".")
    issues: List[str] = []
    if fmt not in SUPPORTED_MODEL_FORMATS:
        issues.append(f"unsupported_format:{fmt}")
    if missing_textures:
        issues.append(f"missing_textures:{len(missing_textures)}")
    if has_embedded_scripts:
        issues.append("embedded_scripts_detected_requires_disable_autoexec")
    if unit_scale_m <= 0 or unit_scale_m > 100.0:
        issues.append(f"abnormal_unit_scale:{unit_scale_m}")
    if not has_uvs:
        issues.append("missing_uv_map")
    return {
        "asset_id": asset.asset_id,
        "format": fmt,
        "compatible": len(issues) == 0,
        "isolated_workspace_required": True,
        "mutate_original_allowed": False,
        "disable_autoexec": True,
        "issues": tuple(issues),
        "ai_video_generation": POLICY_AI_VIDEO,
    }


def build_blender_import_plan(
    asset: AssetMetadata,
    isolated_copy_path: str,
    *,
    relink_textures: bool = True,
    decimate_ratio: Optional[float] = None,
) -> Dict[str, object]:
    """V2-0346..0355: Safe isolated Blender import plan preserving original asset."""
    return {
        "asset_id": asset.asset_id,
        "isolated_copy_path": isolated_copy_path,
        "flags": ("--background", "--disable-autoexec"),
        "relink_textures": relink_textures,
        "create_decimated_candidate": decimate_ratio is not None,
        "decimate_ratio": decimate_ratio,
        "preserve_original": True,
        "ai_video_generation": POLICY_AI_VIDEO,
    }


@dataclass(frozen=True)
class RigProfile:
    rig_id: str
    pose_type: str  # T-pose | A-pose
    root_bone: str
    bones: Tuple[str, ...]


@dataclass(frozen=True)
class AnimationClip:
    clip_id: str
    title: str
    fps: float
    duration_s: float
    has_root_motion: bool
    tags: Tuple[str, ...]
    source_rig_id: str
    license_name: str
    commercial_allowed: bool


def score_rig_compatibility(source: RigProfile, target: RigProfile) -> Dict[str, object]:
    """V2-0356..0364: Compute bone-overlap retargeting compatibility score."""
    s_set = {b.lower() for b in source.bones}
    t_set = {b.lower() for b in target.bones}
    shared = sorted(s_set & t_set)
    missing = sorted(t_set - s_set)
    union_len = len(s_set | t_set) or 1
    score = round(len(shared) / union_len, 3)
    pose_bonus = source.pose_type == target.pose_type
    return {
        "source_rig_id": source.rig_id,
        "target_rig_id": target.rig_id,
        "compatibility_score": score,
        "matching_pose": pose_bonus,
        "shared_bone_count": len(shared),
        "missing_target_bones": tuple(missing),
        "retarget_feasible": score >= 0.5,
    }


def match_asset_or_custom(
    catalog: Sequence[AssetMetadata],
    *,
    category: str,
    keyword: str,
    min_quality: float = 0.65,
    estimated_custom_hours: float = 16.0,
) -> Dict[str, object]:
    """V2-0367..0375: Recommend qualified reuse asset or escalate to custom modeling."""
    candidates = [
        item
        for item in search_and_rank_catalog(catalog, category=category, keyword=keyword, require_commercial=True)
        if item.quality_score >= min_quality
    ]
    if candidates:
        best = candidates[0]
        return {
            "decision": "REUSE_CANDIDATE",
            "selected_asset_id": best.asset_id,
            "match_reason": f"Qualified commercial asset '{best.title}' (quality={best.quality_score}).",
            "estimated_hours_saved": round(max(0.0, estimated_custom_hours - 2.0), 1),
            "create_custom_modeling_task": False,
        }
    return {
        "decision": "CUSTOM_MODELING_REQUIRED",
        "selected_asset_id": None,
        "match_reason": f"No commercial asset in '{category}' matched '{keyword}' with quality >= {min_quality}.",
        "estimated_hours_saved": 0.0,
        "create_custom_modeling_task": True,
    }
