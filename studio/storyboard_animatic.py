"""Minimal Multi-Shot Storyboard & Animatic Pipeline (V2.0 Ch 27.5 #8).

Provides structured shot breakdown, storyboard panel records, timing/duration
calculations, basic animatic cut-list/FFmpeg-ready EDL export, and cross-shot
sequence continuity metadata without replacing existing frame-level tools.
"""
from __future__ import annotations

import uuid

from .util import log_event, now

PANEL_STATUSES = ("DRAFT", "REVIEWING", "APPROVED", "REVISION_REQUIRED")


class StoryboardError(ValueError):
    """Invalid Storyboard or Animatic operation."""


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS storyboards (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            title TEXT NOT NULL,
            fps INTEGER NOT NULL DEFAULT 24 CHECK(fps > 0),
            aspect_ratio TEXT NOT NULL DEFAULT '16:9',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(project_id, title)
        );
        CREATE TABLE IF NOT EXISTS storyboard_panels (
            id TEXT PRIMARY KEY,
            storyboard_id TEXT NOT NULL REFERENCES storyboards(id),
            order_index INTEGER NOT NULL,
            shot_id TEXT NOT NULL DEFAULT '',
            scene_code TEXT NOT NULL DEFAULT '',
            framing TEXT NOT NULL DEFAULT 'MEDIUM',
            camera_move TEXT NOT NULL DEFAULT 'STATIC',
            duration_frames INTEGER NOT NULL CHECK(duration_frames > 0),
            action_summary TEXT NOT NULL DEFAULT '',
            dialogue_line TEXT NOT NULL DEFAULT '',
            audio_cue TEXT NOT NULL DEFAULT '',
            image_path TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'DRAFT'
                CHECK(status IN ('DRAFT','REVIEWING','APPROVED','REVISION_REQUIRED')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)


class StoryboardAnimaticSystem:
    """Manages multi-shot storyboards, panel ordering, and animatic cut plans."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def create_storyboard(
        self,
        project_id: str,
        title: str,
        *,
        fps: int = 24,
        aspect_ratio: str = "16:9",
        notes: str = "",
    ) -> dict:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise StoryboardError(f"Project not found: {project_id}")
        if not str(title or "").strip():
            raise StoryboardError("title is required")
        if int(fps) <= 0:
            raise StoryboardError("fps must be > 0")
        sid = "stb_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO storyboards
                (id,project_id,title,fps,aspect_ratio,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)""",
                (sid, project_id, title.strip(), int(fps), str(aspect_ratio or "16:9"), str(notes or ""), ts, ts),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "storyboard_created", "storyboard", sid,
                  {"title": title.strip(), "fps": int(fps)})
        return self.get_storyboard(sid)

    def get_storyboard(self, storyboard_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM storyboards WHERE id=?", (storyboard_id,))
        if not row:
            raise StoryboardError(f"Storyboard not found: {storyboard_id}")
        item = dict(row)
        panels = [dict(r) for r in self.studio.db.rows(
            "SELECT * FROM storyboard_panels WHERE storyboard_id=? ORDER BY order_index, id",
            (storyboard_id,),
        )]
        item["panels"] = panels
        item["total_frames"] = sum(p["duration_frames"] for p in panels)
        item["total_duration_seconds"] = round(item["total_frames"] / item["fps"], 3)
        return item

    def add_panel(
        self,
        storyboard_id: str,
        duration_frames: int,
        action_summary: str,
        *,
        order_index: int | None = None,
        shot_id: str = "",
        scene_code: str = "",
        framing: str = "MEDIUM",
        camera_move: str = "STATIC",
        dialogue_line: str = "",
        audio_cue: str = "",
        image_path: str = "",
    ) -> dict:
        sb = self.get_storyboard(storyboard_id)
        if int(duration_frames) <= 0:
            raise StoryboardError("duration_frames must be > 0")
        idx = int(order_index) if order_index is not None else (
            max((p["order_index"] for p in sb["panels"]), default=0) + 1
        )
        pid = "sbp_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO storyboard_panels
                (id,storyboard_id,order_index,shot_id,scene_code,framing,camera_move,
                 duration_frames,action_summary,dialogue_line,audio_cue,image_path,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    pid, storyboard_id, idx, str(shot_id or ""), str(scene_code or ""),
                    str(framing or "MEDIUM").upper(), str(camera_move or "STATIC").upper(),
                    int(duration_frames), str(action_summary or ""), str(dialogue_line or ""),
                    str(audio_cue or ""), str(image_path or ""), "DRAFT", ts, ts,
                ),
            )
        log_event(self.studio.db, "DIRECTOR", "user", "storyboard_panel_added",
                  "storyboard_panel", pid, {"storyboard_id": storyboard_id, "order_index": idx})
        return dict(self.studio.db.one("SELECT * FROM storyboard_panels WHERE id=?", (pid,)))

    def set_panel_status(self, panel_id: str, status: str) -> dict:
        st = str(status or "").strip().upper()
        if st not in PANEL_STATUSES:
            raise StoryboardError(f"Invalid panel status: {status}")
        if not self.studio.db.one("SELECT id FROM storyboard_panels WHERE id=?", (panel_id,)):
            raise StoryboardError(f"Panel not found: {panel_id}")
        with self.studio.db.connect() as con:
            con.execute("UPDATE storyboard_panels SET status=?, updated_at=? WHERE id=?", (st, now(), panel_id))
        return dict(self.studio.db.one("SELECT * FROM storyboard_panels WHERE id=?", (panel_id,)))

    def build_animatic_cut_plan(self, storyboard_id: str) -> dict:
        """Produce a deterministic multi-shot timeline cut plan (timecodes + FFmpeg concat metadata)."""
        sb = self.get_storyboard(storyboard_id)
        if not sb["panels"]:
            raise StoryboardError("Cannot build animatic cut plan from an empty storyboard.")
        cursor = 0
        fps = sb["fps"]
        cuts = []
        missing_images = []
        for p in sb["panels"]:
            start_f = cursor
            end_f = cursor + p["duration_frames"]
            cursor = end_f
            if not p["image_path"]:
                missing_images.append(p["id"])
            cuts.append({
                "panel_id": p["id"],
                "order_index": p["order_index"],
                "shot_id": p["shot_id"],
                "scene_code": p["scene_code"],
                "framing": p["framing"],
                "camera_move": p["camera_move"],
                "start_frame": start_f,
                "end_frame": end_f,
                "duration_frames": p["duration_frames"],
                "start_seconds": round(start_f / fps, 3),
                "duration_seconds": round(p["duration_frames"] / fps, 3),
                "image_path": p["image_path"],
                "dialogue_line": p["dialogue_line"],
                "audio_cue": p["audio_cue"],
                "status": p["status"],
            })
        return {
            "storyboard_id": storyboard_id,
            "title": sb["title"],
            "fps": fps,
            "aspect_ratio": sb["aspect_ratio"],
            "panel_count": len(cuts),
            "total_frames": cursor,
            "total_duration_seconds": round(cursor / fps, 3),
            "ready_for_ffmpeg_animatic": len(missing_images) == 0,
            "missing_image_panel_ids": missing_images,
            "cuts": cuts,
        }
