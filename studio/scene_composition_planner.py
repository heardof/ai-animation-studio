"""V2.0.0 Chapter 28 offline scene composition planner.

Covers remaining offline core tasks in docs/V2.0.0-DEVELOPMENT.md:
- V2-1743: Scene semantic analysis (location, time, activity, spatial purpose).
- V2-1747: Background character role duties & activity assignment.
- V2-1748: Scene-level character roster & shot-level visible population/flow plan.
- V2-1749: Cross-shot background character identity, look, wardrobe & appearance log.
- V2-1750: Clone/repetition/identical wardrobe/aimless background action detector.
- V2-1751: 2D/2.5D/3D crowd production strategy (strictly NO AI video generation).
- V2-1752: Complexity fallback plan that forbids silently dropping required roles.
- V2-1756: 4-layer depth description (foreground, midground, background, farground).
- V2-1757: Lateral/perimeter/corridor/adjacent-space extension checker.
- V2-1758: Multi-angle / multi-camera reusable spatial reference bundle.
- V2-1759: Coverage plan against isolated backdrops & abrupt edge cutoffs.
- V2-1760: Scene asset requirement manifest & library reference binding.
- V2-1761: Common space templates (office, lobby, corridor, street) with overrides.
- V2-1762: Configurable environmental dressing (furniture, equipment, signage, greenery).
- V2-1763: Time/weather/lighting/material consistency spec bound to Scene/Style Bible.
- V2-1765: DCC implementation strategy (2D layered, parallax, tiles, Blender/Scene Graph).
- V2-1766: Shot-purpose framing mix (establishing, wide, environment, close-up).
- V2-1767: Background detail density balance protecting narrative focus.
- V2-1769: Role category, behavior distribution, density & background activity audit.
- V2-1771: Environment depth-layer, edge-coverage, boundary & backdrop integrity audit.

Hard rule: ai_video_generation is ALWAYS "PROHIBITED".
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

PROHIBITED_TECH_TERMS = (
    "text_to_video",
    "image_to_video",
    "video_to_video",
    "ai_video",
    "sora",
    "runway",
    "kling",
    "veo",
    "pika",
    "luma",
)

DENSITY_ORDER = ("empty", "quiet", "sparse", "normal", "busy", "crowded")


def _assert_no_ai_video(text: str) -> None:
    lowered = text.lower()
    for term in PROHIBITED_TECH_TERMS:
        if term in lowered:
            raise ValueError(
                f"AI video generation is {POLICY_AI_VIDEO}; forbidden term detected: {term}"
            )


@dataclass(frozen=True)
class SceneSemanticAnalysis:
    scene_id: str
    location_type: str
    time_of_day: str
    activity: str
    spatial_purpose: str
    expected_density: str
    is_solo_justified: bool = False
    rationale: str = ""
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.expected_density not in DENSITY_ORDER:
            raise ValueError(f"Unsupported density level: {self.expected_density}")


def analyze_scene_semantics(
    scene_id: str,
    location_type: str,
    time_of_day: str,
    activity: str,
    *,
    solo_override: bool = False,
    solo_reason: str = "",
) -> SceneSemanticAnalysis:
    """V2-1743: Infer spatial purpose and expected density without collapsing crowds."""
    loc = location_type.strip().lower()
    tod = time_of_day.strip().lower()
    act = activity.strip().lower()

    if solo_override:
        if not solo_reason.strip():
            raise ValueError("solo_override requires an explicit solo_reason")
        return SceneSemanticAnalysis(
            scene_id=scene_id,
            location_type=loc,
            time_of_day=tod,
            activity=act,
            spatial_purpose="story_isolated_moment",
            expected_density="quiet",
            is_solo_justified=True,
            rationale=solo_reason.strip(),
        )

    is_late = any(k in tod for k in ("night", "midnight", "late", "深夜", "凌晨"))
    is_commute = any(k in tod for k in ("morning", "rush", "commute", "早", "上班", "高峰"))
    is_public_hub = any(
        k in loc for k in ("lobby", "entrance", "corridor", "street", "station", "大堂", "入口", "走廊", "街道")
    )
    is_office = any(k in loc for k in ("office", "workspace", "办公", "工位"))

    if is_late and not is_public_hub:
        density, purpose = "sparse", "after_hours_operations"
    elif is_commute and (is_public_hub or "check" in act or "入场" in act or "通行" in act):
        density, purpose = "busy", "peak_transit_and_access"
    elif is_commute and is_office:
        density, purpose = "normal", "daily_office_arrival"
    elif is_public_hub:
        density, purpose = "normal", "shared_circulation"
    elif is_office:
        density, purpose = "normal", "focused_collaboration"
    else:
        density, purpose = "sparse", "general_narrative_setting"

    rationale = (
        f"Derived from location='{loc}', time='{tod}', activity='{act}' -> "
        f"purpose='{purpose}', density='{density}'."
    )
    return SceneSemanticAnalysis(
        scene_id=scene_id,
        location_type=loc,
        time_of_day=tod,
        activity=act,
        spatial_purpose=purpose,
        expected_density=density,
        is_solo_justified=False,
        rationale=rationale,
    )


@dataclass(frozen=True)
class CharacterRosterEntry:
    character_id: str
    role_tier: str  # lead | supporting | functional | background | passerby | crowd_group
    duty: str
    activity: str
    wardrobe_id: str
    pose_signature: str
    appearance_tag: str
    silhouette_group: str = "standard"
    is_required: bool = True


@dataclass(frozen=True)
class ShotPopulationSlice:
    shot_id: str
    framing: str  # establishing | wide | medium | close_up | insert
    visible_character_ids: Tuple[str, ...]
    motion_paths: Dict[str, str]
    notes: str = ""


@dataclass(frozen=True)
class SceneRosterPlan:
    scene_id: str
    entries: Tuple[CharacterRosterEntry, ...]
    shot_slices: Tuple[ShotPopulationSlice, ...]
    appearance_log: Dict[str, Tuple[str, ...]]  # character_id -> tuple of shot_ids


ROLE_DUTY_LIBRARY: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "lobby": (
        ("security_guard", "checking badges at turnstile"),
        ("receptionist", "greeting visitor at front desk"),
        ("commuter_employee", "walking toward elevator bank"),
        ("courier", "delivering parcel to reception"),
        ("maintenance_staff", "inspecting lobby signage"),
    ),
    "office": (
        ("colleague_desk", "working at dual-monitor workstation"),
        ("team_lead", "reviewing schedule with coworker"),
        ("it_support", "checking cable rack and badge reader"),
        ("employee_walking", "carrying folder toward meeting room"),
        ("intern_pantry", "pouring coffee near pantry wall"),
    ),
    "corridor": (
        ("employee_commuting", "walking left-to-right holding laptop"),
        ("facilities_tech", "checking corridor wall panel"),
        ("visitor_escorted", "following host toward conference door"),
        ("colleague_pair", "brief quiet conversation beside noticeboard"),
    ),
    "street": (
        ("pedestrian_commuter", "walking briskly toward office gate"),
        ("cyclist", "passing along outer bike lane"),
        ("cafe_vendor", "opening storefront shutters"),
        ("crossing_pedestrian", "waiting at crosswalk signal"),
    ),
}


def assign_background_roles(
    scene_id: str,
    location_type: str,
    count: int,
    *,
    lead_ids: Sequence[str] = ("lead_a", "lead_b"),
    existing_wardrobes: Sequence[str] = (),
) -> Tuple[CharacterRosterEntry, ...]:
    """V2-1747 / V2-1749: Assign distinct duties, activities, and wardrobes."""
    loc_key = "office"
    for key in ROLE_DUTY_LIBRARY:
        if key in location_type.lower():
            loc_key = key
            break
    templates = ROLE_DUTY_LIBRARY[loc_key]
    used_wardrobes = set(existing_wardrobes)
    entries: List[CharacterRosterEntry] = []

    for idx, lid in enumerate(lead_ids):
        wardrobe = f"wardrobe_lead_{idx + 1}"
        used_wardrobes.add(wardrobe)
        entries.append(
            CharacterRosterEntry(
                character_id=lid,
                role_tier="lead",
                duty="narrative_lead",
                activity="primary_story_action",
                wardrobe_id=wardrobe,
                pose_signature=f"pose_lead_{idx + 1}",
                appearance_tag=f"lead_look_{idx + 1}",
                is_required=True,
            )
        )

    for i in range(max(0, count)):
        duty, activity = templates[i % len(templates)]
        cid = f"bg_{scene_id}_{i + 1:02d}"
        wardrobe = f"wardrobe_{loc_key}_{i + 1:02d}"
        while wardrobe in used_wardrobes:
            wardrobe = f"{wardrobe}_alt"
        used_wardrobes.add(wardrobe)
        role_tier = "functional" if i < 2 else ("background" if i % 3 != 0 else "passerby")
        entries.append(
            CharacterRosterEntry(
                character_id=cid,
                role_tier=role_tier,
                duty=duty,
                activity=activity,
                wardrobe_id=wardrobe,
                pose_signature=f"pose_{duty}_{i + 1:02d}",
                appearance_tag=f"look_{loc_key}_{i + 1:02d}",
                silhouette_group=f"sil_{(i % 4) + 1}",
                is_required=(role_tier == "functional"),
            )
        )
    return tuple(entries)


def build_roster_plan(
    scene_id: str,
    entries: Sequence[CharacterRosterEntry],
    shots: Sequence[Tuple[str, str]],
) -> SceneRosterPlan:
    """V2-1748 / V2-1749: Map scene roster onto shot-level visibility & motion paths."""
    lead_ids = [e.character_id for e in entries if e.role_tier == "lead"]
    non_leads = [e.character_id for e in entries if e.role_tier != "lead"]

    slices: List[ShotPopulationSlice] = []
    appearance: Dict[str, List[str]] = {e.character_id: [] for e in entries}

    for shot_idx, (shot_id, framing) in enumerate(shots):
        f = framing.lower()
        if f in ("establishing", "wide"):
            visible = list(lead_ids) + list(non_leads)
        elif f == "medium":
            keep = max(2, len(non_leads) // 2) if non_leads else 0
            rotated = non_leads[shot_idx % max(1, len(non_leads)) :] + non_leads[: shot_idx % max(1, len(non_leads))]
            visible = list(lead_ids) + rotated[:keep]
        elif f == "close_up":
            visible = list(lead_ids[:1]) + non_leads[:1]
        else:
            visible = list(lead_ids[:1])

        visible_unique = tuple(dict.fromkeys(visible))
        motion_paths = {
            cid: f"path_{shot_id}_{cid}_{'foreground' if cid in lead_ids else 'background'}"
            for cid in visible_unique
        }
        for cid in visible_unique:
            appearance[cid].append(shot_id)
        slices.append(
            ShotPopulationSlice(
                shot_id=shot_id,
                framing=f,
                visible_character_ids=visible_unique,
                motion_paths=motion_paths,
            )
        )

    return SceneRosterPlan(
        scene_id=scene_id,
        entries=tuple(entries),
        shot_slices=tuple(slices),
        appearance_log={cid: tuple(sids) for cid, sids in appearance.items()},
    )


def detect_character_repetition(entries: Sequence[CharacterRosterEntry]) -> Dict[str, object]:
    """V2-1750: Flag duplicate wardrobes, poses, looks, or aimless background entries."""
    wardrobe_counts = Counter(e.wardrobe_id for e in entries)
    pose_counts = Counter(e.pose_signature for e in entries)
    look_counts = Counter(e.appearance_tag for e in entries)

    dup_wardrobes = sorted(k for k, v in wardrobe_counts.items() if v > 1)
    dup_poses = sorted(k for k, v in pose_counts.items() if v > 1)
    dup_looks = sorted(k for k, v in look_counts.items() if v > 1)
    aimless = sorted(
        e.character_id
        for e in entries
        if e.role_tier in ("background", "passerby") and not e.activity.strip()
    )

    issues: List[str] = []
    if dup_wardrobes:
        issues.append(f"duplicate_wardrobes:{','.join(dup_wardrobes)}")
    if dup_poses:
        issues.append(f"duplicate_poses:{','.join(dup_poses)}")
    if dup_looks:
        issues.append(f"duplicate_looks:{','.join(dup_looks)}")
    if aimless:
        issues.append(f"aimless_background:{','.join(aimless)}")

    return {
        "passed": len(issues) == 0,
        "issues": tuple(issues),
        "duplicate_wardrobes": tuple(dup_wardrobes),
        "duplicate_poses": tuple(dup_poses),
        "duplicate_looks": tuple(dup_looks),
        "aimless_background_ids": tuple(aimless),
    }


def plan_crowd_strategy(
    pipeline_mode: str,
    crowd_count: int,
    *,
    fallback_budget: Optional[int] = None,
    required_roles: Sequence[str] = ("lead", "functional"),
) -> Dict[str, object]:
    """V2-1751 / V2-1752: 2D/2.5D/3D crowd strategy without AI video or silent drops."""
    mode = pipeline_mode.strip().lower()
    _assert_no_ai_video(mode)
    if mode not in ("2d", "2.5d", "3d"):
        raise ValueError(f"pipeline_mode must be 2d, 2.5d, or 3d; got '{pipeline_mode}'")

    techniques = {
        "2d": ("layered_cutout_cycles", "silhouette_stagger_sheets", "depth_sorted_parallax"),
        "2.5d": ("billboard_cards_in_3d_camera", "parallax_plates", "offset_walk_cycles"),
        "3d": ("instanced_low_poly_rigs", "lod_distant_agents", "offset_animation_curves"),
    }[mode]

    degraded = False
    active_count = crowd_count
    fallback_notes = ""
    if fallback_budget is not None and crowd_count > fallback_budget:
        if fallback_budget < len(required_roles):
            raise ValueError(
                "Complexity fallback cannot silently delete required roles: "
                f"budget={fallback_budget} < required_roles={len(required_roles)}"
            )
        degraded = True
        active_count = fallback_budget
        fallback_notes = (
            f"Reduced non-essential farground instances from {crowd_count} to {active_count} "
            f"using silhouette grouping; preserved required roles={list(required_roles)}."
        )

    return {
        "pipeline_mode": mode,
        "ai_video_generation": POLICY_AI_VIDEO,
        "techniques": techniques,
        "requested_count": crowd_count,
        "planned_count": active_count,
        "degraded": degraded,
        "preserved_required_roles": tuple(required_roles),
        "silent_drop_forbidden": True,
        "fallback_notes": fallback_notes,
    }


@dataclass(frozen=True)
class EnvironmentDepthPlan:
    scene_id: str
    foreground: Tuple[str, ...]
    midground: Tuple[str, ...]
    background: Tuple[str, ...]
    farground: Tuple[str, ...]
    left_extension: str
    right_extension: str
    corridor_extension: str
    adjacent_space: str
    camera_angles: Tuple[str, ...]
    asset_requirements: Tuple[str, ...]
    dcc_strategy: str
    bible_consistency: Dict[str, str]
    dressing_items: Tuple[str, ...] = ()
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        _assert_no_ai_video(self.dcc_strategy)


SPACE_TEMPLATES: Dict[str, Dict[str, object]] = {
    "office": {
        "foreground": ("desk_edge_monitor", "coffee_mug_silhouette"),
        "midground": ("open_plan_workstations", "employee_aisle"),
        "background": ("glass_meeting_rooms", "security_noticeboard"),
        "farground": ("window_curtain_wall", "city_skyline_blocks"),
        "left_extension": "collaborative_whiteboard_zone",
        "right_extension": "pantry_and_printer_alcove",
        "corridor_extension": "central_circulation_spine",
        "adjacent_space": "elevator_lobby_through_glass",
        "dressing_items": ("ergonomic_chairs", "dual_monitors", "badge_readers", "potted_plants", "safety_signage"),
        "dcc_strategy": "2.5d_parallax_with_blender_layout_proxy",
    },
    "lobby": {
        "foreground": ("entry_door_frame", "security_bollard"),
        "midground": ("badge_turnstiles", "reception_counter"),
        "background": ("elevator_bank", "digital_directory_wall"),
        "farground": ("atrium_staircase", "exterior_plaza_light"),
        "left_extension": "waiting_lounge_seating",
        "right_extension": "parcel_dropoff_and_cafe_kiosk",
        "corridor_extension": "security_gate_passage",
        "adjacent_space": "outdoor_forecourt_visible_through_glass",
        "dressing_items": ("turnstiles", "signage_totem", "planters", "queue_stanchions", "reception_monitor"),
        "dcc_strategy": "blender_scene_graph_with_multi_angle_plates",
    },
    "corridor": {
        "foreground": ("doorframe_trim", "ceiling_light_baffle"),
        "midground": ("walking_path_floor_tiles", "wall_panels"),
        "background": ("meeting_room_doors", "fire_exit_sign"),
        "farground": ("end_window_daylight", "stairwell_glass"),
        "left_extension": "branching_office_doorways",
        "right_extension": "acoustic_noticeboard_wall",
        "corridor_extension": "continuous_perspective_vanishing_line",
        "adjacent_space": "breakout_area_at_far_end",
        "dressing_items": ("floor_tactile_strips", "wall_sconces", "room_plaques", "security_camera_prop"),
        "dcc_strategy": "2d_layered_perspective_tiles",
    },
    "street": {
        "foreground": ("curbside_planter", "street_lamp_post"),
        "midground": ("sidewalk_commuter_lane", "office_entrance_canopy"),
        "background": ("adjacent_storefronts", "glass_office_facade"),
        "farground": ("distant_avenue_traffic", "high_rise_skyline"),
        "left_extension": "crosswalk_and_bus_stop",
        "right_extension": "cafe_terrace_and_bike_rack",
        "corridor_extension": "sidewalk_axis_parallel_to_facade",
        "adjacent_space": "building_lobby_through_entry_doors",
        "dressing_items": ("bollards", "street_signs", "trees", "benches", "bike_racks"),
        "dcc_strategy": "3d_dcc_blockout_plus_painted_sky_layers",
    },
}


def build_environment_plan(
    scene_id: str,
    template_name: str,
    *,
    time_of_day: str = "morning",
    weather: str = "clear",
    lighting_key: str = "cool_daylight_bounce",
    material_palette: str = "matte_concrete_warm_wood_brushed_steel",
    camera_angles: Sequence[str] = ("front_wide", "reverse_3q", "side_tracking"),
    overrides: Optional[Dict[str, object]] = None,
) -> EnvironmentDepthPlan:
    """V2-1756..1763 / V2-1765: Create layered, multi-angle environment plan with overrides."""
    key = template_name.strip().lower()
    if key not in SPACE_TEMPLATES:
        raise ValueError(f"Unknown template '{template_name}'; expected one of {sorted(SPACE_TEMPLATES)}")
    tpl = dict(SPACE_TEMPLATES[key])
    if overrides:
        tpl.update(overrides)

    dressing = tuple(str(x) for x in tpl["dressing_items"])  # type: ignore[index]
    asset_reqs = tuple(f"asset:{key}:{item}" for item in dressing)
    bible_consistency = {
        "time_of_day": str(tpl.get("time_of_day", time_of_day)),
        "weather": str(tpl.get("weather", weather)),
        "lighting_key": str(tpl.get("lighting_key", lighting_key)),
        "material_palette": str(tpl.get("material_palette", material_palette)),
        "space_template": key,
    }
    return EnvironmentDepthPlan(
        scene_id=scene_id,
        foreground=tuple(str(x) for x in tpl["foreground"]),  # type: ignore[index]
        midground=tuple(str(x) for x in tpl["midground"]),  # type: ignore[index]
        background=tuple(str(x) for x in tpl["background"]),  # type: ignore[index]
        farground=tuple(str(x) for x in tpl["farground"]),  # type: ignore[index]
        left_extension=str(tpl["left_extension"]),
        right_extension=str(tpl["right_extension"]),
        corridor_extension=str(tpl["corridor_extension"]),
        adjacent_space=str(tpl["adjacent_space"]),
        camera_angles=tuple(camera_angles),
        asset_requirements=asset_reqs,
        dcc_strategy=str(tpl["dcc_strategy"]),
        bible_consistency=bible_consistency,
        dressing_items=dressing,
    )


def plan_shot_purpose_mix(shot_framings: Sequence[str]) -> Dict[str, object]:
    """V2-1766 / V2-1767: Ensure establishing/environment context alongside close-ups."""
    counts = Counter(f.strip().lower() for f in shot_framings)
    total = len(shot_framings)
    has_context = (counts.get("establishing", 0) + counts.get("wide", 0) + counts.get("environment", 0)) >= 1
    close_ratio = counts.get("close_up", 0) / total if total else 0.0
    warnings: List[str] = []
    if total >= 3 and not has_context:
        warnings.append("missing_establishing_or_wide_context_shot")
    if total >= 3 and close_ratio > 0.6:
        warnings.append("excessive_close_up_ratio_hides_environment")

    return {
        "total_shots": total,
        "counts": dict(counts),
        "has_context_shot": has_context,
        "close_up_ratio": round(close_ratio, 3),
        "detail_balance": "protect_narrative_focus_with_lower_bg_contrast",
        "warnings": tuple(warnings),
        "passed": len(warnings) == 0,
    }


def audit_scene_composition(
    semantics: SceneSemanticAnalysis,
    roster_plan: SceneRosterPlan,
    env_plan: EnvironmentDepthPlan,
    shot_mix: Dict[str, object],
) -> Dict[str, object]:
    """V2-1757, V2-1759, V2-1769, V2-1771: Integrated offline composition & coverage audit."""
    rep_check = detect_character_repetition(roster_plan.entries)
    findings: List[str] = []

    non_lead_count = sum(1 for e in roster_plan.entries if e.role_tier != "lead")
    if semantics.expected_density in ("normal", "busy", "crowded") and not semantics.is_solo_justified:
        if non_lead_count < 2:
            findings.append("crowd_scene_collapsed_to_leads_only")
    if semantics.is_solo_justified and non_lead_count > 1:
        findings.append("solo_scene_overpopulated")

    if not rep_check["passed"]:
        findings.extend(rep_check["issues"])  # type: ignore[arg-type]

    for layer_name in ("foreground", "midground", "background", "farground"):
        if not getattr(env_plan, layer_name):
            findings.append(f"missing_depth_layer:{layer_name}")

    for ext_name in ("left_extension", "right_extension", "corridor_extension", "adjacent_space"):
        if not getattr(env_plan, ext_name).strip():
            findings.append(f"missing_spatial_extension:{ext_name}")

    if len(env_plan.camera_angles) < 2:
        findings.append("insufficient_multi_angle_references")

    if not shot_mix.get("passed", False):
        findings.extend(shot_mix.get("warnings", ()))

    return {
        "scene_id": semantics.scene_id,
        "ai_video_generation": POLICY_AI_VIDEO,
        "passed": len(findings) == 0,
        "non_lead_count": non_lead_count,
        "expected_density": semantics.expected_density,
        "findings": tuple(findings),
        "repetition_report": rep_check,
    }
