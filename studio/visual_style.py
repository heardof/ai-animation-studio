"""Visual Style System (V2-1738): three-axis style, technique, and render recipe model."""
from __future__ import annotations

import json
import uuid

from .util import log_event, now

STATUSES = {"DRAFT", "APPROVED", "ARCHIVED"}


class VisualStyleError(ValueError):
    """Invalid Visual Style System request."""


def _json_obj(value, label: str) -> str:
    if value is None:
        return "{}"
    if not isinstance(value, dict):
        raise VisualStyleError(f"{label} must be a JSON object")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS visual_styles (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            name TEXT NOT NULL,
            style_json TEXT NOT NULL DEFAULT '{}',
            technique_json TEXT NOT NULL DEFAULT '{}',
            render_recipe_json TEXT NOT NULL DEFAULT '{}',
            legacy_reference_asset_id TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','APPROVED','ARCHIVED')),
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, name)
        );
        """)


def _hydrate(row) -> dict:
    item = dict(row)
    item["style"] = json.loads(item.pop("style_json") or "{}")
    item["technique"] = json.loads(item.pop("technique_json") or "{}")
    item["render_recipe"] = json.loads(item.pop("render_recipe_json") or "{}")
    return item


class VisualStyleSystem:
    """Manages three-dimensional visual style profiles (style / technique / render_recipe)."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def create(
        self,
        project_id: str,
        name: str,
        style: dict,
        technique: dict,
        render_recipe: dict,
        *,
        legacy_reference_asset_id: str = "",
        notes: str = "",
    ) -> dict:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise VisualStyleError("Project not found")
        if not isinstance(name, str) or not name.strip():
            raise VisualStyleError("name is required")
        sid = "vst_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO visual_styles
                (id,project_id,name,style_json,technique_json,render_recipe_json,
                 legacy_reference_asset_id,status,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (sid, project_id, name.strip(), _json_obj(style, "style"),
                 _json_obj(technique, "technique"), _json_obj(render_recipe, "render_recipe"),
                 str(legacy_reference_asset_id or ""), "DRAFT", str(notes or ""), ts, ts),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "visual_style_created", "visual_style", sid,
                  {"name": name.strip()})
        return self.get(sid)

    def get(self, style_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM visual_styles WHERE id=?", (style_id,))
        if not row:
            raise VisualStyleError(f"Visual style not found: {style_id}")
        return _hydrate(row)

    def list(self, project_id: str | None = None, status: str | None = None) -> list[dict]:
        clauses, params = [], []
        if project_id:
            clauses.append("project_id=?")
            params.append(project_id)
        if status:
            clauses.append("status=?")
            params.append(status.strip().upper())
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        return [_hydrate(r) for r in self.studio.db.rows(
            f"SELECT * FROM visual_styles {where} ORDER BY created_at DESC, name", params
        )]

    def approve(self, style_id: str, actor: str = "user") -> dict:
        self.get(style_id)
        with self.studio.db.connect() as con:
            con.execute("UPDATE visual_styles SET status='APPROVED',updated_at=? WHERE id=?", (now(), style_id))
        log_event(self.studio.db, "DIRECTOR", actor, "visual_style_approved", "visual_style", style_id, {})
        return self.get(style_id)

    def map_legacy_style_references(self, project_id: str) -> dict:
        """Map existing ``reference_assets`` with category='style' into three-axis profiles."""
        refs = self.studio.db.rows(
            "SELECT * FROM reference_assets WHERE project_id=? AND category='style'", (project_id,)
        )
        created = []
        for ref in refs:
            existing = self.studio.db.one(
                "SELECT id FROM visual_styles WHERE project_id=? AND legacy_reference_asset_id=?",
                (project_id, ref["id"]),
            )
            if existing:
                continue
            meta = json.loads(ref.get("metadata_json") or "{}")
            name = ref["name"]
            if self.studio.db.one("SELECT id FROM visual_styles WHERE project_id=? AND name=?", (project_id, name)):
                name = f"{name} ({ref['id'][-6:]})"
            item = self.create(
                project_id,
                name,
                style=meta.get("style") or {"legacy_reference_name": ref["name"], "tags": json.loads(ref.get("tags_json") or "[]")},
                technique=meta.get("technique") or {"medium": "unspecified_from_legacy_reference"},
                render_recipe=meta.get("render_recipe") or {"status": "REQUIRES_EXPLICIT_RECIPE"},
                legacy_reference_asset_id=ref["id"],
                notes=ref.get("description") or "",
            )
            created.append(item["id"])
        return {"mapped_count": len(created), "style_ids": created}
