"""Unified Asset Library (V2-1736) with additive legacy compatibility.

Unifies metadata, append-only versioning, USER_LOCKED protection, and license/provenance
tracking across legacy ``assets`` and ``reference_assets`` tables without mutating them.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from .util import log_event, now, sha256_file

ASSET_TYPES = {
    "character", "scene", "prop", "style", "frame", "voice", "audio",
    "music", "sfx", "model_3d", "texture", "hdri", "storyboard",
    "animatic", "document", "render", "other",
}
ASSET_STATUSES = {
    "INSPIRATION", "DRAFT", "REVIEWING", "APPROVED", "USER_LOCKED",
    "REVISION_REQUIRED", "RESTRICTED", "REJECTED", "ARCHIVED",
}
SOURCE_KINDS = {
    "LOCAL_ARTWORK", "STUDIO_GENERATED", "AI_IMAGE_DRAFT",
    "ONLINE_DISCOVERY", "HUMAN_RECORDING", "LEGACY_MIGRATED",
}


class AssetLibraryError(ValueError):
    """Invalid unified asset library request or lock violation."""


def _json_obj(value, label: str) -> str:
    if value is None:
        return "{}"
    if not isinstance(value, dict):
        raise AssetLibraryError(f"{label} must be a JSON object")
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
    if len(encoded.encode("utf-8")) > 64 * 1024:
        raise AssetLibraryError(f"{label} exceeds 64 KiB")
    return encoded


def _json_tags(value) -> str:
    if value is None:
        return "[]"
    if not isinstance(value, (list, tuple)):
        raise AssetLibraryError("tags must be a list of strings")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise AssetLibraryError("tags must contain non-empty strings")
        tag = item.strip()[:64]
        if tag not in cleaned:
            cleaned.append(tag)
    return json.dumps(cleaned[:100], ensure_ascii=False)


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS studio_assets (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            shot_id TEXT,
            asset_type TEXT NOT NULL,
            name TEXT NOT NULL,
            path TEXT NOT NULL,
            sha256 TEXT NOT NULL DEFAULT '',
            size_bytes INTEGER NOT NULL DEFAULT 0,
            version INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'DRAFT',
            locked INTEGER NOT NULL DEFAULT 0,
            tags_json TEXT NOT NULL DEFAULT '[]',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            source_kind TEXT NOT NULL DEFAULT 'LOCAL_ARTWORK',
            source_url TEXT NOT NULL DEFAULT '',
            author TEXT NOT NULL DEFAULT '',
            license_name TEXT NOT NULL DEFAULT '',
            attribution_required INTEGER NOT NULL DEFAULT 0,
            commercial_use_allowed INTEGER,
            redistribution_allowed INTEGER,
            legacy_table TEXT NOT NULL DEFAULT '',
            legacy_id TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_studio_assets_legacy
            ON studio_assets(legacy_table, legacy_id) WHERE legacy_table != '' AND legacy_id != '';
        CREATE INDEX IF NOT EXISTS idx_studio_assets_project
            ON studio_assets(project_id, asset_type, status);
        CREATE TABLE IF NOT EXISTS studio_asset_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_id TEXT NOT NULL REFERENCES studio_assets(id),
            version INTEGER NOT NULL,
            path TEXT NOT NULL,
            sha256 TEXT NOT NULL DEFAULT '',
            size_bytes INTEGER NOT NULL DEFAULT 0,
            change_reason TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(asset_id, version)
        );
        CREATE TRIGGER IF NOT EXISTS studio_asset_versions_no_update
            BEFORE UPDATE ON studio_asset_versions
            BEGIN SELECT RAISE(ABORT, 'studio asset versions are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS studio_asset_versions_no_delete
            BEFORE DELETE ON studio_asset_versions
            BEGIN SELECT RAISE(ABORT, 'studio asset versions are append-only'); END;
        """)


def _hydrate(row) -> dict:
    item = dict(row)
    item["tags"] = json.loads(item.pop("tags_json") or "[]")
    item["metadata"] = json.loads(item.pop("metadata_json") or "{}")
    item["locked"] = bool(item["locked"])
    item["attribution_required"] = bool(item["attribution_required"])
    for key in ("commercial_use_allowed", "redistribution_allowed"):
        item[key] = None if item[key] is None else bool(item[key])
    return item


class UnifiedAssetLibrary:
    """Unified asset service bridging legacy assets, reference assets, and new media types."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def register(
        self,
        project_id: str,
        asset_type: str,
        name: str,
        path: str | Path,
        *,
        shot_id: str | None = None,
        status: str = "DRAFT",
        tags=None,
        metadata: dict | None = None,
        source_kind: str = "LOCAL_ARTWORK",
        license_info: dict | None = None,
        notes: str = "",
    ) -> dict:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise AssetLibraryError("Project not found")
        atype = str(asset_type or "").strip().lower()
        if atype not in ASSET_TYPES:
            raise AssetLibraryError(f"Unsupported asset_type: {asset_type}")
        st = str(status or "DRAFT").strip().upper()
        if st not in ASSET_STATUSES:
            raise AssetLibraryError(f"Invalid asset status: {status}")
        sk = str(source_kind or "LOCAL_ARTWORK").strip().upper()
        if sk not in SOURCE_KINDS:
            raise AssetLibraryError(f"Invalid source_kind: {source_kind}")
        if not isinstance(name, str) or not name.strip():
            raise AssetLibraryError("name is required")
        p = Path(path).expanduser()
        if p.is_symlink():
            raise AssetLibraryError(f"Symlink asset is not allowed: {p}")
        resolved = p.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(resolved)
        digest = sha256_file(resolved)
        size = resolved.stat().st_size
        lic = license_info or {}
        if not isinstance(lic, dict):
            raise AssetLibraryError("license_info must be a JSON object")
        aid = "ast2_" + uuid.uuid4().hex[:14]
        ts = now()
        locked = 1 if st == "USER_LOCKED" else 0
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO studio_assets
                (id,project_id,shot_id,asset_type,name,path,sha256,size_bytes,version,status,locked,
                 tags_json,metadata_json,source_kind,source_url,author,license_name,
                 attribution_required,commercial_use_allowed,redistribution_allowed,
                 notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    aid, project_id, shot_id, atype, name.strip(), str(resolved), digest, size, 1, st, locked,
                    _json_tags(tags), _json_obj(metadata, "metadata"), sk,
                    str(lic.get("source_url") or ""), str(lic.get("author") or ""),
                    str(lic.get("license_name") or ""), 1 if lic.get("attribution_required") else 0,
                    None if lic.get("commercial_use_allowed") is None else (1 if lic["commercial_use_allowed"] else 0),
                    None if lic.get("redistribution_allowed") is None else (1 if lic["redistribution_allowed"] else 0),
                    str(notes or ""), ts, ts,
                ),
            )
            con.execute(
                """INSERT INTO studio_asset_versions
                (asset_id,version,path,sha256,size_bytes,change_reason,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (aid, 1, str(resolved), digest, size, "initial registration", ts),
            )
        log_event(self.studio.db, "ASSET", "user", "unified_asset_registered", "studio_asset", aid,
                  {"asset_type": atype, "sha256": digest, "source_kind": sk})
        return self.get(aid)

    def get(self, asset_id: str, include_versions: bool = False) -> dict:
        row = self.studio.db.one("SELECT * FROM studio_assets WHERE id=?", (asset_id,))
        if not row:
            raise AssetLibraryError(f"Asset not found: {asset_id}")
        item = _hydrate(row)
        if include_versions:
            item["versions"] = self.studio.db.rows(
                "SELECT version,path,sha256,size_bytes,change_reason,created_at "
                "FROM studio_asset_versions WHERE asset_id=? ORDER BY version",
                (asset_id,),
            )
        return item

    def list(
        self,
        project_id: str | None = None,
        asset_type: str | None = None,
        status: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise AssetLibraryError("limit must be between 1 and 1000")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise AssetLibraryError("offset must be >= 0")
        clauses, params = [], []
        if project_id:
            clauses.append("project_id=?")
            params.append(project_id)
        if asset_type:
            clauses.append("asset_type=?")
            params.append(asset_type.strip().lower())
        if status:
            clauses.append("status=?")
            params.append(status.strip().upper())
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.studio.db.rows(
            f"SELECT * FROM studio_assets {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        return [_hydrate(r) for r in rows]

    def set_lock(self, asset_id: str, locked: bool = True, actor: str = "user") -> dict:
        current = self.get(asset_id)
        new_status = "USER_LOCKED" if locked else ("REVIEWING" if current["status"] == "USER_LOCKED" else current["status"])
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE studio_assets SET locked=?,status=?,updated_at=? WHERE id=?",
                (1 if locked else 0, new_status, now(), asset_id),
            )
        log_event(self.studio.db, "USER", actor, "unified_asset_locked" if locked else "unified_asset_unlocked",
                  "studio_asset", asset_id, {"status": new_status})
        return self.get(asset_id)

    def set_status(self, asset_id: str, status: str, reason: str = "", actor: str = "user") -> dict:
        st = str(status or "").strip().upper()
        if st not in ASSET_STATUSES:
            raise AssetLibraryError(f"Invalid asset status: {status}")
        current = self.get(asset_id)
        if current["locked"] and st != "USER_LOCKED":
            raise PermissionError("USER_LOCKED asset cannot change status; unlock explicitly first")
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE studio_assets SET status=?,locked=?,updated_at=? WHERE id=?",
                (st, 1 if st == "USER_LOCKED" else current["locked"], now(), asset_id),
            )
        log_event(self.studio.db, "ASSET", actor, "unified_asset_status_changed", "studio_asset", asset_id,
                  {"from": current["status"], "to": st, "reason": reason})
        return self.get(asset_id)

    def update_license(self, asset_id: str, license_info: dict, actor: str = "user") -> dict:
        if not isinstance(license_info, dict):
            raise AssetLibraryError("license_info must be a JSON object")
        current = self.get(asset_id)
        if current["locked"]:
            raise PermissionError("USER_LOCKED asset license cannot be modified; unlock explicitly first")
        with self.studio.db.connect() as con:
            con.execute(
                """UPDATE studio_assets SET source_url=?,author=?,license_name=?,
                   attribution_required=?,commercial_use_allowed=?,redistribution_allowed=?,updated_at=?
                   WHERE id=?""",
                (
                    str(license_info.get("source_url", current["source_url"]) or ""),
                    str(license_info.get("author", current["author"]) or ""),
                    str(license_info.get("license_name", current["license_name"]) or ""),
                    1 if license_info.get("attribution_required", current["attribution_required"]) else 0,
                    None if license_info.get("commercial_use_allowed", current["commercial_use_allowed"]) is None
                    else (1 if license_info.get("commercial_use_allowed", current["commercial_use_allowed"]) else 0),
                    None if license_info.get("redistribution_allowed", current["redistribution_allowed"]) is None
                    else (1 if license_info.get("redistribution_allowed", current["redistribution_allowed"]) else 0),
                    now(), asset_id,
                ),
            )
        log_event(self.studio.db, "ASSET", actor, "unified_asset_license_updated", "studio_asset", asset_id,
                  {"license_name": license_info.get("license_name", current["license_name"])})
        return self.get(asset_id)

    def revise(self, asset_id: str, new_path: str | Path, reason: str, actor: str = "user") -> dict:
        if not isinstance(reason, str) or not reason.strip():
            raise AssetLibraryError("reason is required")
        current = self.get(asset_id)
        if current["locked"]:
            raise PermissionError("USER_LOCKED asset cannot be revised; unlock explicitly first")
        p = Path(new_path).expanduser()
        if p.is_symlink():
            raise AssetLibraryError(f"Symlink asset is not allowed: {p}")
        resolved = p.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(resolved)
        digest = sha256_file(resolved)
        size = resolved.stat().st_size
        ts = now()
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT version,locked FROM studio_assets WHERE id=?", (asset_id,)).fetchone()
            if not row:
                raise AssetLibraryError("Asset not found")
            if row["locked"]:
                raise PermissionError("USER_LOCKED asset cannot be revised; unlock explicitly first")
            next_version = int(row["version"]) + 1
            con.execute(
                "UPDATE studio_assets SET path=?,sha256=?,size_bytes=?,version=?,status='REVIEWING',updated_at=? WHERE id=?",
                (str(resolved), digest, size, next_version, ts, asset_id),
            )
            con.execute(
                """INSERT INTO studio_asset_versions
                (asset_id,version,path,sha256,size_bytes,change_reason,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (asset_id, next_version, str(resolved), digest, size, reason.strip(), ts),
            )
        log_event(self.studio.db, "ASSET", actor, "unified_asset_revised", "studio_asset", asset_id,
                  {"version": next_version, "sha256": digest, "reason": reason.strip()})
        return self.get(asset_id, include_versions=True)

    def restore_version(self, asset_id: str, version: int, reason: str = "", actor: str = "user") -> dict:
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise AssetLibraryError("version must be a positive integer")
        current = self.get(asset_id)
        if current["locked"]:
            raise PermissionError("USER_LOCKED asset cannot be restored; unlock explicitly first")
        if version == current["version"]:
            raise AssetLibraryError("Asset is already at the requested version")
        hist = self.studio.db.one(
            "SELECT * FROM studio_asset_versions WHERE asset_id=? AND version=?",
            (asset_id, version),
        )
        if not hist:
            raise AssetLibraryError(f"Version {version} not found")
        source = Path(hist["path"]).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError(source)
        digest = sha256_file(source)
        if hist["sha256"] and digest != hist["sha256"]:
            raise AssetLibraryError("Historical asset hash mismatch; refusing restore")
        note = reason.strip() if reason and reason.strip() else f"Restored from version {version}"
        return self.revise(asset_id, source, note, actor=actor)

    def sync_legacy_assets(self, project_id: str | None = None) -> dict:
        """Idempotently import legacy ``assets`` and ``reference_assets`` without modifying them."""
        imported = {"assets": 0, "reference_assets": 0}
        with self.studio.db.connect() as con:
            where = "WHERE project_id=?" if project_id else ""
            params = (project_id,) if project_id else ()
            for row in con.execute(f"SELECT * FROM assets {where}", params).fetchall():
                exists = con.execute(
                    "SELECT id FROM studio_assets WHERE legacy_table='assets' AND legacy_id=?",
                    (row["id"],),
                ).fetchone()
                if exists:
                    continue
                kind = str(row["kind"] or "other").strip().lower()
                atype = kind if kind in ASSET_TYPES else ("frame" if "frame" in kind else "other")
                st = str(row["status"] or "DRAFT").strip().upper()
                if st == "AI_DRAFT":
                    st = "DRAFT"
                elif st not in ASSET_STATUSES:
                    st = "DRAFT"
                p = Path(row["path"])
                size = p.stat().st_size if p.is_file() else 0
                aid = "ast2_" + uuid.uuid4().hex[:14]
                con.execute(
                    """INSERT INTO studio_assets
                    (id,project_id,shot_id,asset_type,name,path,sha256,size_bytes,version,status,locked,
                     tags_json,metadata_json,source_kind,legacy_table,legacy_id,notes,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (aid, row["project_id"], row["shot_id"], atype, p.name or row["id"], row["path"],
                     row["sha256"] or "", size, int(row["version"] or 1), st, int(row["locked"] or 0),
                     "[]", json.dumps({"legacy_kind": row["kind"]}, ensure_ascii=False),
                     "LEGACY_MIGRATED", "assets", row["id"], row["notes"] or "",
                     row["created_at"], row["updated_at"]),
                )
                for ver in con.execute("SELECT * FROM asset_versions WHERE asset_id=? ORDER BY version", (row["id"],)):
                    con.execute(
                        """INSERT OR IGNORE INTO studio_asset_versions
                        (asset_id,version,path,sha256,size_bytes,change_reason,created_at)
                        VALUES(?,?,?,?,?,?,?)""",
                        (aid, int(ver["version"]), ver["path"], ver["sha256"] or "", 0,
                         ver["change_reason"] or "legacy", ver["created_at"]),
                    )
                imported["assets"] += 1

            for row in con.execute(f"SELECT * FROM reference_assets {where}", params).fetchall():
                exists = con.execute(
                    "SELECT id FROM studio_assets WHERE legacy_table='reference_assets' AND legacy_id=?",
                    (row["id"],),
                ).fetchone()
                if exists:
                    continue
                atype = row["category"] if row["category"] in ASSET_TYPES else "other"
                st = "USER_LOCKED" if row["locked"] else (row["status"] if row["status"] in ASSET_STATUSES else "DRAFT")
                aid = "ast2_" + uuid.uuid4().hex[:14]
                con.execute(
                    """INSERT INTO studio_assets
                    (id,project_id,shot_id,asset_type,name,path,sha256,size_bytes,version,status,locked,
                     tags_json,metadata_json,source_kind,legacy_table,legacy_id,notes,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (aid, row["project_id"], None, atype, row["name"], row["stored_path"],
                     row["sha256"] or "", int(row["size_bytes"] or 0), int(row["version"] or 1), st,
                     int(row["locked"] or 0), row["tags_json"] or "[]", row["metadata_json"] or "{}",
                     "LEGACY_MIGRATED", "reference_assets", row["id"], row["description"] or "",
                     row["created_at"], row["updated_at"]),
                )
                for ver in con.execute("SELECT * FROM reference_asset_versions WHERE asset_id=? ORDER BY version", (row["id"],)):
                    con.execute(
                        """INSERT OR IGNORE INTO studio_asset_versions
                        (asset_id,version,path,sha256,size_bytes,change_reason,created_at)
                        VALUES(?,?,?,?,?,?,?)""",
                        (aid, int(ver["version"]), ver["stored_path"], ver["sha256"] or "",
                         int(ver["size_bytes"] or 0), ver["change_reason"] or "legacy", ver["created_at"]),
                    )
                imported["reference_assets"] += 1
        return {"synced": True, "imported": imported}
