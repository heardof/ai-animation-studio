from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .util import now, sha256_file, uid

CATEGORIES = {"character", "scene", "prop", "style"}
STATUSES = {"DRAFT", "APPROVED", "ARCHIVED"}
MAX_ASSET_BYTES = 250 * 1024 * 1024


def _project_dir(studio, project_id):
    project = studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,))
    if not project:
        raise ValueError("Project not found")
    root = (studio.root / studio.config["projects_dir"] / project_id).resolve()
    if not root.is_dir():
        raise ValueError("Project storage directory is missing")
    return root


def _json_object(value, field):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError("%s must be a JSON object" % field)
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True)
    if len(encoded.encode("utf-8")) > 64 * 1024:
        raise ValueError("%s exceeds 64 KiB" % field)
    return value


def _tags(value):
    if value is None:
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError("tags must be a list of strings")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("tags must contain non-empty strings")
        tag = item.strip()
        if len(tag) > 64:
            raise ValueError("tag exceeds 64 characters")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > 100:
        raise ValueError("at most 100 tags are allowed")
    return cleaned


def _safe_copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if sha256_file(destination) != sha256_file(source):
            raise ValueError("Content-addressed destination already exists with different bytes")
        return
    temporary = destination.with_name(destination.name + ".tmp-" + uid("copy"))
    try:
        with source.open("rb") as src, temporary.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        if sha256_file(temporary) != sha256_file(source):
            raise ValueError("Reference asset copy hash verification failed")
        os.replace(str(temporary), str(destination))
    finally:
        if temporary.exists():
            temporary.unlink()




def _cleanup_if_unreferenced(studio, path):
    referenced = studio.db.one(
        "SELECT id FROM reference_assets WHERE stored_path=?", (str(path),)
    )
    versioned = studio.db.one(
        "SELECT id FROM reference_asset_versions WHERE stored_path=?", (str(path),)
    )
    if not referenced and not versioned and Path(path).exists():
        Path(path).unlink()

def add_reference_asset(studio, project_id, category, name, source_path,
                        description="", tags=None, metadata=None):
    if category not in CATEGORIES:
        raise ValueError("category must be one of: %s" % ", ".join(sorted(CATEGORIES)))
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
        raise ValueError("name must contain 1-200 characters")
    if not isinstance(description, str) or len(description) > 4000:
        raise ValueError("description must be a string of at most 4000 characters")
    tags_value = _tags(tags)
    metadata_value = _json_object(metadata, "metadata")
    project_root = _project_dir(studio, project_id)
    unresolved_source = Path(source_path).expanduser()
    if unresolved_source.is_symlink():
        raise ValueError("symbolic-link sources are not accepted")
    source = unresolved_source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("source_path must be a regular file")
    size = source.stat().st_size
    if size <= 0 or size > MAX_ASSET_BYTES:
        raise ValueError("asset must be non-empty and no larger than 250 MiB")
    digest = sha256_file(source)
    duplicate = studio.db.one(
        "SELECT * FROM reference_assets WHERE project_id=? AND category=? AND sha256=? AND status!='ARCHIVED'",
        (project_id, category, digest),
    )
    if duplicate:
        return {"status": "DUPLICATE", "asset": duplicate}
    asset_id = uid("ref")
    suffix = source.suffix.lower()[:16]
    stored = (project_root / "assets" / "references" / category /
              asset_id / ("v1" + suffix)).resolve()
    assets_root = (project_root / "assets" / "references").resolve()
    if assets_root not in stored.parents:
        raise ValueError("Invalid reference asset destination")
    _safe_copy(source, stored)
    if sha256_file(stored) != digest:
        _cleanup_if_unreferenced(studio, stored)
        raise ValueError("Source asset changed during import; retry with a stable file")
    timestamp = now()
    try:
        with studio.db.connect() as con:
            con.execute(
                """INSERT INTO reference_assets
                (id,project_id,category,name,description,tags_json,metadata_json,status,
                 locked,version,source_path,stored_path,sha256,size_bytes,created_at,updated_at)
                 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (asset_id, project_id, category, name.strip(), description,
                 json.dumps(tags_value, ensure_ascii=False),
                 json.dumps(metadata_value, ensure_ascii=False, sort_keys=True),
                 "DRAFT", 0, 1, str(source), str(stored), digest, size, timestamp, timestamp),
            )
            con.execute(
                """INSERT INTO reference_asset_versions
                (asset_id,version,stored_path,sha256,size_bytes,change_reason,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (asset_id, 1, str(stored), digest, size, "initial import", timestamp),
            )
    except Exception:
        # A failed database commit must not leave an orphaned managed copy.
        _cleanup_if_unreferenced(studio, stored)
        raise
    studio_event = {
        "category": category, "name": name.strip(), "sha256": digest,
        "size_bytes": size, "stored_path": str(stored),
    }
    from .util import log_event
    log_event(studio.db, "ASSET", "user", "reference_asset_added",
              "reference_asset", asset_id, studio_event)
    return {"status": "CREATED", "asset": studio.db.one(
        "SELECT * FROM reference_assets WHERE id=?", (asset_id,))}


def list_reference_assets(studio, project_id, category=None, status=None, tag=None):
    _project_dir(studio, project_id)
    if category is not None and category not in CATEGORIES:
        raise ValueError("Invalid category")
    if status is not None and status not in STATUSES:
        raise ValueError("Invalid status")
    rows = studio.db.rows(
        "SELECT * FROM reference_assets WHERE project_id=? ORDER BY category,name,created_at",
        (project_id,),
    )
    result = []
    for row in rows:
        row["tags"] = json.loads(row.pop("tags_json"))
        row["metadata"] = json.loads(row.pop("metadata_json"))
        if category and row["category"] != category:
            continue
        if status and row["status"] != status:
            continue
        if tag and tag not in row["tags"]:
            continue
        result.append(row)
    return result


def set_reference_asset_status(studio, asset_id, status, reason=""):
    if status not in {"APPROVED", "ARCHIVED"}:
        raise ValueError("status must be APPROVED or ARCHIVED")
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT * FROM reference_assets WHERE id=?", (asset_id,)).fetchone()
        if not row:
            raise ValueError("Reference asset not found")
        if row["locked"]:
            raise PermissionError("Reference asset is locked")
        if row["status"] == "ARCHIVED":
            raise ValueError("Archived reference assets are immutable")
        if status == "APPROVED" and row["status"] != "DRAFT":
            raise ValueError("Only DRAFT reference assets can be approved")
        if status == "ARCHIVED" and row["status"] not in {"DRAFT", "APPROVED"}:
            raise ValueError("Invalid reference asset state")
        affected_profiles = []
        if status == "ARCHIVED":
            affected_profiles = [
                row["profile_id"] for row in con.execute(
                    "SELECT DISTINCT profile_id FROM continuity_profile_references WHERE reference_asset_id=?",
                    (asset_id,),
                ).fetchall()
            ]
        con.execute(
            "UPDATE reference_assets SET status=?,updated_at=? WHERE id=?",
            (status, now(), asset_id),
        )
        if affected_profiles:
            from .continuity_profiles import _record_profile_revision
            for profile_id in affected_profiles:
                _record_profile_revision(
                    studio, profile_id, "reference_asset_archived:" + asset_id,
                    connection=con,
                )
    from .util import log_event
    log_event(studio.db, "ASSET", "user",
              "reference_asset_approved" if status == "APPROVED" else "reference_asset_archived",
              "reference_asset", asset_id, {"reason": reason[:500]})
    return studio.db.one("SELECT * FROM reference_assets WHERE id=?", (asset_id,))


def revise_reference_asset(studio, asset_id, source_path, reason):
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("revision reason is required")
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute("SELECT * FROM reference_assets WHERE id=?", (asset_id,)).fetchone()
        if not current:
            raise ValueError("Reference asset not found")
        if current["locked"]:
            raise PermissionError("Reference asset is locked")
        if current["status"] == "ARCHIVED":
            raise ValueError("Archived reference assets cannot be revised")
        snapshot = dict(current)
    project_root = _project_dir(studio, snapshot["project_id"])
    unresolved_source = Path(source_path).expanduser()
    if unresolved_source.is_symlink():
        raise ValueError("source_path must be a regular non-symlink file")
    source = unresolved_source.resolve(strict=True)
    if not source.is_file():
        raise ValueError("source_path must be a regular non-symlink file")
    size = source.stat().st_size
    if size <= 0 or size > MAX_ASSET_BYTES:
        raise ValueError("asset must be non-empty and no larger than 250 MiB")
    digest = sha256_file(source)
    if digest == snapshot["sha256"]:
        raise ValueError("New version is byte-identical to the current version")
    version = snapshot["version"] + 1
    stored = (project_root / "assets" / "references" / snapshot["category"] /
              asset_id / ("v%d%s" % (version, source.suffix.lower()[:16]))).resolve()
    assets_root = (project_root / "assets" / "references").resolve()
    if assets_root not in stored.parents:
        raise ValueError("Invalid reference asset destination")
    _safe_copy(source, stored)
    if sha256_file(stored) != digest:
        _cleanup_if_unreferenced(studio, stored)
        raise ValueError("Source asset changed during revision; retry with a stable file")
    timestamp = now()
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            latest = con.execute("SELECT * FROM reference_assets WHERE id=?", (asset_id,)).fetchone()
            if (not latest or latest["version"] != snapshot["version"] or latest["locked"]
                    or latest["status"] == "ARCHIVED"):
                raise ValueError("Reference asset changed during revision; reload and retry")
            affected_profiles = [
                row["profile_id"] for row in con.execute(
                    "SELECT DISTINCT profile_id FROM continuity_profile_references WHERE reference_asset_id=?",
                    (asset_id,),
                ).fetchall()
            ]
            con.execute(
                """UPDATE reference_assets SET version=?,source_path=?,stored_path=?,sha256=?,
                   size_bytes=?,status='DRAFT',updated_at=? WHERE id=?""",
                (version, str(source), str(stored), digest, size, timestamp, asset_id),
            )
            con.execute(
                """INSERT INTO reference_asset_versions
                (asset_id,version,stored_path,sha256,size_bytes,change_reason,created_at)
                VALUES(?,?,?,?,?,?,?)""",
                (asset_id, version, str(stored), digest, size, reason.strip()[:1000], timestamp),
            )
            if affected_profiles:
                from .continuity_profiles import _record_profile_revision
                for profile_id in affected_profiles:
                    _record_profile_revision(
                        studio, profile_id, "reference_asset_revised:" + asset_id,
                        connection=con,
                    )
    except Exception:
        if stored.exists():
            stored.unlink()
        raise
    from .util import log_event
    log_event(studio.db, "ASSET", "user", "reference_asset_revised",
              "reference_asset", asset_id,
              {"version": version, "sha256": digest, "reason": reason.strip()[:500]})
    return studio.db.one("SELECT * FROM reference_assets WHERE id=?", (asset_id,))


def lock_reference_asset(studio, asset_id, locked=True):
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT id FROM reference_assets WHERE id=?", (asset_id,)).fetchone()
        if not row:
            raise ValueError("Reference asset not found")
        con.execute("UPDATE reference_assets SET locked=?,updated_at=? WHERE id=?",
                    (1 if locked else 0, now(), asset_id))
    from .util import log_event
    log_event(studio.db, "ASSET", "user",
              "reference_asset_locked" if locked else "reference_asset_unlocked",
              "reference_asset", asset_id, {})
    return studio.db.one("SELECT * FROM reference_assets WHERE id=?", (asset_id,))
