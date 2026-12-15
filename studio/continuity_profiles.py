"""Project-scoped reusable reference profiles for cross-Shot continuity."""
from __future__ import annotations

import hashlib
import json

from .shot_references import USAGE_CATEGORY, ShotReferenceError
from .util import log_event, now, uid


class ContinuityProfileError(ValueError):
    pass


def _profile(studio, profile_id):
    row = studio.db.one("SELECT * FROM continuity_profiles WHERE id=?", (profile_id,))
    if not row:
        raise ContinuityProfileError("Continuity profile not found")
    return row


def _assert_expected_profile_revision(connection, profile_id, expected_revision):
    """Reject a stale caller before mutating a profile (optimistic concurrency)."""
    if expected_revision is None:
        return
    if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
        raise ContinuityProfileError("expected_revision must be a positive integer")
    current = connection.execute(
        "SELECT COALESCE(MAX(revision),0) FROM continuity_profile_revisions WHERE profile_id=?",
        (profile_id,),
    ).fetchone()[0]
    if current != expected_revision:
        raise ContinuityProfileError(
            "Stale continuity profile revision: expected %s, current is %s; reload history and retry"
            % (expected_revision, current)
        )


def _record_profile_revision(studio, profile_id, reason, connection=None):
    """Persist a deterministic, immutable snapshot of the profile's current state.

    An optional caller-owned connection lets asset lifecycle changes and their
    corresponding profile revisions commit atomically.
    """
    def write_revision(con):
        profile_row = con.execute(
            "SELECT * FROM continuity_profiles WHERE id=?", (profile_id,)
        ).fetchone()
        if not profile_row:
            raise ContinuityProfileError("Continuity profile not found")
        profile = dict(profile_row)
        references = [
            dict(row) for row in con.execute(
                """SELECT e.reference_asset_id,e.category,e.usage,e.is_primary,e.weight,e.notes,
                          a.name,a.version,a.sha256,a.size_bytes,a.status
                   FROM continuity_profile_references e
                   JOIN reference_assets a ON a.id=e.reference_asset_id
                   WHERE e.profile_id=?
                   ORDER BY e.usage,e.is_primary DESC,e.weight DESC,e.reference_asset_id""",
                (profile_id,),
            ).fetchall()
        ]
        for reference in references:
            reference["is_primary"] = bool(reference["is_primary"])
        snapshot = {
            "profile_id": profile_id,
            "project_id": profile["project_id"],
            "name": profile["name"],
            "description": profile["description"],
            "references": references,
        }
        snapshot_json = json.dumps(
            snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )
        digest = hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()
        revision = con.execute(
            "SELECT COALESCE(MAX(revision),0)+1 FROM continuity_profile_revisions WHERE profile_id=?",
            (profile_id,),
        ).fetchone()[0]
        con.execute(
            """INSERT INTO continuity_profile_revisions
               (profile_id,revision,reason,snapshot_json,snapshot_sha256,created_at)
               VALUES(?,?,?,?,?,?)""",
            (profile_id, revision, reason, snapshot_json, digest, now()),
        )
        return {"profile_id": profile_id, "revision": revision, "snapshot_sha256": digest}

    if connection is not None:
        return write_revision(connection)
    with studio.db.connect() as con:
        return write_revision(con)

def list_continuity_profile_revisions(studio, profile_id):
    _profile(studio, profile_id)
    rows = studio.db.rows(
        """SELECT revision,reason,snapshot_sha256,created_at
           FROM continuity_profile_revisions WHERE profile_id=? ORDER BY revision""",
        (profile_id,),
    )
    return {"profile_id": profile_id, "revisions": rows, "revision_count": len(rows)}


def get_continuity_profile_revision(studio, profile_id, revision):
    _profile(studio, profile_id)
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise ContinuityProfileError("revision must be a positive integer")
    row = studio.db.one(
        """SELECT revision,reason,snapshot_json,snapshot_sha256,created_at
           FROM continuity_profile_revisions WHERE profile_id=? AND revision=?""",
        (profile_id, revision),
    )
    if not row:
        raise ContinuityProfileError("Continuity profile revision not found")
    actual = hashlib.sha256(row["snapshot_json"].encode("utf-8")).hexdigest()
    if actual != row["snapshot_sha256"]:
        raise ContinuityProfileError("Continuity profile revision integrity check failed")
    return {
        "profile_id": profile_id, "revision": row["revision"], "reason": row["reason"],
        "snapshot": json.loads(row["snapshot_json"]),
        "snapshot_sha256": row["snapshot_sha256"], "created_at": row["created_at"],
        "integrity": "VERIFIED",
    }



def diff_continuity_profile_revisions(studio, profile_id, from_revision, to_revision):
    """Return a deterministic, read-only field-level diff between two verified revisions."""
    before = get_continuity_profile_revision(studio, profile_id, from_revision)
    after = get_continuity_profile_revision(studio, profile_id, to_revision)
    old_snapshot, new_snapshot = before["snapshot"], after["snapshot"]

    profile_changes = {}
    for field in ("name", "description"):
        old_value, new_value = old_snapshot.get(field), new_snapshot.get(field)
        if old_value != new_value:
            profile_changes[field] = {"from": old_value, "to": new_value}

    old_refs = {item["reference_asset_id"]: item
                for item in old_snapshot.get("references", [])}
    new_refs = {item["reference_asset_id"]: item
                for item in new_snapshot.get("references", [])}
    added_ids = sorted(set(new_refs) - set(old_refs))
    removed_ids = sorted(set(old_refs) - set(new_refs))
    changed = []
    for asset_id in sorted(set(old_refs) & set(new_refs)):
        fields = {}
        old_item, new_item = old_refs[asset_id], new_refs[asset_id]
        for field in sorted(set(old_item) | set(new_item)):
            old_value, new_value = old_item.get(field), new_item.get(field)
            if old_value != new_value:
                fields[field] = {"from": old_value, "to": new_value}
        if fields:
            changed.append({"reference_asset_id": asset_id, "changes": fields})

    return {
        "profile_id": profile_id,
        "from_revision": from_revision,
        "to_revision": to_revision,
        "from_sha256": before["snapshot_sha256"],
        "to_sha256": after["snapshot_sha256"],
        "integrity": "VERIFIED",
        "profile_changes": profile_changes,
        "added": [new_refs[asset_id] for asset_id in added_ids],
        "removed": [old_refs[asset_id] for asset_id in removed_ids],
        "changed": changed,
        "change_count": len(profile_changes) + len(added_ids) + len(removed_ids) + len(changed),
        "status": "DIFF",
    }



def restore_continuity_profile_revision(studio, profile_id, revision, expected_revision=None):
    """Restore a verified revision as a new current state; never rewrite history.

    Restore is all-or-nothing. Every referenced asset must still exist in the
    same project, remain APPROVED, and match the version/hash captured by the
    selected revision. This prevents silently substituting a newer asset file.
    """
    verified = get_continuity_profile_revision(studio, profile_id, revision)
    snapshot = verified["snapshot"]
    if snapshot.get("profile_id") != profile_id:
        raise ContinuityProfileError("Revision snapshot profile does not match")
    references = snapshot.get("references")
    if not isinstance(references, list):
        raise ContinuityProfileError("Revision snapshot references are invalid")
    profile_row = _profile(studio, profile_id)
    if snapshot.get("project_id") != profile_row["project_id"]:
        raise ContinuityProfileError("Revision snapshot project does not match")

    seen_assets, primary_by_usage, normalized = set(), set(), []
    for item in references:
        if not isinstance(item, dict):
            raise ContinuityProfileError("Revision contains an invalid reference entry")
        asset_id = item.get("reference_asset_id")
        usage, category = item.get("usage"), item.get("category")
        primary, weight, notes = item.get("is_primary"), item.get("weight"), item.get("notes")
        if not isinstance(asset_id, str) or not asset_id or asset_id in seen_assets:
            raise ContinuityProfileError("Revision contains a missing or duplicate asset ID")
        seen_assets.add(asset_id)
        if usage not in USAGE_CATEGORY or USAGE_CATEGORY[usage] != category:
            raise ContinuityProfileError("Revision contains an invalid reference usage/category")
        if not isinstance(primary, bool):
            raise ContinuityProfileError("Revision contains an invalid primary flag")
        if isinstance(weight, bool) or not isinstance(weight, int) or not 1 <= weight <= 100:
            raise ContinuityProfileError("Revision contains an invalid reference weight")
        if not isinstance(notes, str) or len(notes) > 1000:
            raise ContinuityProfileError("Revision contains invalid reference notes")
        if primary:
            if usage in primary_by_usage:
                raise ContinuityProfileError("Revision contains multiple primary references for one usage")
            primary_by_usage.add(usage)
        normalized.append(item)

    timestamp = now()
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            _assert_expected_profile_revision(con, profile_id, expected_revision)
            current = con.execute(
                "SELECT * FROM continuity_profiles WHERE id=?", (profile_id,)
            ).fetchone()
            if not current or current["project_id"] != snapshot["project_id"]:
                raise ContinuityProfileError("Continuity profile changed or no longer exists")
            for item in normalized:
                asset = con.execute(
                    "SELECT project_id,category,status,version,sha256 FROM reference_assets WHERE id=?",
                    (item["reference_asset_id"],),
                ).fetchone()
                if not asset:
                    raise ContinuityProfileError(
                        "Cannot restore: reference asset is missing: " + item["reference_asset_id"]
                    )
                if asset["project_id"] != current["project_id"]:
                    raise ContinuityProfileError("Cannot restore a reference from another project")
                if asset["category"] != item["category"]:
                    raise ContinuityProfileError("Cannot restore: reference asset category changed")
                if asset["status"] != "APPROVED" or item.get("status") != "APPROVED":
                    raise ContinuityProfileError(
                        "Cannot restore: every historical reference must still be APPROVED"
                    )
                if asset["version"] != item.get("version") or asset["sha256"] != item.get("sha256"):
                    raise ContinuityProfileError(
                        "Cannot restore: reference asset version/hash no longer matches revision"
                    )
            con.execute(
                "UPDATE continuity_profiles SET name=?,description=?,updated_at=? WHERE id=?",
                (snapshot.get("name"), snapshot.get("description", ""), timestamp, profile_id),
            )
            con.execute("DELETE FROM continuity_profile_references WHERE profile_id=?", (profile_id,))
            for item in normalized:
                con.execute(
                    """INSERT INTO continuity_profile_references
                    (id,profile_id,project_id,reference_asset_id,category,usage,is_primary,
                     weight,notes,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (uid("cpref"), profile_id, current["project_id"],
                     item["reference_asset_id"], item["category"], item["usage"],
                     int(item["is_primary"]), item["weight"], item["notes"], timestamp, timestamp),
                )
            recorded = _record_profile_revision(
                studio, profile_id, "restored_from_revision:" + str(revision), connection=con
            )
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise ContinuityProfileError(
                "Cannot restore: the historical profile name conflicts with another profile"
            ) from None
        raise
    log_event(
        studio.db, "ASSET", "user", "continuity_profile_revision_restored",
        "continuity_profile", profile_id,
        {"source_revision": revision, "new_revision": recorded["revision"],
         "reference_count": len(normalized)},
    )
    return {
        "status": "RESTORED", "profile_id": profile_id,
        "source_revision": revision, "new_revision": recorded["revision"],
        "snapshot_sha256": recorded["snapshot_sha256"],
        "reference_count": len(normalized),
    }

def create_continuity_profile(studio, project_id, name, description=""):
    if not studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
        raise ContinuityProfileError("Project not found")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
        raise ContinuityProfileError("name must contain 1-160 characters")
    if not isinstance(description, str) or len(description) > 2000:
        raise ContinuityProfileError("description must be a string of at most 2000 characters")
    profile_id, timestamp = uid("cprof"), now()
    try:
        with studio.db.connect() as con:
            con.execute(
                """INSERT INTO continuity_profiles
                (id,project_id,name,description,created_at,updated_at)
                VALUES(?,?,?,?,?,?)""",
                (profile_id, project_id, name.strip(), description, timestamp, timestamp),
            )
            _record_profile_revision(studio, profile_id, "profile_created", connection=con)
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise ContinuityProfileError("A profile with this name already exists in the project") from None
        raise
    log_event(studio.db, "ASSET", "user", "continuity_profile_created",
              "continuity_profile", profile_id, {"project_id": project_id, "name": name.strip()})
    return get_continuity_profile(studio, profile_id)


def create_continuity_profile_from_shot(studio, shot_id, name, description=""):
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ContinuityProfileError("Shot not found")
    from .shot_references import get_shot_references
    refs = get_shot_references(studio, shot_id)["references"]
    approved = [item for item in refs if item["status"] == "APPROVED"]
    if not approved:
        raise ContinuityProfileError("Shot has no approved references to capture")
    profile = create_continuity_profile(studio, shot["project_id"], name, description)
    try:
        for item in approved:
            add_continuity_profile_reference(
                studio, profile["id"], item["reference_asset_id"], item["usage"],
                item["is_primary"], item["weight"], item["notes"],
            )
    except Exception:
        delete_continuity_profile(studio, profile["id"])
        raise
    return get_continuity_profile(studio, profile["id"])


def add_continuity_profile_reference(studio, profile_id, asset_id, usage=None,
                                     is_primary=False, weight=100, notes="", expected_revision=None):
    if not isinstance(is_primary, bool):
        raise ContinuityProfileError("is_primary must be a boolean")
    if isinstance(weight, bool) or not isinstance(weight, int) or not 1 <= weight <= 100:
        raise ContinuityProfileError("weight must be an integer from 1 to 100")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise ContinuityProfileError("notes must be a string of at most 1000 characters")
    profile = _profile(studio, profile_id)
    asset = studio.db.one("SELECT * FROM reference_assets WHERE id=?", (asset_id,))
    if not asset:
        raise ContinuityProfileError("Reference asset not found")
    if asset["project_id"] != profile["project_id"]:
        raise ContinuityProfileError("Profile and reference asset must belong to the same project")
    expected = {value: key for key, value in USAGE_CATEGORY.items()}
    usage = usage or expected.get(asset["category"])
    if usage not in USAGE_CATEGORY or USAGE_CATEGORY[usage] != asset["category"]:
        raise ContinuityProfileError("usage does not match the reference asset category")
    if asset["status"] != "APPROVED":
        raise PermissionError("Only APPROVED reference assets can be added to a profile")
    entry_id, timestamp = uid("cpref"), now()
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            _assert_expected_profile_revision(con, profile_id, expected_revision)
            con.execute(
                """INSERT INTO continuity_profile_references
                (id,profile_id,project_id,reference_asset_id,category,usage,is_primary,
                 weight,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (entry_id, profile_id, profile["project_id"], asset_id, asset["category"],
                 usage, int(is_primary), weight, notes, timestamp, timestamp),
            )
            con.execute("UPDATE continuity_profiles SET updated_at=? WHERE id=?",
                        (timestamp, profile_id))
            _record_profile_revision(
                studio, profile_id, "reference_added:" + asset_id, connection=con
            )
    except Exception as exc:
        if "UNIQUE" in str(exc).upper():
            raise ContinuityProfileError("Reference already exists or primary already set for this usage") from None
        if "same-project approved asset" in str(exc):
            raise PermissionError("Only same-project APPROVED references can be profiled") from None
        raise
    log_event(studio.db, "ASSET", "user", "continuity_profile_reference_added",
              "continuity_profile", profile_id,
              {"reference_asset_id": asset_id, "usage": usage, "is_primary": is_primary})
    return get_continuity_profile(studio, profile_id)


def remove_continuity_profile_reference(studio, profile_id, asset_id, expected_revision=None):
    _profile(studio, profile_id)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        _assert_expected_profile_revision(con, profile_id, expected_revision)
        cur = con.execute(
            "DELETE FROM continuity_profile_references WHERE profile_id=? AND reference_asset_id=?",
            (profile_id, asset_id),
        )
        if not cur.rowcount:
            raise ContinuityProfileError("Profile reference not found")
        con.execute("UPDATE continuity_profiles SET updated_at=? WHERE id=?",
                    (now(), profile_id))
        _record_profile_revision(
            studio, profile_id, "reference_removed:" + asset_id, connection=con
        )
    log_event(studio.db, "ASSET", "user", "continuity_profile_reference_removed",
              "continuity_profile", profile_id, {"reference_asset_id": asset_id})
    return get_continuity_profile(studio, profile_id)


def delete_continuity_profile(studio, profile_id):
    _profile(studio, profile_id)
    with studio.db.connect() as con:
        con.execute("DELETE FROM continuity_profiles WHERE id=?", (profile_id,))
    log_event(studio.db, "ASSET", "user", "continuity_profile_deleted",
              "continuity_profile", profile_id, {})
    return {"status": "DELETED", "profile_id": profile_id}


def get_continuity_profile(studio, profile_id):
    profile = _profile(studio, profile_id)
    entries = studio.db.rows(
        """SELECT e.id AS entry_id,e.reference_asset_id,e.category,e.usage,e.is_primary,
                  e.weight,e.notes,e.created_at,a.name,a.description,a.status,a.version,
                  a.sha256,a.stored_path,a.size_bytes
           FROM continuity_profile_references e
           JOIN reference_assets a ON a.id=e.reference_asset_id
           WHERE e.profile_id=? ORDER BY e.usage,e.is_primary DESC,e.weight DESC,a.name""",
        (profile_id,),
    )
    for entry in entries:
        entry["is_primary"] = bool(entry["is_primary"])
        entry["currently_usable"] = entry["status"] == "APPROVED"
    return {**profile, "references": entries, "reference_count": len(entries),
            "approved_reference_count": sum(1 for x in entries if x["currently_usable"])}


def list_continuity_profiles(studio, project_id):
    if not studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
        raise ContinuityProfileError("Project not found")
    rows = studio.db.rows(
        """SELECT p.*,(SELECT COUNT(*) FROM continuity_profile_references e
                         WHERE e.profile_id=p.id) AS reference_count
           FROM continuity_profiles p WHERE p.project_id=? ORDER BY p.name,p.id""",
        (project_id,),
    )
    return rows


def preview_continuity_profile_application(studio, profile_id, shot_id, replace_primary=False):
    """Return a read-only application plan; do not write bindings or audit events."""
    if not isinstance(replace_primary, bool):
        raise ContinuityProfileError("replace_primary must be a boolean")
    profile = _profile(studio, profile_id)
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ContinuityProfileError("Shot not found")
    if shot["project_id"] != profile["project_id"]:
        raise ContinuityProfileError("Profile and Shot must belong to the same project")
    entries = studio.db.rows(
        """SELECT e.reference_asset_id,e.category,e.usage,e.is_primary,e.weight,
                  a.status AS asset_status,a.project_id AS asset_project_id
           FROM continuity_profile_references e
           LEFT JOIN reference_assets a ON a.id=e.reference_asset_id
           WHERE e.profile_id=? ORDER BY e.usage,e.is_primary DESC,e.weight DESC,e.reference_asset_id""",
        (profile_id,),
    )
    result = {"status": "PREVIEW", "profile_id": profile_id, "shot_id": shot_id,
              "to_add": [], "to_promote": [], "already_bound": [], "unavailable": [],
              "primary_conflicts": [], "primary_replacements": [], "replace_primary": replace_primary}
    for entry in entries:
        asset_id = entry["reference_asset_id"]
        if (entry["asset_status"] != "APPROVED"
                or entry["asset_project_id"] != profile["project_id"]):
            result["unavailable"].append(asset_id)
            continue
        existing = studio.db.one(
            "SELECT id,is_primary FROM shot_reference_assets WHERE shot_id=? AND reference_asset_id=?",
            (shot_id, asset_id),
        )
        if existing:
            if entry["is_primary"] and replace_primary and not existing["is_primary"]:
                result["to_promote"].append(asset_id)
                current_primary = studio.db.one(
                    "SELECT reference_asset_id FROM shot_reference_assets WHERE shot_id=? AND usage=? AND is_primary=1",
                    (shot_id, entry["usage"]),
                )
                if current_primary:
                    result["primary_replacements"].append({
                        "usage": entry["usage"],
                        "demoted_reference_asset_id": current_primary["reference_asset_id"],
                        "promoted_reference_asset_id": asset_id,
                    })
            else:
                result["already_bound"].append(asset_id)
            continue
        if entry["is_primary"]:
            current_primary = studio.db.one(
                "SELECT reference_asset_id FROM shot_reference_assets WHERE shot_id=? AND usage=? AND is_primary=1",
                (shot_id, entry["usage"]),
            )
            if current_primary and not replace_primary:
                result["primary_conflicts"].append({
                    "usage": entry["usage"],
                    "kept_reference_asset_id": current_primary["reference_asset_id"],
                    "added_as_supporting": asset_id,
                })
            elif current_primary and replace_primary:
                result["primary_replacements"].append({
                    "usage": entry["usage"],
                    "demoted_reference_asset_id": current_primary["reference_asset_id"],
                    "promoted_reference_asset_id": asset_id,
                })
        result["to_add"].append(asset_id)
    result["change_count"] = len(result["to_add"]) + len(result["to_promote"])
    return result


def apply_continuity_profile(studio, profile_id, shot_id, replace_primary=False):
    if not isinstance(replace_primary, bool):
        raise ContinuityProfileError("replace_primary must be a boolean")
    profile = _profile(studio, profile_id)
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ContinuityProfileError("Shot not found")
    if shot["project_id"] != profile["project_id"]:
        raise ContinuityProfileError("Profile and Shot must belong to the same project")
    entries = studio.db.rows(
        """SELECT e.*,a.status AS asset_status,a.version AS asset_version,
                  a.sha256 AS asset_sha256,a.stored_path AS asset_path
           FROM continuity_profile_references e
           JOIN reference_assets a ON a.id=e.reference_asset_id
           WHERE e.profile_id=? ORDER BY e.usage,e.is_primary DESC,e.weight DESC,e.reference_asset_id""",
        (profile_id,),
    )
    result = {"profile_id": profile_id, "shot_id": shot_id, "added": [],
              "promoted": [], "already_bound": [], "unavailable": [],
              "primary_conflicts": []}
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        current_shot = con.execute("SELECT project_id FROM shots WHERE id=?", (shot_id,)).fetchone()
        current_profile = con.execute(
            "SELECT project_id FROM continuity_profiles WHERE id=?", (profile_id,)
        ).fetchone()
        if not current_shot or not current_profile or current_shot["project_id"] != current_profile["project_id"]:
            raise ContinuityProfileError("Profile/Shot relationship changed; retry")
        for entry in entries:
            asset = con.execute(
                "SELECT status,project_id,category FROM reference_assets WHERE id=?",
                (entry["reference_asset_id"],),
            ).fetchone()
            if not asset or asset["status"] != "APPROVED" or asset["project_id"] != profile["project_id"]:
                result["unavailable"].append(entry["reference_asset_id"])
                continue
            existing = con.execute(
                "SELECT id,is_primary FROM shot_reference_assets WHERE shot_id=? AND reference_asset_id=?",
                (shot_id, entry["reference_asset_id"]),
            ).fetchone()
            if existing:
                if entry["is_primary"] and replace_primary and not existing["is_primary"]:
                    con.execute(
                        "UPDATE shot_reference_assets SET is_primary=0,updated_at=? WHERE shot_id=? AND usage=? AND is_primary=1",
                        (now(), shot_id, entry["usage"]),
                    )
                    con.execute(
                        "UPDATE shot_reference_assets SET is_primary=1,updated_at=? WHERE id=?",
                        (now(), existing["id"]),
                    )
                    result["promoted"].append(entry["reference_asset_id"])
                else:
                    result["already_bound"].append(entry["reference_asset_id"])
                continue
            primary = bool(entry["is_primary"])
            if primary:
                current_primary = con.execute(
                    "SELECT reference_asset_id FROM shot_reference_assets WHERE shot_id=? AND usage=? AND is_primary=1",
                    (shot_id, entry["usage"]),
                ).fetchone()
                if current_primary and not replace_primary:
                    primary = False
                    result["primary_conflicts"].append({
                        "usage": entry["usage"],
                        "kept_reference_asset_id": current_primary["reference_asset_id"],
                        "added_as_supporting": entry["reference_asset_id"],
                    })
                elif current_primary and replace_primary:
                    con.execute(
                        "UPDATE shot_reference_assets SET is_primary=0,updated_at=? WHERE shot_id=? AND usage=? AND is_primary=1",
                        (now(), shot_id, entry["usage"]),
                    )
            binding_id, timestamp = uid("sref"), now()
            con.execute(
                """INSERT INTO shot_reference_assets
                (id,shot_id,project_id,reference_asset_id,category,usage,is_primary,weight,
                 notes,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (binding_id, shot_id, profile["project_id"], entry["reference_asset_id"],
                 entry["category"], entry["usage"], int(primary), entry["weight"],
                 entry["notes"], timestamp, timestamp),
            )
            result["added"].append(entry["reference_asset_id"])
    log_event(studio.db, "ASSET", "user", "continuity_profile_applied",
              "continuity_profile", profile_id,
              {"shot_id": shot_id, "added": result["added"],
               "promoted": result["promoted"],
               "already_bound": result["already_bound"],
               "unavailable": result["unavailable"],
               "replace_primary": replace_primary})
    result["status"] = "APPLIED"
    result["reference_count"] = len(result["added"])
    return result
