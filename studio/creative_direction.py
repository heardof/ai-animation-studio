"""Deep Creative Direction (Chapter 30, V2-1832..V2-1851)."""
from __future__ import annotations

import json
import uuid

from .util import log_event, now

CREATIVE_MODES = ("DEEP_CREATIVE", "RAPID_PROTOTYPE_APPROVED")
REQUIRED_BIBLES = ("story", "world", "character", "scene", "visual", "cinematic", "sound")
MIN_DIRECTIONS = 3
MAX_DIRECTIONS = 5


class CreativeDirectionError(ValueError):
    """Invalid Deep Creative Direction request or gate violation."""


def _json_dumps(value, label: str, expected_type) -> str:
    if not isinstance(value, expected_type):
        raise CreativeDirectionError(f"{label} must be a {expected_type.__name__}")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS creative_briefs (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            mode TEXT NOT NULL DEFAULT 'DEEP_CREATIVE'
                CHECK(mode IN ('DEEP_CREATIVE','RAPID_PROTOTYPE_APPROVED')),
            title TEXT NOT NULL,
            core_intent TEXT NOT NULL DEFAULT '',
            selected_direction_id TEXT NOT NULL DEFAULT '',
            bibles_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'EXPLORING'
                CHECK(status IN ('EXPLORING','LOCKED_FOR_PRODUCTION','REVISION_REQUIRED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, title)
        );
        CREATE TABLE IF NOT EXISTS creative_directions (
            id TEXT PRIMARY KEY,
            brief_id TEXT NOT NULL REFERENCES creative_briefs(id),
            label TEXT NOT NULL,
            narrative_angle TEXT NOT NULL,
            visual_motif TEXT NOT NULL,
            tone_mood TEXT NOT NULL,
            production_route TEXT NOT NULL,
            risks_notes TEXT NOT NULL DEFAULT '',
            selected INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        """)


def _hydrate_brief(row) -> dict:
    item = dict(row)
    item["bibles"] = json.loads(item.pop("bibles_json") or "{}")
    return item


class DeepCreativeDirection:
    """Manages multi-direction exploration, 7 core Bibles, and anti-rush gates."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def _require_project(self, project_id: str) -> None:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise CreativeDirectionError(f"Project not found: {project_id}")

    def create_brief(self, project_id: str, title: str, *, core_intent: str = "", mode: str = "DEEP_CREATIVE") -> dict:
        self._require_project(project_id)
        if not str(title or "").strip():
            raise CreativeDirectionError("title is required")
        m = str(mode or "DEEP_CREATIVE").strip().upper()
        if m not in CREATIVE_MODES:
            raise CreativeDirectionError(f"Invalid mode: {mode}. Expected one of {CREATIVE_MODES}")
        bid = "crb_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO creative_briefs
                (id,project_id,mode,title,core_intent,selected_direction_id,bibles_json,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (bid, project_id, m, title.strip(), str(core_intent or ""), "", "{}", "EXPLORING", ts, ts),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "creative_brief_created",
                  "creative_brief", bid, {"title": title.strip(), "mode": m})
        return self.get_brief(bid)

    def get_brief(self, brief_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM creative_briefs WHERE id=?", (brief_id,))
        if not row:
            raise CreativeDirectionError(f"Creative brief not found: {brief_id}")
        item = _hydrate_brief(row)
        item["directions"] = self.list_directions(brief_id)
        return item

    def add_direction(self, brief_id: str, label: str, narrative_angle: str, visual_motif: str, tone_mood: str, production_route: str, *, risks_notes: str = "") -> dict:
        brief = self.get_brief(brief_id)
        if len(brief["directions"]) >= MAX_DIRECTIONS:
            raise CreativeDirectionError(f"Maximum of {MAX_DIRECTIONS} directions allowed per brief.")
        for field_name, val in (("label", label), ("narrative_angle", narrative_angle), ("visual_motif", visual_motif), ("tone_mood", tone_mood), ("production_route", production_route)):
            if not str(val or "").strip():
                raise CreativeDirectionError(f"{field_name} is required")
        sig = (narrative_angle.strip().lower(), visual_motif.strip().lower(), tone_mood.strip().lower())
        for existing in brief["directions"]:
            if sig == (existing["narrative_angle"].strip().lower(), existing["visual_motif"].strip().lower(), existing["tone_mood"].strip().lower()):
                raise CreativeDirectionError("New direction must be materially distinct in narrative angle, visual motif, or tone/mood.")
        did = "crd_" + uuid.uuid4().hex[:14]
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO creative_directions
                (id,brief_id,label,narrative_angle,visual_motif,tone_mood,production_route,risks_notes,selected,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (did, brief_id, label.strip(), narrative_angle.strip(), visual_motif.strip(), tone_mood.strip(), production_route.strip(), str(risks_notes or ""), 0, now()),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "creative_direction_added",
                  "creative_direction", did, {"brief_id": brief_id, "label": label.strip()})
        return dict(self.studio.db.one("SELECT * FROM creative_directions WHERE id=?", (did,)))

    def list_directions(self, brief_id: str) -> list[dict]:
        rows = self.studio.db.rows("SELECT * FROM creative_directions WHERE brief_id=? ORDER BY created_at, id", (brief_id,))
        return [{**dict(r), "selected": bool(r["selected"])} for r in rows]

    def update_bible(self, brief_id: str, bible_name: str, content: dict) -> dict:
        key = str(bible_name or "").strip().lower()
        if key not in REQUIRED_BIBLES:
            raise CreativeDirectionError(f"Unknown bible '{bible_name}'. Expected one of {REQUIRED_BIBLES}")
        if not isinstance(content, dict) or not content:
            raise CreativeDirectionError("Bible content must be a non-empty dict")
        brief = self.get_brief(brief_id)
        bibles = dict(brief["bibles"])
        bibles[key] = content
        with self.studio.db.connect() as con:
            con.execute("UPDATE creative_briefs SET bibles_json=?, updated_at=? WHERE id=?", (_json_dumps(bibles, "bibles", dict), now(), brief_id))
        log_event(self.studio.db, "DIRECTOR", "user", "creative_bible_updated", "creative_brief", brief_id, {"bible": key})
        return self.get_brief(brief_id)

    def select_direction(self, brief_id: str, direction_id: str, actor: str = "user") -> dict:
        brief = self.get_brief(brief_id)
        if not any(d["id"] == direction_id for d in brief["directions"]):
            raise CreativeDirectionError(f"Direction {direction_id} does not belong to brief {brief_id}")
        with self.studio.db.connect() as con:
            con.execute("UPDATE creative_directions SET selected=0 WHERE brief_id=?", (brief_id,))
            con.execute("UPDATE creative_directions SET selected=1 WHERE id=?", (direction_id,))
            con.execute("UPDATE creative_briefs SET selected_direction_id=?, updated_at=? WHERE id=?", (direction_id, now(), brief_id))
        log_event(self.studio.db, "DIRECTOR", actor, "creative_direction_selected", "creative_brief", brief_id, {"direction_id": direction_id})
        return self.get_brief(brief_id)

    def evaluate_anti_rush_gate(self, brief_id: str) -> dict:
        brief = self.get_brief(brief_id)
        blockers: list[str] = []
        dir_count = len(brief["directions"])
        if brief["mode"] == "DEEP_CREATIVE":
            if dir_count < MIN_DIRECTIONS:
                blockers.append(f"Only {dir_count} creative direction(s) recorded; DEEP_CREATIVE requires at least {MIN_DIRECTIONS}.")
            if not brief["selected_direction_id"]:
                blockers.append("No creative direction has been explicitly selected.")
            missing_bibles = [b for b in REQUIRED_BIBLES if b not in brief["bibles"]]
            if missing_bibles:
                blockers.append(f"Missing required creative Bible(s): {', '.join(missing_bibles)}.")
        elif dir_count < 1:
            blockers.append("At least 1 creative direction is required even in RAPID_PROTOTYPE_APPROVED mode.")
        return {
            "brief_id": brief_id, "mode": brief["mode"], "passed": not blockers,
            "direction_count": dir_count, "selected_direction_id": brief["selected_direction_id"],
            "missing_bibles": [b for b in REQUIRED_BIBLES if b not in brief["bibles"]], "blockers": blockers,
        }
