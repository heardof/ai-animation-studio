"""Voice Production four-module architecture (V2-1740):
Voice Design, Voice Production, Audio Editing, and Voice Sync.

Never fabricates TTS output or silently invokes external speech services.
Human recordings are always supported offline with SHA-256 verification and
registered through the Unified Asset Library.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .asset_library import UnifiedAssetLibrary
from .util import log_event, now, sha256_file

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".aac", ".m4a", ".flac", ".ogg", ".opus"}
VOICE_MODES = {"HUMAN_RECORDING", "CONFIGURED_TTS", "MIXED"}


class VoiceProductionError(ValueError):
    """Invalid voice production request."""


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS voice_profiles (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            character_name TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'zh-CN',
            accent TEXT NOT NULL DEFAULT '',
            style_tags_json TEXT NOT NULL DEFAULT '[]',
            mode TEXT NOT NULL DEFAULT 'HUMAN_RECORDING',
            auditions_json TEXT NOT NULL DEFAULT '[]',
            approved_audition TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','APPROVED','ARCHIVED')),
            license_notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS voice_clips (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            profile_id TEXT NOT NULL REFERENCES voice_profiles(id),
            shot_id TEXT,
            asset_id TEXT NOT NULL DEFAULT '',
            line_text TEXT NOT NULL,
            source_kind TEXT NOT NULL,
            path TEXT NOT NULL,
            sha256 TEXT NOT NULL,
            duration_ms INTEGER,
            start_frame INTEGER,
            end_frame INTEGER,
            pronunciation_json TEXT NOT NULL DEFAULT '{}',
            lip_sync_json TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)


class VoiceProductionSystem:
    """Implements Voice Design, Voice Production, Audio Editing, and Voice Sync."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    # Module 1: Voice Design
    def design_profile(
        self,
        project_id: str,
        character_name: str,
        *,
        language: str = "zh-CN",
        accent: str = "",
        style_tags=None,
        mode: str = "HUMAN_RECORDING",
        auditions=None,
        license_notes: str = "",
    ) -> dict:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise VoiceProductionError("Project not found")
        if not isinstance(character_name, str) or not character_name.strip():
            raise VoiceProductionError("character_name is required")
        m = str(mode or "HUMAN_RECORDING").strip().upper()
        if m not in VOICE_MODES:
            raise VoiceProductionError(f"Unsupported voice mode: {mode}")
        aud = list(auditions or [])
        pid = "vpf_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO voice_profiles
                (id,project_id,character_name,language,accent,style_tags_json,mode,
                 auditions_json,status,license_notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (pid, project_id, character_name.strip(), str(language or "zh-CN"), str(accent or ""),
                 json.dumps(list(style_tags or []), ensure_ascii=False), m,
                 json.dumps(aud, ensure_ascii=False), "DRAFT", str(license_notes or ""), ts, ts),
            )
        log_event(self.studio.db, "EXPERT", "user", "voice_profile_designed", "voice_profile", pid,
                  {"character_name": character_name.strip(), "audition_count": len(aud)})
        return self.get_profile(pid)

    def get_profile(self, profile_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM voice_profiles WHERE id=?", (profile_id,))
        if not row:
            raise VoiceProductionError(f"Voice profile not found: {profile_id}")
        item = dict(row)
        item["style_tags"] = json.loads(item.pop("style_tags_json") or "[]")
        item["auditions"] = json.loads(item.pop("auditions_json") or "[]")
        return item

    def approve_profile(self, profile_id: str, selected_audition: str, actor: str = "user") -> dict:
        profile = self.get_profile(profile_id)
        if not isinstance(selected_audition, str) or not selected_audition.strip():
            raise VoiceProductionError("selected_audition is required")
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE voice_profiles SET approved_audition=?,status='APPROVED',updated_at=? WHERE id=?",
                (selected_audition.strip(), now(), profile_id),
            )
        log_event(self.studio.db, "USER", actor, "voice_profile_approved", "voice_profile", profile_id,
                  {"character_name": profile["character_name"], "approved_audition": selected_audition.strip()})
        return self.get_profile(profile_id)

    # Module 2: Voice Production (offline human recording or verified external clip import)
    def import_clip(
        self,
        profile_id: str,
        audio_path: str | Path,
        line_text: str,
        *,
        shot_id: str | None = None,
        source_kind: str = "HUMAN_RECORDING",
        duration_ms: int | None = None,
        license_info: dict | None = None,
    ) -> dict:
        profile = self.get_profile(profile_id)
        if not isinstance(line_text, str) or not line_text.strip():
            raise VoiceProductionError("line_text is required")
        p = Path(audio_path).expanduser()
        if p.is_symlink():
            raise VoiceProductionError(f"Symlink audio file is not allowed: {p}")
        resolved = p.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(resolved)
        if resolved.suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS:
            raise VoiceProductionError(f"Unsupported audio format: {resolved.suffix}")
        project_root = (self.studio.root / self.studio.config["projects_dir"] / profile["project_id"]).resolve()
        if not resolved.is_relative_to(project_root):
            raise VoiceProductionError("Audio clip must reside inside project storage")
        digest = sha256_file(resolved)
        lib = UnifiedAssetLibrary(self.studio)
        asset = lib.register(
            profile["project_id"], "voice", f"{profile['character_name']}:{resolved.name}", resolved,
            shot_id=shot_id, status="REVIEWING",
            source_kind="HUMAN_RECORDING" if source_kind == "HUMAN_RECORDING" else "STUDIO_GENERATED",
            license_info=license_info or {"license_name": profile["license_notes"] or "project-owned"},
            notes=line_text.strip(),
        )
        cid = "vcl_" + uuid.uuid4().hex[:14]
        ts = now()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO voice_clips
                (id,project_id,profile_id,shot_id,asset_id,line_text,source_kind,path,sha256,
                 duration_ms,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (cid, profile["project_id"], profile_id, shot_id, asset["id"], line_text.strip(),
                 source_kind, str(resolved), digest, duration_ms, "PENDING_REVIEW", ts, ts),
            )
        log_event(self.studio.db, "EXPERT", "user", "voice_clip_imported", "voice_clip", cid,
                  {"asset_id": asset["id"], "sha256": digest})
        return self.get_clip(cid)

    # Module 3: Audio Editing (pronunciation overrides / editing metadata)
    def set_pronunciation(self, clip_id: str, dictionary: dict) -> dict:
        if not isinstance(dictionary, dict):
            raise VoiceProductionError("dictionary must be a JSON object")
        self.get_clip(clip_id)
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE voice_clips SET pronunciation_json=?,updated_at=? WHERE id=?",
                (json.dumps(dictionary, ensure_ascii=False, sort_keys=True), now(), clip_id),
            )
        return self.get_clip(clip_id)

    # Module 4: Voice Sync (frame range + lip-sync timecodes)
    def set_sync(self, clip_id: str, start_frame: int, end_frame: int, lip_sync_cues=None) -> dict:
        if (isinstance(start_frame, bool) or isinstance(end_frame, bool)
                or start_frame < 1 or end_frame < start_frame):
            raise VoiceProductionError("Invalid frame sync range")
        cues = list(lip_sync_cues or [])
        self.get_clip(clip_id)
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE voice_clips SET start_frame=?,end_frame=?,lip_sync_json=?,updated_at=? WHERE id=?",
                (int(start_frame), int(end_frame), json.dumps(cues, ensure_ascii=False), now(), clip_id),
            )
        return self.get_clip(clip_id)

    def get_clip(self, clip_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM voice_clips WHERE id=?", (clip_id,))
        if not row:
            raise VoiceProductionError(f"Voice clip not found: {clip_id}")
        item = dict(row)
        item["pronunciation"] = json.loads(item.pop("pronunciation_json") or "{}")
        item["lip_sync"] = json.loads(item.pop("lip_sync_json") or "[]")
        return item

    def list_clips(self, project_id: str, shot_id: str | None = None) -> list[dict]:
        sql = "SELECT * FROM voice_clips WHERE project_id=?"
        params = [project_id]
        if shot_id:
            sql += " AND shot_id=?"
            params.append(shot_id)
        sql += " ORDER BY start_frame, created_at"
        items = []
        for row in self.studio.db.rows(sql, params):
            d = dict(row)
            d["pronunciation"] = json.loads(d.pop("pronunciation_json") or "{}")
            d["lip_sync"] = json.loads(d.pop("lip_sync_json") or "[]")
            items.append(d)
        return items
