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
 archived_path TEXT NOT NULL DEFAULT ''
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
CREATE TABLE IF NOT EXISTS inbetween_jobs (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
 shot_id TEXT NOT NULL REFERENCES shots(id),
 start_frame INTEGER NOT NULL, end_frame INTEGER NOT NULL,
 source_start_path TEXT NOT NULL, source_start_sha256 TEXT NOT NULL,
 source_end_path TEXT NOT NULL, source_end_sha256 TEXT NOT NULL,
 output_dir TEXT NOT NULL, prompt TEXT NOT NULL,
 status TEXT NOT NULL, total_frames INTEGER NOT NULL,
 completed_frames INTEGER NOT NULL DEFAULT 0,
 provider TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
 cancel_requested INTEGER NOT NULL DEFAULT 0,
 last_error TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 started_at TEXT NOT NULL DEFAULT '', completed_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS inbetween_job_frames (
 job_id TEXT NOT NULL REFERENCES inbetween_jobs(id) ON DELETE CASCADE,
 frame_no INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING',
 attempts INTEGER NOT NULL DEFAULT 0, output_path TEXT NOT NULL DEFAULT '',
 output_sha256 TEXT NOT NULL DEFAULT '', metadata_path TEXT NOT NULL DEFAULT '',
 error TEXT NOT NULL DEFAULT '', review_note TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 PRIMARY KEY(job_id, frame_no)
);
CREATE INDEX IF NOT EXISTS idx_inbetween_jobs_project
 ON inbetween_jobs(project_id, created_at);
CREATE INDEX IF NOT EXISTS idx_inbetween_frames_status
 ON inbetween_job_frames(job_id, status, frame_no);
CREATE TABLE IF NOT EXISTS reference_assets (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
 category TEXT NOT NULL CHECK(category IN ('character','scene','prop','style')),
 name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
 tags_json TEXT NOT NULL DEFAULT '[]', metadata_json TEXT NOT NULL DEFAULT '{}',
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','APPROVED','ARCHIVED')),
 locked INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1,
 source_path TEXT NOT NULL, stored_path TEXT NOT NULL, sha256 TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reference_assets_project_category
 ON reference_assets(project_id, category, status);
CREATE INDEX IF NOT EXISTS idx_reference_assets_hash
 ON reference_assets(project_id, category, sha256);
CREATE UNIQUE INDEX IF NOT EXISTS uq_reference_assets_active_hash
 ON reference_assets(project_id, category, sha256) WHERE status!='ARCHIVED';
CREATE TABLE IF NOT EXISTS reference_asset_versions (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 asset_id TEXT NOT NULL REFERENCES reference_assets(id),
 version INTEGER NOT NULL, stored_path TEXT NOT NULL, sha256 TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, change_reason TEXT NOT NULL, created_at TEXT NOT NULL,
 UNIQUE(asset_id, version)
);
CREATE TRIGGER IF NOT EXISTS reference_asset_versions_no_update
 BEFORE UPDATE ON reference_asset_versions
 BEGIN SELECT RAISE(ABORT, 'reference asset version history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS reference_asset_versions_no_delete
 BEFORE DELETE ON reference_asset_versions
 BEGIN SELECT RAISE(ABORT, 'reference asset version history is append-only'); END;

CREATE TABLE IF NOT EXISTS shot_reference_assets (
 id TEXT PRIMARY KEY,
 shot_id TEXT NOT NULL REFERENCES shots(id) ON DELETE CASCADE,
 project_id TEXT NOT NULL REFERENCES projects(id),
 reference_asset_id TEXT NOT NULL REFERENCES reference_assets(id),
 category TEXT NOT NULL CHECK(category IN ('character','scene','prop','style')),
 usage TEXT NOT NULL CHECK(usage IN ('identity','environment','prop','visual_style')),
 is_primary INTEGER NOT NULL DEFAULT 0 CHECK(is_primary IN (0,1)),
 weight INTEGER NOT NULL DEFAULT 100 CHECK(weight BETWEEN 1 AND 100),
 notes TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 UNIQUE(shot_id,reference_asset_id)
);
CREATE INDEX IF NOT EXISTS idx_shot_reference_assets_project
 ON shot_reference_assets(project_id,shot_id,usage);
CREATE UNIQUE INDEX IF NOT EXISTS uq_shot_reference_primary_usage
 ON shot_reference_assets(shot_id,usage) WHERE is_primary=1;
CREATE TRIGGER IF NOT EXISTS shot_reference_assets_validate_insert
 BEFORE INSERT ON shot_reference_assets
 BEGIN
   SELECT CASE WHEN NOT EXISTS (
     SELECT 1 FROM shots s JOIN reference_assets a
       ON a.id=NEW.reference_asset_id AND a.project_id=NEW.project_id
     WHERE s.id=NEW.shot_id AND s.project_id=NEW.project_id
       AND a.category=NEW.category AND a.status='APPROVED'
       AND ((NEW.usage='identity' AND NEW.category='character')
         OR (NEW.usage='environment' AND NEW.category='scene')
         OR (NEW.usage='prop' AND NEW.category='prop')
         OR (NEW.usage='visual_style' AND NEW.category='style'))
   ) THEN RAISE(ABORT, 'shot reference requires same-project approved asset and matching usage') END;
 END;
CREATE TRIGGER IF NOT EXISTS shot_reference_assets_validate_update
 BEFORE UPDATE ON shot_reference_assets
 BEGIN
   SELECT CASE WHEN NOT EXISTS (
     SELECT 1 FROM shots s JOIN reference_assets a
       ON a.id=NEW.reference_asset_id AND a.project_id=NEW.project_id
     WHERE s.id=NEW.shot_id AND s.project_id=NEW.project_id
       AND a.category=NEW.category AND (a.status='APPROVED' OR (a.status='ARCHIVED' AND NEW.is_primary=0 AND NEW.reference_asset_id=OLD.reference_asset_id))
       AND ((NEW.usage='identity' AND NEW.category='character')
         OR (NEW.usage='environment' AND NEW.category='scene')
         OR (NEW.usage='prop' AND NEW.category='prop')
         OR (NEW.usage='visual_style' AND NEW.category='style'))
   ) THEN RAISE(ABORT, 'shot reference requires same-project approved asset and matching usage') END;
 END;
CREATE TRIGGER IF NOT EXISTS shot_reference_assets_clear_primary_on_archive
 AFTER UPDATE OF status ON reference_assets
 WHEN NEW.status='ARCHIVED'
 BEGIN
   UPDATE shot_reference_assets SET is_primary=0,updated_at=NEW.updated_at
   WHERE reference_asset_id=NEW.id;
 END;

CREATE TABLE IF NOT EXISTS inbetween_job_references (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 job_id TEXT NOT NULL REFERENCES inbetween_jobs(id) ON DELETE CASCADE,
 reference_asset_id TEXT NOT NULL REFERENCES reference_assets(id),
 category TEXT NOT NULL CHECK(category IN ('character','scene','prop','style')),
 usage TEXT NOT NULL CHECK(usage IN ('identity','environment','prop','visual_style')),
 is_primary INTEGER NOT NULL CHECK(is_primary IN (0,1)),
 weight INTEGER NOT NULL CHECK(weight BETWEEN 1 AND 100),
 version INTEGER NOT NULL CHECK(version > 0),
 stored_path TEXT NOT NULL,
 sha256 TEXT NOT NULL,
 size_bytes INTEGER NOT NULL CHECK(size_bytes > 0),
 name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '',
 tags_json TEXT NOT NULL DEFAULT '[]',
 metadata_json TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL,
 UNIQUE(job_id,reference_asset_id)
);
CREATE INDEX IF NOT EXISTS idx_inbetween_job_references
 ON inbetween_job_references(job_id,usage,is_primary,weight);
CREATE TRIGGER IF NOT EXISTS inbetween_job_references_validate_insert
 BEFORE INSERT ON inbetween_job_references
 BEGIN
   SELECT CASE WHEN NOT EXISTS (
     SELECT 1
     FROM inbetween_jobs j
     JOIN shots s ON s.id=j.shot_id AND s.project_id=j.project_id
     JOIN shot_reference_assets b
       ON b.shot_id=j.shot_id AND b.project_id=j.project_id
      AND b.reference_asset_id=NEW.reference_asset_id
     JOIN reference_assets a
       ON a.id=NEW.reference_asset_id AND a.project_id=j.project_id
     WHERE j.id=NEW.job_id AND a.status='APPROVED'
       AND a.category=NEW.category AND b.category=NEW.category
       AND b.usage=NEW.usage AND b.is_primary=NEW.is_primary
       AND b.weight=NEW.weight
       AND a.version=NEW.version AND a.stored_path=NEW.stored_path
       AND a.sha256=NEW.sha256 AND a.size_bytes=NEW.size_bytes
       AND a.name=NEW.name AND a.description=NEW.description
       AND a.tags_json=NEW.tags_json AND a.metadata_json=NEW.metadata_json
   ) THEN RAISE(ABORT, 'in-between reference snapshot requires a current approved Shot binding') END;
 END;
CREATE TRIGGER IF NOT EXISTS inbetween_job_references_no_update
 BEFORE UPDATE ON inbetween_job_references
 BEGIN SELECT RAISE(ABORT, 'in-between reference snapshots are immutable'); END;

CREATE TABLE IF NOT EXISTS continuity_profiles (
 id TEXT PRIMARY KEY,
 project_id TEXT NOT NULL REFERENCES projects(id),
 name TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 UNIQUE(project_id,name)
);
CREATE INDEX IF NOT EXISTS idx_continuity_profiles_project
 ON continuity_profiles(project_id,name);
CREATE TABLE IF NOT EXISTS continuity_profile_references (
 id TEXT PRIMARY KEY,
 profile_id TEXT NOT NULL REFERENCES continuity_profiles(id) ON DELETE CASCADE,
 project_id TEXT NOT NULL REFERENCES projects(id),
 reference_asset_id TEXT NOT NULL REFERENCES reference_assets(id),
 category TEXT NOT NULL CHECK(category IN ('character','scene','prop','style')),
 usage TEXT NOT NULL CHECK(usage IN ('identity','environment','prop','visual_style')),
 is_primary INTEGER NOT NULL DEFAULT 0 CHECK(is_primary IN (0,1)),
 weight INTEGER NOT NULL DEFAULT 100 CHECK(weight BETWEEN 1 AND 100),
 notes TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL,
 UNIQUE(profile_id,reference_asset_id)
);
CREATE INDEX IF NOT EXISTS idx_continuity_profile_references_profile
 ON continuity_profile_references(profile_id,usage,is_primary,weight);
CREATE UNIQUE INDEX IF NOT EXISTS uq_continuity_profile_primary_usage
 ON continuity_profile_references(profile_id,usage) WHERE is_primary=1;
CREATE TRIGGER IF NOT EXISTS continuity_profile_references_validate_insert
 BEFORE INSERT ON continuity_profile_references
 BEGIN
   SELECT CASE WHEN NOT EXISTS (
     SELECT 1 FROM continuity_profiles p
     JOIN reference_assets a ON a.id=NEW.reference_asset_id
     WHERE p.id=NEW.profile_id AND p.project_id=NEW.project_id
       AND a.project_id=NEW.project_id AND a.category=NEW.category
       AND a.status='APPROVED'
       AND ((NEW.usage='identity' AND NEW.category='character')
         OR (NEW.usage='environment' AND NEW.category='scene')
         OR (NEW.usage='prop' AND NEW.category='prop')
         OR (NEW.usage='visual_style' AND NEW.category='style'))
   ) THEN RAISE(ABORT, 'continuity profile requires same-project approved reference and matching usage') END;
 END;
CREATE TRIGGER IF NOT EXISTS continuity_profile_references_validate_update
 BEFORE UPDATE ON continuity_profile_references
 BEGIN
   SELECT CASE WHEN NOT EXISTS (
     SELECT 1 FROM continuity_profiles p
     JOIN reference_assets a ON a.id=NEW.reference_asset_id
     WHERE p.id=NEW.profile_id AND p.project_id=NEW.project_id
       AND a.project_id=NEW.project_id AND a.category=NEW.category
       AND (a.status='APPROVED' OR (a.status='ARCHIVED' AND NEW.is_primary=0
            AND NEW.reference_asset_id=OLD.reference_asset_id))
       AND ((NEW.usage='identity' AND NEW.category='character')
         OR (NEW.usage='environment' AND NEW.category='scene')
         OR (NEW.usage='prop' AND NEW.category='prop')
         OR (NEW.usage='visual_style' AND NEW.category='style'))
   ) THEN RAISE(ABORT, 'continuity profile requires same-project approved reference and matching usage') END;
 END;
CREATE TRIGGER IF NOT EXISTS continuity_profile_references_clear_primary_on_archive
 AFTER UPDATE OF status ON reference_assets
 WHEN NEW.status='ARCHIVED'
 BEGIN
   UPDATE continuity_profile_references SET is_primary=0,updated_at=NEW.updated_at
   WHERE reference_asset_id=NEW.id;
 END;

CREATE TABLE IF NOT EXISTS continuity_profile_revisions (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 profile_id TEXT NOT NULL REFERENCES continuity_profiles(id) ON DELETE CASCADE,
 revision INTEGER NOT NULL CHECK(revision > 0),
 reason TEXT NOT NULL,
 snapshot_json TEXT NOT NULL,
 snapshot_sha256 TEXT NOT NULL,
 created_at TEXT NOT NULL,
 UNIQUE(profile_id,revision)
);
CREATE INDEX IF NOT EXISTS idx_continuity_profile_revisions
 ON continuity_profile_revisions(profile_id,revision);
CREATE TRIGGER IF NOT EXISTS continuity_profile_revisions_no_update
 BEFORE UPDATE ON continuity_profile_revisions
 BEGIN SELECT RAISE(ABORT, 'continuity profile revisions are immutable'); END;
CREATE TRIGGER IF NOT EXISTS continuity_profile_revisions_no_delete
 BEFORE DELETE ON continuity_profile_revisions
 BEGIN SELECT RAISE(ABORT, 'continuity profile revisions are immutable'); END;

CREATE TABLE IF NOT EXISTS quality_review_findings (
 id TEXT PRIMARY KEY,
 finding_key TEXT NOT NULL UNIQUE,
 project_id TEXT NOT NULL REFERENCES projects(id),
 shot_id TEXT NOT NULL REFERENCES shots(id),
 category TEXT NOT NULL,
 severity TEXT NOT NULL CHECK(severity IN ('INFO','WARNING','MAJOR','CRITICAL')),
 frame_start INTEGER NOT NULL,
 frame_end INTEGER NOT NULL,
 evidence_json TEXT NOT NULL,
 detector TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','ACCEPTED','REJECTED','RESOLVED','WAIVED')),
 reviewer TEXT NOT NULL DEFAULT '',
 review_note TEXT NOT NULL DEFAULT '',
 reviewed_at TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL,
 updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quality_review_shot_status
 ON quality_review_findings(shot_id,status,created_at);
CREATE TABLE IF NOT EXISTS quality_review_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 finding_id TEXT NOT NULL REFERENCES quality_review_findings(id),
 actor TEXT NOT NULL,
 action TEXT NOT NULL,
 details_json TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quality_review_events_finding
 ON quality_review_events(finding_id,id);
CREATE TRIGGER IF NOT EXISTS quality_review_events_no_update
 BEFORE UPDATE ON quality_review_events
 BEGIN SELECT RAISE(ABORT, 'quality review event history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS quality_review_events_no_delete
 BEFORE DELETE ON quality_review_events
 BEGIN SELECT RAISE(ABORT, 'quality review event history is append-only'); END;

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
