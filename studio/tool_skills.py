"""Professional Tool Ecosystem & Advanced Tool Skill Manifests (Chapter 29).

Provides versioned ToolSkillManifest records and ToolCapabilityCatalog queries
with evidence-gated L0-L4 skill levels and cross-tool exchange metadata.

Hard constraint: AI video generation tools/providers are strictly prohibited.
Real-time 3D/game engines (Three.js, Babylon.js, Godot, etc.) are classified
as controlled traditional frame rendering, NOT AI video generation.
"""
from __future__ import annotations

import json
import uuid

from .util import log_event, now

SKILL_LEVELS = ("L0", "L1", "L2", "L3", "L4")
_LEVEL_ORDER = {lvl: idx for idx, lvl in enumerate(SKILL_LEVELS)}

CATEGORIES = (
    "2D_DRAWING",
    "2D_ANIMATION",
    "3D_DCC",
    "REALTIME_3D",
    "COMPOSITING",
    "EDITING_DELIVERY",
    "AUDIO_POST",
)

EXCHANGE_FORMATS = (
    "OpenUSD",
    "glTF",
    "GLB",
    "FBX",
    "Alembic",
    "OpenEXR",
    "OpenColorIO/ACES",
    "OpenTimelineIO",
    "ORA",
    "PNG",
    "WAV",
    "MP4",
)

_PROHIBITED_AI_VIDEO_TOKENS = (
    "text_to_video",
    "text-to-video",
    "image_to_video",
    "image-to-video",
    "video_to_video",
    "video-to-video",
    "ai_video",
    "ai-video",
    "sora",
    "runway",
    "kling",
    "veo",
    "pika",
    "luma",
    "minimax_video",
    "hailuo",
)

DEFAULT_TOOL_CATALOG: tuple[dict, ...] = (
    {"tool_id": "krita", "display_name": "Krita", "category": "2D_DRAWING", "default_level": "L2", "automation_mode": "CLI_EXPORT_AND_ORA", "exchange_formats": ["ORA", "PNG"], "notes": "Verified Krita 5.3.5 ORA top-to-bottom stack order (Sketch -> Ink -> Color) and CLI export."},
    {"tool_id": "blender", "display_name": "Blender", "category": "3D_DCC", "default_level": "L2", "automation_mode": "HEADLESS_PYTHON_AND_CLI", "exchange_formats": ["OpenUSD", "glTF", "GLB", "FBX", "Alembic", "OpenEXR", "PNG"], "notes": "Verified Blender 5.3.1 read-only inspect and isolated working-copy headless frame rendering."},
    {"tool_id": "ffmpeg", "display_name": "FFmpeg / ffprobe", "category": "EDITING_DELIVERY", "default_level": "L3", "automation_mode": "CLI", "exchange_formats": ["PNG", "WAV", "MP4", "OpenEXR"], "notes": "Verified FFmpeg 9.1 / ffprobe 9.1 frame-sequence + audio compositing and stream validation."},
    {"tool_id": "opentoonz", "display_name": "OpenToonz", "category": "2D_ANIMATION", "default_level": "L1", "automation_mode": "PACKAGE_STAGING_AND_READONLY_TNZ", "exchange_formats": ["PNG"], "notes": "Planned/partial; native TNZ write and GUI acceptance require local installation."},
    {"tool_id": "threejs", "display_name": "Three.js", "category": "REALTIME_3D", "default_level": "L0", "automation_mode": "PLANNED_FRAME_CAPTURE", "exchange_formats": ["glTF", "GLB", "PNG"], "notes": "Procedural/real-time 3D frame rendering (traditional graphics pipeline, NOT AI video generation)."},
    {"tool_id": "babylonjs", "display_name": "Babylon.js", "category": "REALTIME_3D", "default_level": "L0", "automation_mode": "PLANNED_FRAME_CAPTURE", "exchange_formats": ["glTF", "GLB", "PNG"], "notes": "Real-time 3D WebGL/WebGPU frame rendering candidate."},
    {"tool_id": "godot", "display_name": "Godot", "category": "REALTIME_3D", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["glTF", "GLB", "PNG", "WAV"], "notes": "Open-source engine candidate for controlled frame rendering."},
    {"tool_id": "houdini", "display_name": "Houdini", "category": "3D_DCC", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["OpenUSD", "Alembic", "OpenEXR", "FBX"], "notes": "Procedural FX/DCC candidate; license required."},
    {"tool_id": "davinci_resolve", "display_name": "DaVinci Resolve / Fusion", "category": "COMPOSITING", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["OpenEXR", "OpenTimelineIO", "OpenColorIO/ACES", "MP4", "WAV"], "notes": "Compositing, color grading, and editorial candidate."},
    {"tool_id": "natron", "display_name": "Natron", "category": "COMPOSITING", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["OpenEXR", "PNG"], "notes": "Open-source node-based compositor candidate."},
    {"tool_id": "reaper", "display_name": "REAPER", "category": "AUDIO_POST", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["WAV"], "notes": "Multi-track audio editing and mixing candidate."},
    {"tool_id": "audacity", "display_name": "Audacity", "category": "AUDIO_POST", "default_level": "L0", "automation_mode": "PLANNED", "exchange_formats": ["WAV"], "notes": "Open-source audio cleanup and editing candidate."},
)


class ToolSkillError(ValueError):
    """Invalid ToolCapabilityCatalog or ToolSkillManifest request."""


def _assert_not_ai_video(tool_id: str, display_name: str = "", notes: str = "") -> None:
    combined = f"{tool_id} {display_name} {notes}".lower()
    for token in _PROHIBITED_AI_VIDEO_TOKENS:
        if token in combined:
            raise ToolSkillError(
                f"AI video generation tool/token '{token}' is strictly prohibited by project policy."
            )


def _json_dumps(value, label: str, expected_type) -> str:
    if not isinstance(value, expected_type):
        raise ToolSkillError(f"{label} must be a {expected_type.__name__}")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS tool_skill_manifests (
            id TEXT PRIMARY KEY,
            tool_id TEXT NOT NULL,
            display_name TEXT NOT NULL,
            category TEXT NOT NULL,
            tool_version TEXT NOT NULL DEFAULT 'unspecified',
            skill_level TEXT NOT NULL CHECK(skill_level IN ('L0','L1','L2','L3','L4')),
            automation_mode TEXT NOT NULL DEFAULT 'PLANNED',
            docs_url TEXT NOT NULL DEFAULT '',
            exchange_formats_json TEXT NOT NULL DEFAULT '[]',
            recipes_json TEXT NOT NULL DEFAULT '[]',
            benchmark_project_ref TEXT NOT NULL DEFAULT '',
            evidence_json TEXT NOT NULL DEFAULT '{}',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(tool_id, tool_version)
        );
        """)


def _hydrate(row) -> dict:
    item = dict(row)
    item["exchange_formats"] = json.loads(item.pop("exchange_formats_json") or "[]")
    item["recipes"] = json.loads(item.pop("recipes_json") or "[]")
    item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
    return item


class ToolCapabilityCatalog:
    """Manages versioned ToolSkillManifest entries with L0-L4 evidence gates."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def register_manifest(
        self,
        tool_id: str,
        display_name: str,
        category: str,
        *,
        tool_version: str = "unspecified",
        skill_level: str = "L0",
        automation_mode: str = "PLANNED",
        docs_url: str = "",
        exchange_formats: list[str] | None = None,
        recipes: list[dict] | None = None,
        benchmark_project_ref: str = "",
        evidence: dict | None = None,
        notes: str = "",
    ) -> dict:
        tid = str(tool_id or "").strip().lower()
        if not tid or not str(display_name or "").strip():
            raise ToolSkillError("tool_id and display_name are required")
        _assert_not_ai_video(tid, display_name, notes)

        cat = str(category or "").strip().upper()
        if cat not in CATEGORIES:
            raise ToolSkillError(f"Invalid category: {category}. Expected one of {CATEGORIES}")

        lvl = str(skill_level or "L0").strip().upper()
        if lvl not in _LEVEL_ORDER:
            raise ToolSkillError(f"Invalid skill_level: {skill_level}. Expected one of {SKILL_LEVELS}")

        ev = evidence if evidence is not None else {}
        if not isinstance(ev, dict):
            raise ToolSkillError("evidence must be a dict")
        if _LEVEL_ORDER[lvl] >= _LEVEL_ORDER["L3"]:
            if not str(benchmark_project_ref or "").strip() or not ev.get("render_or_integration_test"):
                raise ToolSkillError(
                    f"Skill level {lvl} requires both benchmark_project_ref and "
                    "evidence['render_or_integration_test'] verification."
                )

        formats = list(exchange_formats or [])
        bad_formats = [f for f in formats if f not in EXCHANGE_FORMATS]
        if bad_formats:
            raise ToolSkillError(f"Unsupported exchange_formats: {bad_formats}")

        mid = "tsm_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO tool_skill_manifests
                (id,tool_id,display_name,category,tool_version,skill_level,automation_mode,
                 docs_url,exchange_formats_json,recipes_json,benchmark_project_ref,
                 evidence_json,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    mid, tid, display_name.strip(), cat, str(tool_version or "unspecified").strip(),
                    lvl, str(automation_mode or "PLANNED").strip(), str(docs_url or "").strip(),
                    _json_dumps(formats, "exchange_formats", list),
                    _json_dumps(list(recipes or []), "recipes", list),
                    str(benchmark_project_ref or "").strip(),
                    _json_dumps(ev, "evidence", dict),
                    str(notes or ""),
                    ts, ts,
                ),
            )
        log_event(self.studio.db, "TOOL", "catalog", "tool_skill_manifest_registered",
                  "tool_skill_manifest", mid, {"tool_id": tid, "tool_version": tool_version, "skill_level": lvl})
        return self.get_manifest(mid)

    def get_manifest(self, manifest_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM tool_skill_manifests WHERE id=?", (manifest_id,))
        if not row:
            raise ToolSkillError(f"Tool skill manifest not found: {manifest_id}")
        return _hydrate(row)

    def list_manifests(self, *, category: str | None = None, min_level: str | None = None, exchange_format: str | None = None) -> list[dict]:
        clauses, params = [], []
        if category:
            clauses.append("category=?")
            params.append(category.strip().upper())
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        items = [_hydrate(r) for r in self.studio.db.rows(
            f"SELECT * FROM tool_skill_manifests {where} ORDER BY tool_id, tool_version", params
        )]
        if min_level:
            ml = min_level.strip().upper()
            if ml not in _LEVEL_ORDER:
                raise ToolSkillError(f"Invalid min_level: {min_level}")
            items = [i for i in items if _LEVEL_ORDER[i["skill_level"]] >= _LEVEL_ORDER[ml]]
        if exchange_format:
            items = [i for i in items if exchange_format in i["exchange_formats"]]
        return items

    def promote_level(self, manifest_id: str, target_level: str, *, benchmark_project_ref: str = "", evidence: dict | None = None, actor: str = "user") -> dict:
        current = self.get_manifest(manifest_id)
        tgt = str(target_level or "").strip().upper()
        if tgt not in _LEVEL_ORDER:
            raise ToolSkillError(f"Invalid target_level: {target_level}")
        if _LEVEL_ORDER[tgt] < _LEVEL_ORDER[current["skill_level"]]:
            raise ToolSkillError(f"Cannot downgrade skill level from {current['skill_level']} to {tgt} via promote_level.")
        merged_bench = str(benchmark_project_ref or current["benchmark_project_ref"]).strip()
        merged_ev = dict(current["evidence"])
        if evidence:
            if not isinstance(evidence, dict):
                raise ToolSkillError("evidence must be a dict")
            merged_ev.update(evidence)
        if _LEVEL_ORDER[tgt] >= _LEVEL_ORDER["L3"]:
            if not merged_bench or not merged_ev.get("render_or_integration_test"):
                raise ToolSkillError(f"Promoting to {tgt} requires benchmark_project_ref and evidence['render_or_integration_test'].")
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE tool_skill_manifests SET skill_level=?, benchmark_project_ref=?, evidence_json=?, updated_at=? WHERE id=?",
                (tgt, merged_bench, _json_dumps(merged_ev, "evidence", dict), now(), manifest_id),
            )
        log_event(self.studio.db, "TOOL", actor, "tool_skill_level_promoted",
                  "tool_skill_manifest", manifest_id, {"from": current["skill_level"], "to": tgt})
        return self.get_manifest(manifest_id)

    def seed_default_catalog(self) -> dict:
        """Idempotently register default Chapter 29 candidate tools at baseline unverified levels."""
        created: list[str] = []
        for entry in DEFAULT_TOOL_CATALOG:
            if self.studio.db.one("SELECT id FROM tool_skill_manifests WHERE tool_id=? AND tool_version='catalog-baseline'", (entry["tool_id"],)):
                continue
            lvl = "L2" if _LEVEL_ORDER[entry["default_level"]] >= _LEVEL_ORDER["L3"] else entry["default_level"]
            item = self.register_manifest(
                entry["tool_id"], entry["display_name"], entry["category"],
                tool_version="catalog-baseline", skill_level=lvl,
                automation_mode=entry["automation_mode"], exchange_formats=list(entry["exchange_formats"]),
                notes=entry["notes"],
            )
            created.append(item["id"])
        return {"seeded_count": len(created), "manifest_ids": created}
