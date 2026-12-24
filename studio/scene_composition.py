"""Scene Composition Intelligence (Chapter 28, V2-1742..V2-1775).

Provides executable, auditable data contracts and anti-simplification checks
for scene population planning, spatial environment layouts, multi-angle anchor
consistency, and explicit solitude/low-density overrides.

Hard constraint: crowd/background production strategies use traditional 2D,
2.5D, or 3D DCC techniques only — never AI video generation.
"""
from __future__ import annotations

import json
import uuid
from collections import Counter

from .quality_pipeline import QualityPipeline
from .util import log_event, now

DENSITY_LEVELS = ("EMPTY", "QUIET", "SPARSE", "NORMAL", "BUSY", "CROWDED")
ROLE_TYPES = ("protagonist", "supporting", "functional", "background", "passerby", "crowd")
SHOT_FRAMINGS = ("EXTREME_WIDE", "ESTABLISHING", "WIDE", "MEDIUM", "CLOSE_UP", "EXTREME_CLOSE_UP")
DEPTH_LAYERS = ("foreground", "midground", "background", "far_background")
TRADITIONAL_STRATEGIES = {
    "2D": ("layered_hand_drawn_characters", "silhouette_groups", "looping_background_cycles", "low_detail_background_actors"),
    "2.5D": ("parallax_character_cards", "layered_billboard_groups", "looping_background_cycles"),
    "3D": ("instanced_background_characters", "blender_geometry_nodes_crowd", "rigged_low_detail_extras"),
}

_SOLITUDE_KEYWORDS = (
    "solo", "alone", "empty", "abandoned", "locked", "closed", "late night",
    "late_night", "midnight", "after hours", "after_hours", "weekend",
    "独处", "单人", "空场", "空无一人", "深夜", "凌晨", "闭馆", "封闭", "下班后", "无人",
)
_BUSY_KEYWORDS = (
    "morning commute", "commute", "rush hour", "workday morning", "morning",
    "office", "lobby", "elevator", "entrance", "gate", "street", "market", "station",
    "上班", "通勤", "早高峰", "工作日早晨", "大堂", "门禁", "电梯", "办公", "走廊", "街道", "集市", "车站",
)
_FRAMING_VISIBILITY = {
    "EXTREME_WIDE": (0.85, 1.00),
    "ESTABLISHING": (0.65, 1.00),
    "WIDE": (0.50, 0.90),
    "MEDIUM": (0.15, 0.45),
    "CLOSE_UP": (0.00, 0.15),
    "EXTREME_CLOSE_UP": (0.00, 0.05),
}

_DENSITY_BASE_RANGES = {
    "EMPTY": (0, 1),
    "QUIET": (1, 3),
    "SPARSE": (3, 7),
    "NORMAL": (6, 14),
    "BUSY": (12, 28),
    "CROWDED": (25, 60),
}

ENVIRONMENT_TEMPLATES: dict[str, dict] = {
    "office": {
        "boundaries": ["north_window_wall", "south_corridor_wall", "east_meeting_glass", "west_service_wall"],
        "entrances": ["main_corridor_door", "fire_exit"],
        "paths": ["central_aisle", "workstation_rows", "meeting_room_access"],
        "layers": {
            "foreground": ["desk_edge", "monitor_frame", "office_chair_back"],
            "midground": ["open_workstations", "seated_and_walking_colleagues", "badge_readers"],
            "background": ["glass_meeting_rooms", "printers_and_cabinets", "wall_signage"],
            "far_background": ["exterior_window_cityline", "sky_light"],
        },
        "left_extension": "adjacent_workstation_bay",
        "right_extension": "pantry_and_elevator_corridor_access",
        "adjacent_spaces": ["corridor", "meeting_room", "lobby"],
        "default_functional_roles": ["it_support", "team_lead", "reception_runner"],
        "default_activities": ["working_at_desk", "carrying_laptop", "discussing_at_board", "checking_in"],
    },
    "lobby": {
        "boundaries": ["glass_facade", "security_turnstile_line", "elevator_bank_wall", "side_gallery_wall"],
        "entrances": ["street_main_entrance", "turnstile_gate", "elevator_doors"],
        "paths": ["entrance_to_turnstile", "turnstile_to_elevator_hall", "reception_side_lane"],
        "layers": {
            "foreground": ["glass_door_frame", "welcome_stand", "passing_commuters"],
            "midground": ["security_turnstiles", "reception_desk", "queuing_employees"],
            "background": ["elevator_bank", "company_logo_wall", "directory_screen"],
            "far_background": ["street_sidewalk_and_traffic_through_glass"],
        },
        "left_extension": "security_desk_and_visitor_waiting_area",
        "right_extension": "cafe_kiosk_and_access_gates",
        "adjacent_spaces": ["street", "corridor", "elevator_hall"],
        "default_functional_roles": ["security_guard", "receptionist"],
        "default_activities": ["badging_in", "waiting_for_elevator", "greeting_visitor", "walking_through"],
    },
    "corridor": {
        "boundaries": ["left_office_partitions", "right_glass_rooms", "ceiling_lights", "far_elevator_hall"],
        "entrances": ["elevator_hall_entry", "office_zone_doors"],
        "paths": ["primary_walkway"],
        "layers": {
            "foreground": ["door_frame", "passing_shoulder"],
            "midground": ["walking_colleagues", "badge_panel", "notice_board"],
            "background": ["glass_office_interiors", "water_cooler", "exit_sign"],
            "far_background": ["lit_window_at_corridor_end"],
        },
        "left_extension": "office_partition_doors",
        "right_extension": "glass_meeting_rooms",
        "adjacent_spaces": ["lobby", "office"],
        "default_functional_roles": ["facility_staff"],
        "default_activities": ["walking_to_desk", "carrying_documents", "brief_hallway_chat"],
    },
    "street": {
        "boundaries": ["building_facades_left", "building_facades_right", "road_curb", "distant_intersection"],
        "entrances": ["office_building_entry", "subway_exit", "crosswalk"],
        "paths": ["sidewalk_flow", "crosswalk_lane", "road_traffic_lane"],
        "layers": {
            "foreground": ["street_tree", "lamp_post", "passing_pedestrian"],
            "midground": ["sidewalk_commuters", "shopfronts", "bus_stop"],
            "background": ["office_tower_facade", "road_and_vehicles", "traffic_lights"],
            "far_background": ["distant_skyline", "morning_haze"],
        },
        "left_extension": "retail_shopfronts_and_bus_stop",
        "right_extension": "office_plaza_and_greenbelt",
        "adjacent_spaces": ["lobby", "subway_exit"],
        "default_functional_roles": ["traffic_warden", "delivery_rider"],
        "default_activities": ["commuting", "waiting_at_crosswalk", "entering_building"],
    },
    "solo_office": {
        "boundaries": ["desk_wall", "window_wall", "closed_door_wall", "bookshelf_wall"],
        "entrances": ["single_office_door"],
        "paths": ["door_to_desk"],
        "layers": {
            "foreground": ["desk_lamp", "keyboard_corner"],
            "midground": ["primary_character_workstation", "chair"],
            "background": ["bookshelf", "wall_clock", "closed_door"],
            "far_background": ["quiet_night_window_view"],
        },
        "left_extension": "bookshelf_and_filing_cabinet",
        "right_extension": "window_and_curtain_wall",
        "adjacent_spaces": ["corridor"],
        "default_functional_roles": [],
        "default_activities": ["focused_solo_work"],
    },
}


class SceneCompositionError(ValueError):
    """Invalid Scene Composition Intelligence request or contract violation."""


def _json_dumps(value, label: str, expected_type=None) -> str:
    if expected_type is not None and not isinstance(value, expected_type):
        raise SceneCompositionError(f"{label} must be a {expected_type.__name__}")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS scene_contexts (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            scene_code TEXT NOT NULL,
            location_type TEXT NOT NULL,
            purpose TEXT NOT NULL DEFAULT '',
            time_of_day TEXT NOT NULL DEFAULT 'day',
            weather_lighting TEXT NOT NULL DEFAULT '',
            event_summary TEXT NOT NULL DEFAULT '',
            capacity INTEGER NOT NULL DEFAULT 20,
            solitude_required INTEGER NOT NULL DEFAULT 0,
            traffic_flow_json TEXT NOT NULL DEFAULT '[]',
            activities_json TEXT NOT NULL DEFAULT '[]',
            narrative_focus TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, scene_code)
        );
        CREATE TABLE IF NOT EXISTS population_plans (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            scene_context_id TEXT NOT NULL REFERENCES scene_contexts(id),
            shot_id TEXT NOT NULL DEFAULT '',
            shot_framing TEXT NOT NULL DEFAULT 'WIDE',
            density_level TEXT NOT NULL CHECK(density_level IN ('EMPTY','QUIET','SPARSE','NORMAL','BUSY','CROWDED')),
            recommended_min INTEGER NOT NULL,
            recommended_max INTEGER NOT NULL,
            role_breakdown_json TEXT NOT NULL DEFAULT '{}',
            roster_json TEXT NOT NULL DEFAULT '[]',
            production_medium TEXT NOT NULL DEFAULT '2D',
            crowd_strategies_json TEXT NOT NULL DEFAULT '[]',
            rationale TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS environment_layouts (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            scene_context_id TEXT NOT NULL REFERENCES scene_contexts(id),
            template_name TEXT NOT NULL DEFAULT 'custom',
            boundaries_json TEXT NOT NULL DEFAULT '[]',
            entrances_json TEXT NOT NULL DEFAULT '[]',
            paths_json TEXT NOT NULL DEFAULT '[]',
            layers_json TEXT NOT NULL DEFAULT '{}',
            left_extension TEXT NOT NULL DEFAULT '',
            right_extension TEXT NOT NULL DEFAULT '',
            adjacent_spaces_json TEXT NOT NULL DEFAULT '[]',
            spatial_anchors_json TEXT NOT NULL DEFAULT '{}',
            asset_refs_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS composition_overrides (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            scene_context_id TEXT NOT NULL REFERENCES scene_contexts(id),
            shot_id TEXT NOT NULL DEFAULT '',
            override_type TEXT NOT NULL,
            reason TEXT NOT NULL,
            approved_by TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'APPROVED' CHECK(status IN ('PROPOSED','APPROVED','REVOKED')),
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS scene_composition_reports (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            scene_context_id TEXT NOT NULL REFERENCES scene_contexts(id),
            shot_id TEXT NOT NULL DEFAULT '',
            passed INTEGER NOT NULL,
            expected_json TEXT NOT NULL DEFAULT '{}',
            actual_json TEXT NOT NULL DEFAULT '{}',
            findings_json TEXT NOT NULL DEFAULT '[]',
            rework_suggestions_json TEXT NOT NULL DEFAULT '[]',
            capability_note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        """)


def analyze_scene_context(spec: dict, shot_framing: str = "WIDE") -> dict:
    """Deterministically analyze scene semantics into density level and visible count range.

    Honors explicit solitude/late-night/empty requirements so solo scenes are never
    artificially inflated with crowds.
    """
    framing = str(shot_framing or "WIDE").strip().upper()
    if framing not in SHOT_FRAMINGS:
        raise SceneCompositionError(f"Unsupported shot_framing: {shot_framing}")
    capacity = int(spec.get("capacity", 20))
    if capacity < 0:
        raise SceneCompositionError("capacity must be >= 0")

    combined = " ".join(str(spec.get(k, "")) for k in (
        "location_type", "purpose", "time_of_day", "event_summary", "narrative_focus"
    )).lower()
    solitude = bool(spec.get("solitude_required", False)) or any(k in combined for k in _SOLITUDE_KEYWORDS)

    if solitude:
        density = "EMPTY" if capacity <= 1 and ("empty" in combined or "无人" in combined or "空场" in combined) else "QUIET"
        rationale = "Solitude/low-density signal detected; system preserves quiet or empty composition."
    elif any(k in combined for k in _BUSY_KEYWORDS):
        if any(k in combined for k in ("rush hour", "早高峰", "station", "车站", "market", "集市")) and capacity >= 30:
            density = "CROWDED"
        elif capacity >= 15:
            density = "BUSY"
        else:
            density = "NORMAL"
        rationale = "Active workplace/commute/public scene requires realistic background population."
    elif capacity <= 4:
        density = "SPARSE"
        rationale = "Small capacity interior defaults to sparse occupancy."
    else:
        density = "NORMAL"
        rationale = "Standard populated scene based on venue capacity."

    base_min, base_max = _DENSITY_BASE_RANGES[density]
    vis_low, vis_high = _FRAMING_VISIBILITY[framing]
    if solitude:
        rec_min, rec_max = (0, 1) if density == "EMPTY" else (1, 2)
    else:
        raw_min = min(base_min, capacity)
        raw_max = min(base_max, max(capacity, raw_min))
        rec_min = max(0, int(round(raw_min * vis_low)))
        rec_max = max(rec_min, int(round(raw_max * vis_high)))
        if density in ("NORMAL", "BUSY", "CROWDED") and framing in ("EXTREME_WIDE", "ESTABLISHING", "WIDE"):
            rec_min = max(rec_min, min(4, max(2, capacity // 4)))

    return {
        "density_level": density,
        "shot_framing": framing,
        "recommended_min": rec_min,
        "recommended_max": rec_max,
        "solitude_detected": solitude,
        "rationale": rationale,
    }


def detect_duplicate_characters(roster: list[dict]) -> list[dict]:
    """Flag duplicate visual signatures, cloned protagonist copies, or repeated outfit+pose pairs."""
    findings: list[dict] = []
    if not roster:
        return findings
    protagonist_templates = {
        (str(c.get("appearance_id", "")).strip(), str(c.get("outfit", "")).strip())
        for c in roster
        if str(c.get("role_type", "")).lower() == "protagonist" and (c.get("appearance_id") or c.get("outfit"))
    }
    seen_combo: Counter[tuple[str, str, str]] = Counter()
    for idx, ch in enumerate(roster):
        role = str(ch.get("role_type", "background")).lower()
        app_id = str(ch.get("appearance_id", "")).strip()
        outfit = str(ch.get("outfit", "")).strip()
        pose = str(ch.get("pose", "")).strip()
        if role != "protagonist" and (app_id, outfit) in protagonist_templates and (app_id or outfit):
            findings.append({
                "tier": "VISUAL",
                "severity": "MAJOR",
                "category": "PROTAGONIST_CLONE_AS_BACKGROUND",
                "message": f"Character #{idx} ({ch.get('name', 'unnamed')}) reuses protagonist appearance/outfit.",
                "evidence": {"character": ch.get("name", f"idx_{idx}"), "appearance_id": app_id, "outfit": outfit},
            })
        if app_id or outfit or pose:
            seen_combo[(app_id, outfit, pose)] += 1
    for (app_id, outfit, pose), count in seen_combo.items():
        if count >= 2 and (app_id or (outfit and pose)):
            findings.append({
                "tier": "VISUAL",
                "severity": "MAJOR" if count >= 3 else "MINOR",
                "category": "DUPLICATE_BACKGROUND_CHARACTER",
                "message": f"{count} characters share identical appearance/outfit/pose signature.",
                "evidence": {"appearance_id": app_id, "outfit": outfit, "pose": pose, "count": count},
            })
    return findings


def _hydrate_row(row, json_fields: dict[str, str]) -> dict:
    item = dict(row)
    for col, out_key in json_fields.items():
        raw = item.pop(col, None)
        item[out_key] = json.loads(raw) if raw else ([] if out_key.endswith("s") else {})
    return item


class SceneCompositionSystem:
    """Manages SceneContextSpec, PopulationPlan, EnvironmentLayout, overrides, and audits."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def _require_project(self, project_id: str) -> None:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise SceneCompositionError(f"Project not found: {project_id}")

    def create_context(
        self,
        project_id: str,
        scene_code: str,
        location_type: str,
        *,
        purpose: str = "",
        time_of_day: str = "day",
        weather_lighting: str = "",
        event_summary: str = "",
        capacity: int = 20,
        solitude_required: bool = False,
        traffic_flow: list[str] | None = None,
        activities: list[str] | None = None,
        narrative_focus: str = "",
    ) -> dict:
        self._require_project(project_id)
        if not str(scene_code).strip() or not str(location_type).strip():
            raise SceneCompositionError("scene_code and location_type are required")
        cid = "scx_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO scene_contexts
                (id,project_id,scene_code,location_type,purpose,time_of_day,weather_lighting,
                 event_summary,capacity,solitude_required,traffic_flow_json,activities_json,
                 narrative_focus,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    cid, project_id, scene_code.strip(), location_type.strip(),
                    str(purpose or ""), str(time_of_day or "day"), str(weather_lighting or ""),
                    str(event_summary or ""), int(capacity), 1 if solitude_required else 0,
                    _json_dumps(traffic_flow or [], "traffic_flow", list),
                    _json_dumps(activities or [], "activities", list),
                    str(narrative_focus or ""), ts, ts,
                ),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "scene_context_created", "scene_context", cid,
                  {"scene_code": scene_code.strip(), "location_type": location_type.strip()})
        return self.get_context(cid)

    def get_context(self, scene_context_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM scene_contexts WHERE id=?", (scene_context_id,))
        if not row:
            raise SceneCompositionError(f"Scene context not found: {scene_context_id}")
        item = _hydrate_row(row, {"traffic_flow_json": "traffic_flow", "activities_json": "activities"})
        item["solitude_required"] = bool(item["solitude_required"])
        return item

    def create_population_plan(
        self,
        scene_context_id: str,
        *,
        shot_id: str = "",
        shot_framing: str = "WIDE",
        production_medium: str = "2D",
        roster: list[dict] | None = None,
        density_override: str | None = None,
        notes: str = "",
    ) -> dict:
        ctx = self.get_context(scene_context_id)
        medium = str(production_medium or "2D").strip().upper()
        if medium not in TRADITIONAL_STRATEGIES:
            raise SceneCompositionError(f"production_medium must be one of {sorted(TRADITIONAL_STRATEGIES)}")
        analysis = analyze_scene_context(ctx, shot_framing=shot_framing)
        density = str(density_override).strip().upper() if density_override else analysis["density_level"]
        if density not in DENSITY_LEVELS:
            raise SceneCompositionError(f"density_level must be one of {DENSITY_LEVELS}")

        roster_list = list(roster or [])
        role_counts = dict(Counter(str(c.get("role_type", "background")).lower() for c in roster_list))
        for role in role_counts:
            if role not in ROLE_TYPES:
                raise SceneCompositionError(f"Unsupported role_type: {role}")

        pid = "ppl_" + uuid.uuid4().hex[:14]
        rationale = f"{analysis['rationale']} {notes}".strip()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO population_plans
                (id,project_id,scene_context_id,shot_id,shot_framing,density_level,
                 recommended_min,recommended_max,role_breakdown_json,roster_json,
                 production_medium,crowd_strategies_json,rationale,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    pid, ctx["project_id"], scene_context_id, str(shot_id or ""),
                    analysis["shot_framing"], density,
                    analysis["recommended_min"], analysis["recommended_max"],
                    _json_dumps(role_counts, "role_breakdown", dict),
                    _json_dumps(roster_list, "roster", list),
                    medium,
                    _json_dumps(list(TRADITIONAL_STRATEGIES[medium]), "crowd_strategies", list),
                    rationale, now(),
                ),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "population_plan_created", "population_plan", pid,
                  {"density_level": density, "shot_framing": analysis["shot_framing"]})
        return self.get_population_plan(pid)

    def get_population_plan(self, plan_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM population_plans WHERE id=?", (plan_id,))
        if not row:
            raise SceneCompositionError(f"Population plan not found: {plan_id}")
        return _hydrate_row(row, {
            "role_breakdown_json": "role_breakdown",
            "roster_json": "roster",
            "crowd_strategies_json": "crowd_strategies",
        })

    def create_environment_layout(
        self,
        scene_context_id: str,
        *,
        template_name: str | None = None,
        boundaries: list[str] | None = None,
        entrances: list[str] | None = None,
        paths: list[str] | None = None,
        layers: dict | None = None,
        left_extension: str = "",
        right_extension: str = "",
        adjacent_spaces: list[str] | None = None,
        spatial_anchors: dict | None = None,
        asset_refs: list[str] | None = None,
    ) -> dict:
        ctx = self.get_context(scene_context_id)
        tpl_key = str(template_name or "").strip().lower()
        tpl = ENVIRONMENT_TEMPLATES.get(tpl_key, {})
        if tpl_key and tpl_key not in ENVIRONMENT_TEMPLATES:
            raise SceneCompositionError(f"Unknown environment template: {template_name}")

        lid = "env_" + uuid.uuid4().hex[:14]
        ts = now()
        merged_layers = layers if layers is not None else tpl.get("layers", {})
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO environment_layouts
                (id,project_id,scene_context_id,template_name,boundaries_json,entrances_json,
                 paths_json,layers_json,left_extension,right_extension,adjacent_spaces_json,
                 spatial_anchors_json,asset_refs_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    lid, ctx["project_id"], scene_context_id, tpl_key or "custom",
                    _json_dumps(boundaries if boundaries is not None else tpl.get("boundaries", []), "boundaries", list),
                    _json_dumps(entrances if entrances is not None else tpl.get("entrances", []), "entrances", list),
                    _json_dumps(paths if paths is not None else tpl.get("paths", []), "paths", list),
                    _json_dumps(merged_layers, "layers", dict),
                    left_extension or str(tpl.get("left_extension", "")),
                    right_extension or str(tpl.get("right_extension", "")),
                    _json_dumps(adjacent_spaces if adjacent_spaces is not None else tpl.get("adjacent_spaces", []), "adjacent_spaces", list),
                    _json_dumps(spatial_anchors or {}, "spatial_anchors", dict),
                    _json_dumps(asset_refs or [], "asset_refs", list),
                    ts, ts,
                ),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "environment_layout_created", "environment_layout", lid,
                  {"template": tpl_key or "custom"})
        return self.get_environment_layout(lid)

    def get_environment_layout(self, layout_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM environment_layouts WHERE id=?", (layout_id,))
        if not row:
            raise SceneCompositionError(f"Environment layout not found: {layout_id}")
        return _hydrate_row(row, {
            "boundaries_json": "boundaries",
            "entrances_json": "entrances",
            "paths_json": "paths",
            "layers_json": "layers",
            "adjacent_spaces_json": "adjacent_spaces",
            "spatial_anchors_json": "spatial_anchors",
            "asset_refs_json": "asset_refs",
        })

    def record_override(
        self,
        scene_context_id: str,
        override_type: str,
        reason: str,
        approved_by: str,
        *,
        shot_id: str = "",
    ) -> dict:
        ctx = self.get_context(scene_context_id)
        if not str(reason).strip() or not str(approved_by).strip():
            raise SceneCompositionError("reason and approved_by are required for CompositionOverride")
        oid = "cov_" + uuid.uuid4().hex[:14]
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO composition_overrides
                (id,project_id,scene_context_id,shot_id,override_type,reason,approved_by,status,created_at)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (oid, ctx["project_id"], scene_context_id, str(shot_id or ""),
                 str(override_type).strip().upper(), reason.strip(), approved_by.strip(), "APPROVED", now()),
            )
        log_event(self.studio.db, "DIRECTOR", approved_by.strip(), "composition_override_approved",
                  "composition_override", oid, {"override_type": override_type, "shot_id": shot_id})
        row = self.studio.db.one("SELECT * FROM composition_overrides WHERE id=?", (oid,))
        return dict(row)

    def _has_approved_override(self, scene_context_id: str, shot_id: str = "") -> bool:
        row = self.studio.db.one(
            """SELECT id FROM composition_overrides
               WHERE scene_context_id=? AND status='APPROVED' AND (shot_id='' OR shot_id=?)""",
            (scene_context_id, shot_id),
        )
        return row is not None

    def audit_composition(
        self,
        scene_context_id: str,
        population_plan_id: str,
        environment_layout_id: str,
        actual_roster: list[dict],
        *,
        shot_id: str = "",
        reference_layout_id: str | None = None,
        push_to_quality_pipeline: bool = False,
    ) -> dict:
        """Audit actual shot population and spatial coverage against plans and anti-simplification rules."""
        ctx = self.get_context(scene_context_id)
        plan = self.get_population_plan(population_plan_id)
        layout = self.get_environment_layout(environment_layout_id)
        override_active = self._has_approved_override(scene_context_id, shot_id)

        findings: list[dict] = []
        rework: list[str] = []
        actual_count = len(actual_roster)
        rec_min, rec_max = plan["recommended_min"], plan["recommended_max"]
        density = plan["density_level"]
        framing = plan["shot_framing"]

        # 1. Anti-simplification check (do not collapse busy/normal scenes into protagonist + 1 passerby).
        if not override_active and not ctx["solitude_required"]:
            if actual_count < rec_min:
                findings.append({
                    "tier": "ARTISTIC",
                    "severity": "MAJOR",
                    "category": "UNDER_POPULATED_SCENE",
                    "message": (
                        f"Actual visible count ({actual_count}) is below recommended minimum ({rec_min}) "
                        f"for {density} {framing} scene without an approved CompositionOverride."
                    ),
                    "evidence": {"actual_count": actual_count, "recommended_min": rec_min, "density_level": density},
                })
                rework.append("Add distinct background/functional characters with scene-appropriate activities.")
        elif ctx["solitude_required"] and actual_count > max(rec_max, 2):
            findings.append({
                "tier": "ARTISTIC",
                "severity": "MINOR",
                "category": "OVER_POPULATED_SOLO_SCENE",
                "message": f"Solo/quiet scene has {actual_count} characters, exceeding expected quiet range ({rec_min}-{rec_max}).",
                "evidence": {"actual_count": actual_count, "recommended_max": rec_max},
            })
            rework.append("Remove unrequested extra characters to preserve narrative solitude.")

        # 2. Duplicate/clone character check.
        dup_findings = detect_duplicate_characters(actual_roster)
        if dup_findings:
            findings.extend(dup_findings)
            rework.append("Diversify background character appearance, outfit, and pose signatures.")

        # 3. Environment spatial depth and lateral extension check (for wide/establishing shots).
        layers = layout.get("layers") or {}
        if framing in ("EXTREME_WIDE", "ESTABLISHING", "WIDE"):
            missing_layers = [k for k in ("foreground", "midground", "background") if not layers.get(k)]
            if missing_layers:
                findings.append({
                    "tier": "TECHNICAL",
                    "severity": "MAJOR",
                    "category": "MISSING_ENVIRONMENT_LAYERS",
                    "message": f"Layout is missing required depth layers: {', '.join(missing_layers)}.",
                    "evidence": {"missing_layers": missing_layers},
                })
                rework.append(f"Populate missing depth layers: {', '.join(missing_layers)}.")
            if not layout.get("left_extension") or not layout.get("right_extension"):
                findings.append({
                    "tier": "VISUAL",
                    "severity": "MAJOR",
                    "category": "MISSING_LATERAL_EXTENSION",
                    "message": "Wide/establishing shot layout lacks left or right environmental extension.",
                    "evidence": {
                        "left_extension": layout.get("left_extension", ""),
                        "right_extension": layout.get("right_extension", ""),
                    },
                })
                rework.append("Extend left/right environment boundaries and adjacent spaces.")

        # 4. Cross-shot spatial anchor consistency check.
        if reference_layout_id:
            ref_layout = self.get_environment_layout(reference_layout_id)
            ref_anchors = ref_layout.get("spatial_anchors") or {}
            cur_anchors = layout.get("spatial_anchors") or {}
            conflicts = {
                k: {"reference": ref_anchors[k], "current": cur_anchors[k]}
                for k in set(ref_anchors) & set(cur_anchors)
                if ref_anchors[k] != cur_anchors[k]
            }
            if conflicts:
                findings.append({
                    "tier": "VISUAL",
                    "severity": "MAJOR",
                    "category": "SPATIAL_ANCHOR_CONFLICT",
                    "message": f"Spatial anchors conflict across angles: {', '.join(sorted(conflicts))}.",
                    "evidence": conflicts,
                })
                rework.append("Align architectural anchors and prop placement with reference layout.")

        passed = not any(f["severity"] in ("CRITICAL", "MAJOR") for f in findings)
        rid = "scr_" + uuid.uuid4().hex[:14]
        expected = {
            "density_level": density,
            "shot_framing": framing,
            "recommended_min": rec_min,
            "recommended_max": rec_max,
            "override_active": override_active,
        }
        actual = {
            "actual_count": actual_count,
            "role_breakdown": dict(Counter(str(c.get("role_type", "background")).lower() for c in actual_roster)),
            "layers_present": sorted(k for k, v in layers.items() if v),
        }
        cap_note = "Rule-based structural audit only; artistic credibility still requires human/director review."

        qp_ids: list[str] = []
        if push_to_quality_pipeline and findings:
            qp = QualityPipeline(self.studio)
            for f in findings:
                item = qp.create_finding(
                    ctx["project_id"],
                    f["tier"],
                    f["category"],
                    f["severity"],
                    f["message"],
                    shot_id=(shot_id or plan["shot_id"] or None),
                    detector="scene_composition_audit",
                    evidence=f["evidence"],
                )
                qp_ids.append(item["id"])

        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO scene_composition_reports
                (id,project_id,scene_context_id,shot_id,passed,expected_json,actual_json,
                 findings_json,rework_suggestions_json,capability_note,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rid, ctx["project_id"], scene_context_id, str(shot_id or plan["shot_id"]),
                    1 if passed else 0,
                    _json_dumps(expected, "expected", dict),
                    _json_dumps(actual, "actual", dict),
                    _json_dumps(findings, "findings", list),
                    _json_dumps(rework, "rework_suggestions", list),
                    cap_note, now(),
                ),
            )
        log_event(self.studio.db, "QUALITY", "scene_composition", "composition_audit_completed",
                  "scene_composition_report", rid, {"passed": passed, "finding_count": len(findings)})
        return {
            "id": rid,
            "passed": passed,
            "expected": expected,
            "actual": actual,
            "findings": findings,
            "rework_suggestions": rework,
            "quality_pipeline_finding_ids": qp_ids,
            "capability_note": cap_note,
        }
