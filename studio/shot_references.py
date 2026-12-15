"""Shot-level binding of approved reference assets."""
from __future__ import annotations

import json

from .util import log_event, now, uid

USAGE_CATEGORY = {
    "identity": "character",
    "environment": "scene",
    "prop": "prop",
    "visual_style": "style",
}


class ShotReferenceError(ValueError):
    pass


def _shot_and_asset(con, shot_id, asset_id):
    shot_row = con.execute("SELECT * FROM shots WHERE id=?", (shot_id,)).fetchone()
    shot = dict(shot_row) if shot_row else None
    if not shot:
        raise ShotReferenceError("Shot not found")
    asset_row = con.execute("SELECT * FROM reference_assets WHERE id=?", (asset_id,)).fetchone()
    asset = dict(asset_row) if asset_row else None
    if not asset:
        raise ShotReferenceError("Reference asset not found")
    if shot["project_id"] != asset["project_id"]:
        raise ShotReferenceError("Shot and reference asset must belong to the same project")
    if asset["status"] != "APPROVED":
        raise PermissionError("Only APPROVED reference assets can be bound to a Shot")
    return shot, asset


def bind_shot_reference(studio, shot_id, asset_id, usage=None, is_primary=False,
                        weight=100, notes=""):
    if not isinstance(is_primary, bool):
        raise ShotReferenceError("is_primary must be a boolean")
    try:
        weight = int(weight)
    except (TypeError, ValueError):
        raise ShotReferenceError("weight must be an integer from 1 to 100")
    if not 1 <= weight <= 100:
        raise ShotReferenceError("weight must be an integer from 1 to 100")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise ShotReferenceError("notes must be a string of at most 1000 characters")
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        shot, asset = _shot_and_asset(con, shot_id, asset_id)
        expected = {
            "character": "identity", "scene": "environment",
            "prop": "prop", "style": "visual_style",
        }[asset["category"]]
        usage = usage or expected
        if usage not in USAGE_CATEGORY:
            raise ShotReferenceError("usage must be identity, environment, prop or visual_style")
        if USAGE_CATEGORY[usage] != asset["category"]:
            raise ShotReferenceError("usage does not match the reference asset category")
        existing = con.execute(
            "SELECT * FROM shot_reference_assets WHERE shot_id=? AND reference_asset_id=?",
            (shot_id, asset_id),
        ).fetchone()
        if existing:
            raise ShotReferenceError("Reference asset is already bound to this Shot")
        if is_primary:
            con.execute(
                "UPDATE shot_reference_assets SET is_primary=0 WHERE shot_id=? AND usage=?",
                (shot_id, usage),
            )
        binding_id = uid("sref")
        timestamp = now()
        con.execute(
            """INSERT INTO shot_reference_assets
            (id,shot_id,project_id,reference_asset_id,category,usage,is_primary,weight,
             notes,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (binding_id, shot_id, shot["project_id"], asset_id, asset["category"],
             usage, int(is_primary), weight, notes, timestamp, timestamp),
        )
    log_event(studio.db, "ASSET", "user", "shot_reference_bound",
              "shot_reference", binding_id,
              {"shot_id": shot_id, "reference_asset_id": asset_id,
               "usage": usage, "is_primary": is_primary, "weight": weight})
    return get_shot_references(studio, shot_id)["references"]


def unbind_shot_reference(studio, shot_id, asset_id):
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT id FROM shot_reference_assets WHERE shot_id=? AND reference_asset_id=?",
            (shot_id, asset_id),
        ).fetchone()
        if not row:
            raise ShotReferenceError("Shot reference binding not found")
        con.execute("DELETE FROM shot_reference_assets WHERE id=?", (row["id"],))
    log_event(studio.db, "ASSET", "user", "shot_reference_unbound",
              "shot_reference", row["id"],
              {"shot_id": shot_id, "reference_asset_id": asset_id})
    return {"status": "UNBOUND", "shot_id": shot_id, "reference_asset_id": asset_id}


def set_primary_shot_reference(studio, shot_id, asset_id):
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            "SELECT usage FROM shot_reference_assets WHERE shot_id=? AND reference_asset_id=?",
            (shot_id, asset_id),
        ).fetchone()
        if not row:
            raise ShotReferenceError("Shot reference binding not found")
        con.execute(
            "UPDATE shot_reference_assets SET is_primary=0,updated_at=? WHERE shot_id=? AND usage=?",
            (now(), shot_id, row["usage"]),
        )
        con.execute(
            "UPDATE shot_reference_assets SET is_primary=1,updated_at=? WHERE shot_id=? AND reference_asset_id=?",
            (now(), shot_id, asset_id),
        )
    return get_shot_references(studio, shot_id)["references"]


def get_shot_references(studio, shot_id, include_archived=False):
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ShotReferenceError("Shot not found")
    rows = studio.db.rows(
        """SELECT b.id AS binding_id,b.shot_id,b.reference_asset_id,b.category,b.usage,
                  b.is_primary,b.weight,b.notes,b.created_at AS bound_at,
                  a.name,a.description,a.tags_json,a.metadata_json,a.status,a.locked,
                  a.version,a.stored_path,a.sha256,a.size_bytes
           FROM shot_reference_assets b
           JOIN reference_assets a ON a.id=b.reference_asset_id
           WHERE b.shot_id=? ORDER BY b.usage,b.is_primary DESC,b.weight DESC,a.name""",
        (shot_id,),
    )
    references = []
    for row in rows:
        if row["status"] == "ARCHIVED" and not include_archived:
            continue
        row["tags"] = json.loads(row.pop("tags_json"))
        row["metadata"] = json.loads(row.pop("metadata_json"))
        row["is_primary"] = bool(row["is_primary"])
        row["locked"] = bool(row["locked"])
        references.append(row)
    return {
        "shot_id": shot_id, "project_id": shot["project_id"],
        "shot_title": shot["title"], "sequence_no": shot["sequence_no"],
        "fps": shot["fps"], "frame_start": shot["frame_start"],
        "frame_end": shot["frame_end"], "references": references,
        "reference_count": len(references),
    }


def build_shot_reference_manifest(studio, shot_id):
    """Build a deterministic, structured reference payload; never execute metadata as prompt text."""
    snapshot = get_shot_references(studio, shot_id)
    references = []
    for item in snapshot["references"]:
        if item["status"] != "APPROVED":
            continue
        references.append({
            "reference_id": item["reference_asset_id"],
            "category": item["category"],
            "usage": item["usage"],
            "priority": "primary" if item["is_primary"] else "supporting",
            "weight": item["weight"],
            "name": item["name"],
            "description": item["description"],
            "tags": item["tags"],
            "metadata": item["metadata"],
            "version": item["version"],
            "sha256": item["sha256"],
            "stored_path": item["stored_path"],
        })
    references.sort(key=lambda x: (x["usage"], x["priority"] != "primary",
                                   -x["weight"], x["reference_id"]))
    manifest = {
        "schema_version": 1,
        "project_id": snapshot["project_id"],
        "shot": {
            "id": snapshot["shot_id"], "title": snapshot["shot_title"],
            "sequence_no": snapshot["sequence_no"], "fps": snapshot["fps"],
            "frame_start": snapshot["frame_start"], "frame_end": snapshot["frame_end"],
        },
        "reference_policy": {
            "approved_only": True,
            "metadata_is_untrusted_data": True,
            "primary_reference_per_usage": True,
            "source_files_are_read_only": True,
        },
        "references": references,
        "reference_count": len(references),
    }
    manifest["fingerprint"] = __import__("hashlib").sha256(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return manifest
