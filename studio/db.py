from __future__ import annotations
import json, sqlite3
from pathlib import Path
from contextlib import contextmanager

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS projects (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '', status TEXT NOT NULL,
 settings_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS experts (
 id TEXT PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
 instructions TEXT DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), expert_id TEXT REFERENCES experts(id),
 title TEXT NOT NULL, role TEXT NOT NULL, objective TEXT NOT NULL, status TEXT NOT NULL,
 priority TEXT NOT NULL DEFAULT 'NORMAL', input_json TEXT NOT NULL DEFAULT '{}', deliverable TEXT DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS assets (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), shot_id TEXT,
 kind TEXT NOT NULL, path TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
 status TEXT NOT NULL DEFAULT 'AI_DRAFT', locked INTEGER NOT NULL DEFAULT 0,
 sha256 TEXT, notes TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shots (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), title TEXT NOT NULL,
 sequence_no INTEGER NOT NULL, description TEXT DEFAULT '', fps INTEGER NOT NULL DEFAULT 24,
 frame_start INTEGER NOT NULL DEFAULT 1, frame_end INTEGER NOT NULL DEFAULT 1,
 status TEXT NOT NULL DEFAULT 'PLANNING', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS frames (
 id TEXT PRIMARY KEY, shot_id TEXT NOT NULL REFERENCES shots(id), frame_no INTEGER NOT NULL,
 path TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'AI_DRAFT',
 asset_id TEXT REFERENCES assets(id), created_at TEXT NOT NULL, UNIQUE(shot_id, frame_no)
);
CREATE TABLE IF NOT EXISTS frame_batches (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), shot_id TEXT NOT NULL REFERENCES shots(id),
 status TEXT NOT NULL, fps INTEGER NOT NULL, frame_start INTEGER NOT NULL, frame_end INTEGER NOT NULL,
 frame_count INTEGER NOT NULL, fingerprint TEXT NOT NULL, manifest_path TEXT NOT NULL,
 preview_path TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 previous_fps INTEGER, previous_frame_start INTEGER, previous_frame_end INTEGER
);
CREATE TABLE IF NOT EXISTS opentoonz_import_packages (
 id TEXT PRIMARY KEY,
 project_id TEXT NOT NULL REFERENCES projects(id),
 shot_id TEXT NOT NULL REFERENCES shots(id),
 batch_id TEXT NOT NULL REFERENCES frame_batches(id),
 scene_path TEXT NOT NULL,
 scene_sha256 TEXT NOT NULL,
 opentoonz_project_root TEXT NOT NULL,
 extras_dir TEXT NOT NULL,
 package_dir TEXT NOT NULL,
 manifest_path TEXT NOT NULL,
 manifest_sha256 TEXT NOT NULL,
 mapping_plan_sha256 TEXT NOT NULL,
 level_name TEXT NOT NULL,
 column_index INTEGER NOT NULL,
 start_row INTEGER NOT NULL,
 fps INTEGER NOT NULL,
 frame_count INTEGER NOT NULL,
 status TEXT NOT NULL,
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 imported_at TEXT NOT NULL DEFAULT '',
 detached_at TEXT NOT NULL DEFAULT '',
 archived_path TEXT NOT NULL DEFAULT '',
 script_path TEXT NOT NULL DEFAULT '',
 script_sha256 TEXT NOT NULL DEFAULT '',
 source_scene_backup_path TEXT NOT NULL DEFAULT '',
 source_scene_backup_sha256 TEXT NOT NULL DEFAULT '',
 output_scene_path TEXT NOT NULL DEFAULT '',
 output_scene_sha256 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, actor TEXT NOT NULL,
 action TEXT NOT NULL, entity_type TEXT DEFAULT '', entity_id TEXT DEFAULT '',
 details_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS asset_versions (
 id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id TEXT NOT NULL REFERENCES assets(id), version INTEGER NOT NULL,
 path TEXT NOT NULL, sha256 TEXT, change_reason TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(asset_id, version)
);
CREATE TABLE IF NOT EXISTS defects (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), shot_id TEXT,
 frame_no INTEGER, severity TEXT NOT NULL, category TEXT NOT NULL, description TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'OPEN', created_at TEXT NOT NULL
);
"""

class Database:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)
            # Additive migration for databases created before reversible batch metadata.
            existing_columns = {
                row["name"] for row in con.execute("PRAGMA table_info(frame_batches)").fetchall()
            }
            for column in ("previous_fps", "previous_frame_start", "previous_frame_end"):
                if column not in existing_columns:
                    con.execute(f"ALTER TABLE frame_batches ADD COLUMN {column} INTEGER")
            # Additive migration for workspaces created during earlier package previews.
            package_columns = {
                row["name"] for row in con.execute(
                    "PRAGMA table_info(opentoonz_import_packages)"
                ).fetchall()
            }
            if "mapping_plan_sha256" not in package_columns:
                con.execute(
                    "ALTER TABLE opentoonz_import_packages "
                    "ADD COLUMN mapping_plan_sha256 TEXT NOT NULL DEFAULT ''"
                )
            package_columns = {
                row["name"] for row in con.execute(
                    "PRAGMA table_info(opentoonz_import_packages)"
                ).fetchall()
            }
            package_script_migrations = {
                "script_path": "TEXT NOT NULL DEFAULT ''",
                "script_sha256": "TEXT NOT NULL DEFAULT ''",
                "source_scene_backup_path": "TEXT NOT NULL DEFAULT ''",
                "source_scene_backup_sha256": "TEXT NOT NULL DEFAULT ''",
                "output_scene_path": "TEXT NOT NULL DEFAULT ''",
                "output_scene_sha256": "TEXT NOT NULL DEFAULT ''",
            }
            for column, definition in package_script_migrations.items():
                if column not in package_columns:
                    con.execute(
                        f"ALTER TABLE opentoonz_import_packages ADD COLUMN {column} {definition}"
                    )

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.path, timeout=10.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA busy_timeout=10000")
        con.execute("PRAGMA foreign_keys=ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback(); raise
        finally:
            con.close()

    def rows(self, sql: str, params=()):
        with self.connect() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    def one(self, sql: str, params=()):
        rows = self.rows(sql, params)
        return rows[0] if rows else None
