"""Safe OpenToonz raster-sequence staging packages.

This bridge stages numbered raster frames inside an existing OpenToonz project's
+extras folder and emits a reviewed Xsheet mapping plan. It does not edit .tnz
XML or claim that a level has been exposed until the user confirms the GUI step.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import uuid
from pathlib import Path

from .frames import image_dimensions
from .opentoonz_scene import inspect_scene, create_mapping_plan
from .util import log_event, now, sha256_file


class OpenToonzPackageError(ValueError):
    pass


SUPPORTED_OPENTOONZ_RASTER_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"
}
BLOCKING_PROJECT_STATES = {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}


def _within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _safe_level_name(value: str) -> str:
    name = re.sub(r"\s+", "_", str(value or "").strip())
    if not name or name in {".", ".."} or not re.fullmatch(r"[\w.-]{1,80}", name, re.UNICODE):
        raise OpenToonzPackageError(
            "level_name must be 1-80 letters, numbers, dots, dashes or underscores"
        )
    if name.startswith(".") or ".." in name:
        raise OpenToonzPackageError("level_name must not begin with a dot or contain '..'")
    windows_device_names = {
        "CON", "PRN", "AUX", "NUL",
        *{f"COM{index}" for index in range(1, 10)},
        *{f"LPT{index}" for index in range(1, 10)},
    }
    if name.split(".", 1)[0].upper() in windows_device_names:
        raise OpenToonzPackageError("level_name uses a reserved Windows device name")
    return name


def _read_batch_manifest(batch: dict) -> tuple[Path, dict]:
    path = Path(batch["manifest_path"]).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid frame batch manifest: {exc}") from exc
    if manifest.get("batch_id") and manifest["batch_id"] != batch["id"]:
        raise OpenToonzPackageError("Frame batch manifest ID does not match database record")
    return path, manifest


def _verify_ai_inbetween_snapshot(studio, batch: dict,
                                   source_manifest: dict) -> dict | None:
    origin = source_manifest.get("batch_origin") or {}
    if origin.get("kind") != "AI_INBETWEEN_SNAPSHOT":
        return None
    from .frameops import _ensure_schema
    _ensure_schema(studio)
    job_id = str(origin.get("job_id") or "")
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if (not job or job["status"] != "APPROVED"
            or job["project_id"] != batch["project_id"]
            or job["shot_id"] != batch["shot_id"]
            or int(job["start_frame"]) != int(batch["frame_start"])
            or int(job["end_frame"]) != int(batch["frame_end"])
            or job["source_start_sha256"] != origin.get("source_start_sha256")
            or job["source_end_sha256"] != origin.get("source_end_sha256")):
        raise OpenToonzPackageError("AI in-between snapshot no longer matches its approved source job")
    if (origin.get("provider") != job["provider"]
            or origin.get("model") != job["model"]
            or origin.get("source_start_frame") != int(job["start_frame"])
            or origin.get("source_end_frame") != int(job["end_frame"])):
        raise OpenToonzPackageError("AI in-between snapshot provenance does not match the job metadata")
    checkpoints = studio.db.rows(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no",
        (job_id,),
    )
    expected = list(range(int(job["start_frame"]) + 1, int(job["end_frame"])))
    if ([int(row["frame_no"]) for row in checkpoints] != expected
            or any(row["status"] != "APPROVED" for row in checkpoints)):
        raise OpenToonzPackageError("All in-between frames must remain individually approved")
    source_frames = {
        int(item["frame_no"]): item
        for item in source_manifest.get("frames") or []
    }
    if sorted(source_frames) != list(range(int(batch["frame_start"]), int(batch["frame_end"]) + 1)):
        raise OpenToonzPackageError("AI in-between batch manifest is not a complete contiguous sequence")
    endpoint_snapshots = {
        int(job["start_frame"]): (Path(job["source_start_path"]).resolve(), job["source_start_sha256"]),
        int(job["end_frame"]): (Path(job["source_end_path"]).resolve(), job["source_end_sha256"]),
    }
    for endpoint_no, (expected_path, expected_hash) in endpoint_snapshots.items():
        endpoint = source_frames[endpoint_no]
        actual_path = Path(endpoint.get("project_path") or "").resolve()
        if (actual_path != expected_path or not actual_path.is_file()
                or endpoint.get("sha256") != expected_hash
                or sha256_file(actual_path) != expected_hash):
            raise OpenToonzPackageError(
                f"AI in-between endpoint frame {endpoint_no} changed after job creation"
            )
    for checkpoint in checkpoints:
        frame_no = int(checkpoint["frame_no"])
        item = source_frames[frame_no]
        provenance = item.get("provenance") or {}
        expected_path = Path(checkpoint["output_path"]).resolve()
        metadata_path = Path(checkpoint["metadata_path"]).resolve()
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise OpenToonzPackageError(f"AI frame {frame_no} metadata is missing or invalid") from exc
        if (metadata.get("job_id") != job_id
                or int(metadata.get("frame_no", -1)) != frame_no
                or metadata.get("output_sha256") != checkpoint["output_sha256"]
                or metadata.get("source_frames", {}).get("start_sha256") != job["source_start_sha256"]
                or metadata.get("source_frames", {}).get("end_sha256") != job["source_end_sha256"]):
            raise OpenToonzPackageError(f"AI frame {frame_no} sidecar no longer matches its source job")
        prompt_hash = hashlib.sha256(
            str(metadata.get("prompt") or "").encode("utf-8")
        ).hexdigest()
        if (provenance.get("provider") != metadata.get("provider")
                or provenance.get("model") != metadata.get("model")
                or provenance.get("request_id") != metadata.get("request_id")
                or provenance.get("prompt_sha256") != prompt_hash):
            raise OpenToonzPackageError(f"AI frame {frame_no} provider/prompt provenance was changed")
        frame_row = studio.db.one(
            "SELECT status,path,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
            (job["shot_id"], frame_no),
        )
        if (not frame_row or frame_row["status"] != "AI_DRAFT"
                or Path(frame_row["path"]).resolve() != expected_path
                or not frame_row["asset_id"]):
            raise OpenToonzPackageError(f"AI frame {frame_no} is no longer registered as an AI_DRAFT Shot frame")
        asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame_row["asset_id"],))
        if (not asset or asset["kind"] != "FRAME" or asset["status"] != "AI_DRAFT"
                or asset["locked"] or Path(asset["path"]).resolve() != expected_path
                or asset["sha256"] != checkpoint["output_sha256"]):
            raise OpenToonzPackageError(f"AI frame {frame_no} asset changed after approval")
        try:
            asset_notes = json.loads(asset["notes"] or "{}")
        except (TypeError, ValueError) as exc:
            raise OpenToonzPackageError(f"AI frame {frame_no} asset notes are invalid") from exc
        if (asset_notes.get("generated_by") != "inbetween"
                or asset_notes.get("job_id") != job_id
                or int(asset_notes.get("frame_no", -1)) != frame_no):
            raise OpenToonzPackageError(f"AI frame {frame_no} asset provenance no longer matches")
        asset_version = studio.db.one(
            "SELECT sha256,path FROM asset_versions WHERE asset_id=? AND version=1",
            (frame_row["asset_id"],),
        )
        if (not asset_version or asset_version["sha256"] != checkpoint["output_sha256"]
                or Path(asset_version["path"]).resolve() != expected_path):
            raise OpenToonzPackageError(f"AI frame {frame_no} version-1 provenance is missing or changed")
        if (provenance.get("kind") != "AI_INBETWEEN"
                or provenance.get("job_id") != job_id
                or int(provenance.get("frame_no", -1)) != frame_no
                or provenance.get("output_sha256") != checkpoint["output_sha256"]
                or Path(item.get("project_path") or "").resolve() != expected_path
                or not expected_path.is_file()
                or sha256_file(expected_path) != checkpoint["output_sha256"]
                or not metadata_path.is_file()
                or sha256_file(metadata_path) != provenance.get("metadata_sha256")):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} provenance no longer matches its approved checkpoint"
            )
    verification = studio.db.one(
        """SELECT * FROM frame_ops_jobs
           WHERE batch_id=? AND status='COMPLETED'
           ORDER BY rowid DESC LIMIT 1""",
        (batch["id"],),
    )
    if (not verification or int(verification["total_frames"]) != int(batch["frame_count"])
            or int(verification["verified_frames"]) != int(batch["frame_count"])
            or int(verification["failed_frames"]) != 0):
        raise OpenToonzPackageError(
            "Run FrameOps verification to COMPLETED before creating an OpenToonz package"
        )
    checkpoints_verified = studio.db.one(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status='VERIFIED' THEN 1 ELSE 0 END) AS verified
           FROM frame_ops_checkpoints WHERE job_id=?""",
        (verification["id"],),
    )
    if (not checkpoints_verified
            or int(checkpoints_verified["total"] or 0) != int(batch["frame_count"])
            or int(checkpoints_verified["verified"] or 0) != int(batch["frame_count"])):
        raise OpenToonzPackageError("FrameOps checkpoint verification is incomplete")
    return {"job_id": job_id, "frame_ops_job_id": verification["id"]}


def _require_ai_inbetween_frameops_transaction(con, batch: dict) -> None:
    origin = None
    manifest_path = Path(batch["manifest_path"]).expanduser().resolve()
    try:
        batch_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        origin = batch_manifest.get("batch_origin")
    except (OSError, ValueError) as exc:
        raise OpenToonzPackageError(f"Cannot re-read AI batch origin at package commit: {exc}") from exc
    if not origin or origin.get("kind") != "AI_INBETWEEN_SNAPSHOT":
        return
    job_id = str(origin.get("job_id") or "")
    current_job = con.execute(
        """SELECT status,project_id,shot_id,start_frame,end_frame,
                  source_start_sha256,source_end_sha256,provider,model
           FROM inbetween_jobs WHERE id=?""",
        (job_id,),
    ).fetchone()
    if (not current_job or current_job["status"] != "APPROVED"
            or current_job["project_id"] != batch["project_id"]
            or current_job["shot_id"] != batch["shot_id"]
            or int(current_job["start_frame"]) != int(batch["frame_start"])
            or int(current_job["end_frame"]) != int(batch["frame_end"])
            or current_job["source_start_sha256"] != origin.get("source_start_sha256")
            or current_job["source_end_sha256"] != origin.get("source_end_sha256")
            or current_job["provider"] != origin.get("provider")
            or current_job["model"] != origin.get("model")):
        raise OpenToonzPackageError(
            "AI in-between approval/source state changed before package registration"
        )
    current_frames = con.execute(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no",
        (job_id,),
    ).fetchall()
    expected_frames = list(range(int(current_job["start_frame"]) + 1,
                                 int(current_job["end_frame"])))
    if ([int(row["frame_no"]) for row in current_frames] != expected_frames
            or any(row["status"] != "APPROVED" for row in current_frames)):
        raise OpenToonzPackageError(
            "AI in-between frame approvals changed before package registration"
        )
    manifest_frames = {
        int(item["frame_no"]): item for item in batch_manifest.get("frames") or []
    }
    if sorted(manifest_frames) != list(range(int(batch["frame_start"]), int(batch["frame_end"]) + 1)):
        raise OpenToonzPackageError("AI snapshot frame range changed before package registration")
    for checkpoint in current_frames:
        frame_no = int(checkpoint["frame_no"])
        snapshot = manifest_frames[frame_no]
        provenance = snapshot.get("provenance") or {}
        if (provenance.get("kind") != "AI_INBETWEEN"
                or provenance.get("job_id") != job_id
                or provenance.get("output_sha256") != checkpoint["output_sha256"]):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} snapshot provenance changed before package registration"
            )
        output_path = Path(checkpoint["output_path"]).expanduser().resolve()
        metadata_path = Path(checkpoint["metadata_path"]).expanduser().resolve()
        if (Path(snapshot.get("project_path") or "").expanduser().resolve() != output_path
                or not output_path.is_file()
                or sha256_file(output_path) != checkpoint["output_sha256"]
                or not metadata_path.is_file()
                or sha256_file(metadata_path) != provenance.get("metadata_sha256")):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} artifacts changed before package registration"
            )
        try:
            sidecar = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise OpenToonzPackageError(
                f"AI frame {frame_no} metadata became invalid before package registration"
            ) from exc
        if (sidecar.get("job_id") != job_id
                or int(sidecar.get("frame_no", -1)) != frame_no
                or sidecar.get("output_sha256") != checkpoint["output_sha256"]
                or sidecar.get("source_frames", {}).get("start_sha256") != current_job["source_start_sha256"]
                or sidecar.get("source_frames", {}).get("end_sha256") != current_job["source_end_sha256"]):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} metadata changed before package registration"
            )
        frame_row = con.execute(
            "SELECT status,path,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
            (batch["shot_id"], frame_no),
        ).fetchone()
        if (not frame_row or frame_row["status"] != "AI_DRAFT"
                or Path(frame_row["path"]).expanduser().resolve() != output_path
                or not frame_row["asset_id"]):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} Shot registration changed before package registration"
            )
        asset = con.execute(
            "SELECT kind,path,status,locked,sha256,notes FROM assets WHERE id=?",
            (frame_row["asset_id"],),
        ).fetchone()
        if (not asset or asset["kind"] != "FRAME" or asset["status"] != "AI_DRAFT"
                or asset["locked"] or Path(asset["path"]).expanduser().resolve() != output_path
                or asset["sha256"] != checkpoint["output_sha256"]):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} asset changed before package registration"
            )
        try:
            notes = json.loads(asset["notes"] or "{}")
        except (TypeError, ValueError) as exc:
            raise OpenToonzPackageError(
                f"AI frame {frame_no} asset provenance became invalid before package registration"
            ) from exc
        if (notes.get("generated_by") != "inbetween"
                or notes.get("job_id") != job_id
                or int(notes.get("frame_no", -1)) != frame_no):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} asset lineage changed before package registration"
            )
        version = con.execute(
            "SELECT path,sha256 FROM asset_versions WHERE asset_id=? AND version=1",
            (frame_row["asset_id"],),
        ).fetchone()
        if (not version or version["sha256"] != checkpoint["output_sha256"]
                or Path(version["path"]).expanduser().resolve() != output_path):
            raise OpenToonzPackageError(
                f"AI frame {frame_no} version history changed before package registration"
            )
    verification = con.execute(
        """SELECT * FROM frame_ops_jobs
           WHERE batch_id=? AND status='COMPLETED'
           ORDER BY rowid DESC LIMIT 1""",
        (batch["id"],),
    ).fetchone()
    if (not verification or int(verification["total_frames"]) != int(batch["frame_count"])
            or int(verification["verified_frames"]) != int(batch["frame_count"])
            or int(verification["failed_frames"]) != 0):
        raise OpenToonzPackageError(
            "FrameOps verification state changed; complete verification before package commit"
        )
    counts = con.execute(
        """SELECT COUNT(*) AS total,
                  SUM(CASE WHEN status='VERIFIED' THEN 1 ELSE 0 END) AS verified
           FROM frame_ops_checkpoints WHERE job_id=?""",
        (verification["id"],),
    ).fetchone()
    if (int(counts["total"] or 0) != int(batch["frame_count"])
            or int(counts["verified"] or 0) != int(batch["frame_count"])):
        raise OpenToonzPackageError("FrameOps verification checkpoints changed before package commit")


def _verify_package_files(package_dir: Path, manifest: dict) -> list[dict]:
    items = manifest.get("frames")
    if not isinstance(items, list) or not items:
        raise OpenToonzPackageError("OpenToonz package manifest has no frames")
    checked = []
    for item in items:
        relative = Path(item.get("relative_path") or "")
        if relative.is_absolute() or ".." in relative.parts:
            raise OpenToonzPackageError("Package frame path is not a safe relative path")
        path = (package_dir / relative).resolve()
        if not _within(path, package_dir):
            raise OpenToonzPackageError("Package frame resolves outside its package directory")
        if not path.is_file():
            raise FileNotFoundError(path)
        digest = sha256_file(path)
        if digest != item.get("sha256"):
            raise OpenToonzPackageError(f"Package frame SHA-256 mismatch: {relative}")
        width, height = image_dimensions(path)
        if (width, height) != (int(item["width"]), int(item["height"])):
            raise OpenToonzPackageError(f"Package frame dimensions changed: {relative}")
        checked.append({"frame_no": int(item["frame_no"]), "path": str(path), "sha256": digest})
    return checked


def create_opentoonz_import_package(
    studio,
    batch_id: str,
    scene_path: str | Path,
    opentoonz_project_root: str | Path,
    level_name: str,
    column_index: int = 1,
    start_row: int = 1,
) -> dict:
    """Copy an imported frame batch into an OpenToonz project's +extras folder."""
    level_name = _safe_level_name(level_name)
    if int(column_index) < 1:
        raise OpenToonzPackageError("column_index must be >= 1")
    if int(start_row) < 1:
        raise OpenToonzPackageError("start_row must be >= 1")

    batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (batch_id,))
    if not batch:
        raise OpenToonzPackageError("Frame batch not found")
    if batch["status"] != "IMPORTED":
        raise OpenToonzPackageError("Only an IMPORTED frame batch can be staged for OpenToonz")
    project = studio.db.one("SELECT * FROM projects WHERE id=?", (batch["project_id"],))
    if not project:
        raise OpenToonzPackageError("Source Studio project was not found")
    if project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    shot = studio.db.one(
        "SELECT * FROM shots WHERE id=? AND project_id=?", (batch["shot_id"], batch["project_id"])
    )
    if not shot:
        raise OpenToonzPackageError("Source Shot was not found")
    if (shot["fps"], shot["frame_start"], shot["frame_end"]) != (
        batch["fps"], batch["frame_start"], batch["frame_end"]
    ):
        raise OpenToonzPackageError("Shot metadata no longer matches this imported frame batch")

    scene_file = Path(scene_path).expanduser().resolve()
    if not scene_file.is_file() or scene_file.suffix.lower() != ".tnz":
        raise OpenToonzPackageError("scene_path must point to an existing OpenToonz .tnz file")
    inspect_scene(scene_file)
    scene_hash = sha256_file(scene_file)

    project_root = Path(opentoonz_project_root).expanduser().resolve()
    if not project_root.is_dir():
        raise NotADirectoryError(project_root)
    if not _within(scene_file, project_root):
        raise OpenToonzPackageError(
            "Scene file must be inside the selected OpenToonz project root"
        )
    extras_dir = project_root / "+extras"
    if extras_dir.is_symlink() or not extras_dir.is_dir():
        raise OpenToonzPackageError(
            "The selected OpenToonz project must already contain a real +extras directory"
        )

    source_manifest_path, source_manifest = _read_batch_manifest(batch)
    snapshot_provenance = _verify_ai_inbetween_snapshot(studio, batch, source_manifest)
    items = sorted(source_manifest.get("frames") or [], key=lambda item: int(item["frame_no"]))
    expected_numbers = list(range(int(batch["frame_start"]), int(batch["frame_end"]) + 1))
    actual_numbers = [int(item["frame_no"]) for item in items]
    if actual_numbers != expected_numbers:
        raise OpenToonzPackageError("OpenToonz sequence staging requires a complete contiguous frame batch")
    if len(items) != int(batch["frame_count"]):
        raise OpenToonzPackageError("Frame count differs from frame batch database record")

    studio_project_root = (
        studio.root / studio.config["projects_dir"] / batch["project_id"]
    ).resolve()
    verified_sources = []
    extensions = set()
    dimensions = set()
    source_rows = []
    source_asset_snapshots = {}
    for item in items:
        source = Path(item.get("project_path") or "").expanduser().resolve()
        if not _within(source, studio_project_root):
            raise OpenToonzPackageError(f"Frame source is outside Studio project storage: {source}")
        if not source.is_file():
            raise FileNotFoundError(source)
        extension = source.suffix.lower()
        if extension not in SUPPORTED_OPENTOONZ_RASTER_EXTENSIONS:
            raise OpenToonzPackageError(
                f"OpenToonz staging does not accept {extension or '(no extension)'}; "
                "use PNG, JPEG, TIFF or BMP raster frames"
            )
        digest = sha256_file(source)
        if digest != item.get("sha256"):
            raise OpenToonzPackageError(f"Source frame SHA-256 mismatch: {source.name}")
        width, height = image_dimensions(source)
        if (width, height) != (int(item["width"]), int(item["height"])):
            raise OpenToonzPackageError(f"Source frame dimensions differ from manifest: {source.name}")
        extensions.add(extension)
        dimensions.add((width, height))
        frame_row = studio.db.one(
            "SELECT id,path,width,height,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
            (batch["shot_id"], int(item["frame_no"])),
        )
        if (not frame_row or Path(frame_row["path"]).resolve() != source
                or (frame_row["width"], frame_row["height"]) != (width, height)):
            raise OpenToonzPackageError(f"Database frame row does not match source frame {item['frame_no']}")
        if frame_row["asset_id"]:
            asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame_row["asset_id"],))
            if (not asset or asset["locked"] or asset["status"] == "ARCHIVED"
                    or Path(asset["path"]).resolve() != source
                    or asset["sha256"] != digest or int(asset["version"]) < 1):
                raise OpenToonzPackageError(
                    f"Frame asset is locked, archived or no longer matches frame {item['frame_no']}"
                )
            source_asset_snapshots[asset["id"]] = {
                "path": asset["path"], "version": asset["version"],
                "sha256": asset["sha256"], "locked": asset["locked"],
                "status": asset["status"],
            }
        source_rows.append(frame_row)
        verified_sources.append((int(item["frame_no"]), source, digest, width, height, item.get("provenance", {})))
    if len(extensions) != 1:
        raise OpenToonzPackageError("All frames in an OpenToonz image sequence must use the same file extension")
    if len(dimensions) != 1:
        raise OpenToonzPackageError("All frames in an OpenToonz image sequence must have identical dimensions")

    package_id = "otz_" + uuid.uuid4().hex[:12]
    package_dir = extras_dir / f"AIAnimationStudio_{package_id}"
    staging_dir = extras_dir / f".AIAnimationStudio_{package_id}.staging"
    if package_dir.exists() or staging_dir.exists():
        raise OpenToonzPackageError("OpenToonz package destination already exists")
    staging_dir.mkdir(parents=False, exist_ok=False)
    moved_to_final = False
    registered = False
    try:
        padding = max(4, len(str(int(batch["frame_end"]))))
        extension = next(iter(extensions))
        packaged_items = []
        for frame_no, source, digest, width, height, provenance in verified_sources:
            filename = f"{level_name}.{frame_no:0{padding}d}{extension}"
            destination = staging_dir / filename
            shutil.copy2(source, destination)
            copied_hash = sha256_file(destination)
            if copied_hash != digest:
                raise OpenToonzPackageError(f"Copied frame hash mismatch: {filename}")
            copied_dimensions = image_dimensions(destination)
            if copied_dimensions != (width, height):
                raise OpenToonzPackageError(f"Copied frame dimensions mismatch: {filename}")
            packaged_items.append({
                "frame_no": frame_no,
                "relative_path": filename,
                "sha256": copied_hash,
                "width": width,
                "height": height,
                "source_filename": source.name,
                "provenance": provenance,
            })

        package_manifest = {
            "schema_version": 1,
            "package_id": package_id,
            "status": "READY_FOR_MANUAL_LOAD",
            "created_at": now(),
            "source": {
                "studio_project_id": batch["project_id"],
                "studio_project_name": project["name"],
                "shot_id": batch["shot_id"],
                "shot_title": shot["title"],
                "batch_id": batch_id,
                "batch_manifest_sha256": sha256_file(source_manifest_path),
                "source_fps": int(batch["fps"]),
                "frame_start": int(batch["frame_start"]),
                "frame_end": int(batch["frame_end"]),
                "frame_count": len(packaged_items),
                "batch_origin": source_manifest.get("batch_origin"),
                "ai_inbetween_job_id": snapshot_provenance["job_id"] if snapshot_provenance else "",
                "frame_ops_job_id": snapshot_provenance["frame_ops_job_id"] if snapshot_provenance else "",
            },
            "target": {
                "scene_path": str(scene_file),
                "scene_sha256_at_package_creation": scene_hash,
                "opentoonz_project_root": str(project_root),
                "extras_dir": str(extras_dir),
                "level_name": level_name,
                "column_index": int(column_index),
                "start_row": int(start_row),
                "fps": int(batch["fps"]),
                "dimensions": list(next(iter(dimensions))),
            },
            "frames": packaged_items,
            "boundary": (
                "Raster sequence staged under +extras only. This operation does not modify the .tnz scene; "
                "load the numbered image sequence with OpenToonz Level > Load Level and expose it in the Xsheet."
            ),
        }
        package_manifest_path = staging_dir / "opentoonz-import-package.json"
        package_manifest_path.write_text(
            json.dumps(package_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        instructions = f"""# OpenToonz import package

This package is staged for manual loading into the existing OpenToonz scene.

- Scene: {scene_file}
- OpenToonz project: {project_root}
- Raster sequence: {level_name}.{int(batch['frame_start']):0{padding}d}{extension} … {level_name}.{int(batch['frame_end']):0{padding}d}{extension}
- Source FPS: {int(batch['fps'])}
- Suggested Xsheet column: {int(column_index)}
- Suggested first row: {int(start_row)}
- Frames: {len(packaged_items)}
- Canvas: {next(iter(dimensions))[0]} × {next(iter(dimensions))[1]}

## Manual import

1. Open the scene shown above in OpenToonz.
2. In the Xsheet/Timeline, select the intended starting cell (suggested column {int(column_index)}, row {int(start_row)}).
3. Choose Level → Load Level… and select the first numbered raster file in this package.
4. Review the sequence/subsequence range and load it as one level.
5. Expose/place the loaded level in the selected Xsheet cell/column, then review the exposure timing.
6. Save the scene in OpenToonz. The Studio package operation does not edit or save the .tnz file.

After confirming the level is present and the scene has been saved, record it with:
aianim --root WORKSPACE opentoonz-package-mark-imported {package_id} --confirm

If you remove the level from the scene and save the scene before archiving this package, record that it is detached:
aianim --root WORKSPACE opentoonz-package-mark-detached {package_id} --confirm

## Integrity and rollback

Verify package files before use:
aianim --root WORKSPACE opentoonz-package-verify {package_id}

A package can only be archived while READY (not yet loaded) or DETACHED (manually removed and scene saved). Archiving requires:
aianim --root WORKSPACE opentoonz-package-rollback {package_id} --confirm-unused

This archives, rather than deletes, the staged files. Do not archive a package that is still referenced by an OpenToonz scene.
"""
        (staging_dir / "README-OpenToonz-Import.md").write_text(instructions, encoding="utf-8")

        os.replace(staging_dir, package_dir)
        moved_to_final = True
        # The staging path is no longer valid after the atomic directory rename.
        package_manifest_path = package_dir / package_manifest_path.name

        mapping_source = package_dir / ".mapping-source.json"
        mapping_manifest = {
            "batch_id": batch_id,
            "fps": int(batch["fps"]),
            "frames": [
                {
                    "frame_no": item["frame_no"],
                    "project_path": str((package_dir / item["relative_path"]).resolve()),
                    "width": item["width"],
                    "height": item["height"],
                    "sha256": item["sha256"],
                }
                for item in packaged_items
            ],
        }
        mapping_source.write_text(
            json.dumps(mapping_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        mapping_plan_path = package_dir / "opentoonz-mapping-plan.json"
        mapping_plan = create_mapping_plan(
            scene_file, mapping_source, level_name, int(column_index)
        )
        for index, exposure in enumerate(mapping_plan["exposures"]):
            exposure["xsheet_row"] = int(start_row) + index
        mapping_plan["manifest_path"] = str(package_manifest_path.resolve())
        mapping_plan["package_id"] = package_id
        mapping_plan["package_status"] = "READY_FOR_MANUAL_LOAD"
        mapping_plan["write_performed"] = False
        mapping_plan["plan_path"] = str(mapping_plan_path.resolve())
        mapping_plan["next_step"] = (
            "Manually load the numbered raster sequence in OpenToonz, place it in the selected Xsheet cell, "
            "save the scene, then run opentoonz-package-mark-imported."
        )
        mapping_plan_path.write_text(
            json.dumps(mapping_plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        mapping_source.unlink()

        manifest_hash = sha256_file(package_manifest_path)
        mapping_plan_hash = sha256_file(mapping_plan_path)
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_batch = con.execute(
                "SELECT * FROM frame_batches WHERE id=?", (batch_id,)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (batch["project_id"],)
            ).fetchone()
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (batch["shot_id"],)
            ).fetchone()
            if not current_batch or current_batch["status"] != "IMPORTED":
                raise OpenToonzPackageError("Frame batch state changed while the import package was prepared")
            if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state while the import package was prepared")
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                batch["fps"], batch["frame_start"], batch["frame_end"]
            ):
                raise OpenToonzPackageError("Shot metadata changed while the import package was prepared")
            if sha256_file(scene_file) != scene_hash:
                raise OpenToonzPackageError("OpenToonz scene changed while the import package was prepared")
            current_source_manifest = Path(current_batch["manifest_path"]).resolve()
            if not current_source_manifest.is_file() or sha256_file(current_source_manifest) != package_manifest["source"]["batch_manifest_sha256"]:
                raise OpenToonzPackageError("Frame batch manifest changed while the package was prepared")
            if snapshot_provenance:
                _require_ai_inbetween_frameops_transaction(con, current_batch)
            current_all_rows = [
                dict(row) for row in con.execute(
                    "SELECT id,frame_no,path,width,height,asset_id FROM frames WHERE shot_id=? ORDER BY frame_no",
                    (batch["shot_id"],),
                ).fetchall()
            ]
            source_numbers = {int(item["frame_no"]) for item in items}
            current_rows = [
                row for row in current_all_rows if int(row["frame_no"]) in source_numbers
            ]
            expected_rows = [
                {
                    "id": source_rows[index]["id"],
                    "frame_no": verified_sources[index][0],
                    "path": str(verified_sources[index][1]),
                    "width": verified_sources[index][3],
                    "height": verified_sources[index][4],
                    "asset_id": source_rows[index]["asset_id"],
                }
                for index in range(len(source_rows))
            ]
            if current_rows != expected_rows:
                raise OpenToonzPackageError("Source frame rows changed while the import package was prepared")
            for asset_id, snapshot in source_asset_snapshots.items():
                current_asset = con.execute(
                    "SELECT path,version,sha256,locked,status FROM assets WHERE id=?",
                    (asset_id,),
                ).fetchone()
                if (not current_asset
                        or current_asset["path"] != snapshot["path"]
                        or current_asset["version"] != snapshot["version"]
                        or current_asset["sha256"] != snapshot["sha256"]
                        or current_asset["locked"] != snapshot["locked"]
                        or current_asset["status"] != snapshot["status"]
                        or current_asset["locked"]
                        or current_asset["status"] == "ARCHIVED"):
                    raise OpenToonzPackageError(
                        f"Frame asset {asset_id} changed while the package was prepared"
                    )
            for frame_no, source, digest, width, height, _provenance in verified_sources:
                if sha256_file(source) != digest:
                    raise OpenToonzPackageError(f"Source frame changed while package was prepared: {source}")
            con.execute(
                """INSERT INTO opentoonz_import_packages
                (id,project_id,shot_id,batch_id,scene_path,scene_sha256,opentoonz_project_root,
                 extras_dir,package_dir,manifest_path,manifest_sha256,mapping_plan_sha256,
                 level_name,column_index,start_row,fps,frame_count,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (package_id, batch["project_id"], batch["shot_id"], batch_id, str(scene_file),
                 scene_hash, str(project_root), str(extras_dir), str(package_dir),
                 str(package_manifest_path), manifest_hash, mapping_plan_hash, level_name,
                 int(column_index), int(start_row), int(batch["fps"]), len(packaged_items),
                 "READY", now(), now()),
            )
        registered = True
        log_event(
            studio.db, "OPENTOONZ", "user", "opentoonz_import_package_created",
            "opentoonz_import_package", package_id,
            {"batch_id": batch_id, "scene_path": str(scene_file),
             "package_dir": str(package_dir), "frame_count": len(packaged_items),
             "level_name": level_name, "column_index": int(column_index),
             "start_row": int(start_row)},
        )
        return {
            "status": "READY_FOR_MANUAL_LOAD",
            "package_id": package_id,
            "package_dir": str(package_dir),
            "package_manifest": str(package_manifest_path),
            "mapping_plan": str(mapping_plan_path),
            "frame_count": len(packaged_items),
            "fps": int(batch["fps"]),
            "level_name": level_name,
            "column_index": int(column_index),
            "start_row": int(start_row),
            "warnings": mapping_plan["warnings"],
            "write_performed": False,
        }
    except Exception:
        # Once the package row is committed, keep its directory even if a later
        # audit-log write fails; deleting it would leave a dangling DB record.
        if not registered:
            if moved_to_final and package_dir.exists():
                shutil.rmtree(package_dir, ignore_errors=True)
            elif staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
        raise


def verify_opentoonz_import_package(studio, package_id: str) -> dict:
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package:
        raise OpenToonzPackageError("OpenToonz import package not found")
    if package["status"] == "ARCHIVED":
        raise OpenToonzPackageError("OpenToonz import package is archived")
    package_dir = Path(package["package_dir"]).resolve()
    extras_dir = Path(package["extras_dir"]).resolve()
    if not _within(package_dir, extras_dir) or package_dir.parent != extras_dir:
        raise OpenToonzPackageError("Package directory is no longer a direct child of +extras")
    manifest_path = Path(package["manifest_path"]).resolve()
    if manifest_path.parent != package_dir or not manifest_path.is_file():
        raise OpenToonzPackageError("OpenToonz package manifest is missing or outside the package directory")
    if sha256_file(manifest_path) != package["manifest_sha256"]:
        raise OpenToonzPackageError("OpenToonz package manifest SHA-256 mismatch")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid OpenToonz package manifest: {exc}") from exc
    if (manifest.get("package_id") != package_id
            or manifest.get("status") != "READY_FOR_MANUAL_LOAD"
            or manifest.get("source", {}).get("batch_id") != package["batch_id"]
            or manifest.get("target", {}).get("level_name") != package["level_name"]):
        raise OpenToonzPackageError("OpenToonz package manifest identity/status mismatch")
    if int(manifest.get("source", {}).get("frame_count", -1)) != int(package["frame_count"]):
        raise OpenToonzPackageError("OpenToonz package frame count differs from its database record")
    source_batch = studio.db.one(
        "SELECT * FROM frame_batches WHERE id=?", (package["batch_id"],)
    )
    if not source_batch or source_batch["status"] != "IMPORTED":
        raise OpenToonzPackageError("Source frame batch is no longer imported")
    source_manifest_path = Path(source_batch["manifest_path"]).expanduser().resolve()
    if (not source_manifest_path.is_file()
            or sha256_file(source_manifest_path) != manifest["source"].get("batch_manifest_sha256")):
        raise OpenToonzPackageError("Source frame batch manifest is missing or has changed")
    try:
        source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise OpenToonzPackageError(f"Cannot read source frame batch manifest: {exc}") from exc
    source_origin = source_manifest.get("batch_origin")
    if manifest["source"].get("batch_origin") != source_origin:
        raise OpenToonzPackageError("Package batch-origin provenance differs from its source manifest")
    source_items = {
        int(item["frame_no"]): item for item in source_manifest.get("frames") or []
    }
    verified = None
    if source_origin and source_origin.get("kind") == "AI_INBETWEEN_SNAPSHOT":
        # Check the live approval state before comparing packaged provenance so a
        # revoked approval is reported as the primary integrity failure.
        verified = _verify_ai_inbetween_snapshot(studio, source_batch, source_manifest)
        if (not verified
                or manifest["source"].get("ai_inbetween_job_id") != verified["job_id"]
                or manifest["source"].get("frame_ops_job_id") != verified["frame_ops_job_id"]):
            raise OpenToonzPackageError("AI in-between or FrameOps verification provenance is missing")
    for packaged_item in manifest.get("frames") or []:
        source_item = source_items.get(int(packaged_item["frame_no"]))
        if not source_item:
            raise OpenToonzPackageError(
                f"Packaged frame {packaged_item.get('frame_no')} is missing from its source manifest"
            )
        source_provenance = source_item.get("provenance", {})
        if (source_provenance.get("kind") == "AI_INBETWEEN"
                and packaged_item.get("provenance", {}) != source_provenance):
            raise OpenToonzPackageError(
                f"Packaged AI provenance differs from source frame {packaged_item.get('frame_no')}"
            )
    frames = _verify_package_files(package_dir, manifest)
    if len(frames) != int(package["frame_count"]):
        raise OpenToonzPackageError("OpenToonz package contents do not match the registered frame count")
    plan_path = package_dir / "opentoonz-mapping-plan.json"
    if not plan_path.is_file():
        raise OpenToonzPackageError("OpenToonz mapping plan is missing")
    if sha256_file(plan_path) != package["mapping_plan_sha256"]:
        raise OpenToonzPackageError("OpenToonz mapping plan SHA-256 mismatch")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid OpenToonz mapping plan: {exc}") from exc
    if plan.get("package_id") != package_id or len(plan.get("exposures", [])) != len(frames):
        raise OpenToonzPackageError("OpenToonz mapping plan does not match package contents")
    if (int(plan.get("fps", -1)) != int(package["fps"])
            or plan.get("target", {}).get("level_name") != package["level_name"]
            or int(plan.get("target", {}).get("column_index", -1)) != int(package["column_index"])):
        raise OpenToonzPackageError("OpenToonz mapping plan target/FPS differs from its package record")
    for index, (exposure, item) in enumerate(zip(plan["exposures"], manifest["frames"])):
        path = Path(exposure.get("file_path") or "").resolve()
        expected_path = (package_dir / item["relative_path"]).resolve()
        if (not _within(path, package_dir) or not path.is_file()
                or path != expected_path
                or int(exposure.get("source_frame_no", -1)) != int(item["frame_no"])
                or int(exposure.get("column_index", -1)) != int(package["column_index"])
                or int(exposure.get("xsheet_row", -1)) != int(package["start_row"]) + index
                or exposure.get("level_name") != package["level_name"]):
            raise OpenToonzPackageError("Mapping plan exposure does not match package frame/column/row")
    return {
        "status": "VERIFIED",
        "package_id": package_id,
        "package_status": package["status"],
        "frame_count": len(frames),
        "manifest_sha256": package["manifest_sha256"],
        "package_dir": str(package_dir),
    }


def mark_opentoonz_package_imported(studio, package_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required after the level is loaded and the .tnz scene is saved")
    verify_opentoonz_import_package(studio, package_id)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        package = con.execute(
            "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
        ).fetchone()
        if not package or package["status"] != "READY":
            raise OpenToonzPackageError("Only READY packages can be marked imported")
        project = con.execute("SELECT status FROM projects WHERE id=?", (package["project_id"],)).fetchone()
        batch = con.execute("SELECT status FROM frame_batches WHERE id=?", (package["batch_id"],)).fetchone()
        scene_path = Path(package["scene_path"])
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        if not batch or batch["status"] != "IMPORTED":
            raise OpenToonzPackageError("Source frame batch is no longer imported")
        if not scene_path.is_file():
            raise FileNotFoundError(scene_path)
        con.execute(
            "UPDATE opentoonz_import_packages SET status='IMPORTED',imported_at=?,updated_at=? WHERE id=?",
            (now(), now(), package_id),
        )
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_marked_imported",
              "opentoonz_import_package", package_id,
              {"confirmation": "user_confirmed_level_loaded_and_scene_saved"})
    return studio.db.one("SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,))


def mark_opentoonz_package_detached(studio, package_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required after removing the level and saving the scene")
    verify_opentoonz_import_package(studio, package_id)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        package = con.execute(
            "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
        ).fetchone()
        if not package or package["status"] != "IMPORTED":
            raise OpenToonzPackageError("Only an IMPORTED package can be marked DETACHED")
        project = con.execute("SELECT status FROM projects WHERE id=?", (package["project_id"],)).fetchone()
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        con.execute(
            "UPDATE opentoonz_import_packages SET status='DETACHED',detached_at=?,updated_at=? WHERE id=?",
            (now(), now(), package_id),
        )
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_marked_detached",
              "opentoonz_import_package", package_id,
              {"confirmation": "user_confirmed_level_removed_and_scene_saved"})
    return studio.db.one("SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,))


def rollback_opentoonz_import_package(studio, package_id: str, confirmed_unused: bool = False) -> dict:
    """Archive a package only before use or after the user confirms it is detached."""
    if not confirmed_unused:
        raise PermissionError("Explicit --confirm-unused is required before archiving package files")
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package:
        raise OpenToonzPackageError("OpenToonz import package not found")
    if package["status"] not in {"READY", "DETACHED"}:
        raise OpenToonzPackageError(
            "Only READY (never imported) or DETACHED (manually removed) packages may be archived"
        )
    verify_opentoonz_import_package(studio, package_id)
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (package["project_id"],))
    if not project or project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    package_dir = Path(package["package_dir"]).resolve()
    extras_dir = Path(package["extras_dir"]).resolve()
    archive_root = extras_dir / "AIAnimationStudio_Archive"
    if archive_root.is_symlink():
        raise OpenToonzPackageError("OpenToonz archive directory must not be a symbolic link")
    archive_root_created = not archive_root.exists()
    archive_root.mkdir(parents=True, exist_ok=True)
    archive_dir = archive_root / package_id
    if archive_dir.exists():
        raise OpenToonzPackageError("OpenToonz package archive destination already exists")
    os.replace(package_dir, archive_dir)
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT status,package_dir,project_id FROM opentoonz_import_packages WHERE id=?",
                (package_id,),
            ).fetchone()
            project = con.execute(
                "SELECT status FROM projects WHERE id=?", (package["project_id"],)
            ).fetchone()
            if not current or current["status"] != package["status"] or current["package_dir"] != package["package_dir"]:
                raise OpenToonzPackageError("Package state changed during archive operation")
            if not project or project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state before package archive")
            con.execute(
                """UPDATE opentoonz_import_packages
                SET status='ARCHIVED',package_dir=?,manifest_path=?,archived_path=?,updated_at=?
                WHERE id=?""",
                (str(archive_dir), str(archive_dir / Path(package["manifest_path"]).name),
                 str(archive_dir), now(), package_id),
            )
    except Exception:
        os.replace(archive_dir, package_dir)
        if archive_root_created:
            try:
                archive_root.rmdir()
            except OSError:
                pass
        raise
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_archived",
              "opentoonz_import_package", package_id,
              {"archive": str(archive_dir), "previous_status": package["status"]})
    return {
        "status": "ARCHIVED",
        "package_id": package_id,
        "archive": str(archive_dir),
        "files_preserved": True,
    }


def list_opentoonz_import_packages(studio, project_id: str | None = None) -> list[dict]:
    if project_id:
        return studio.db.rows(
            "SELECT * FROM opentoonz_import_packages WHERE project_id=? ORDER BY created_at DESC",
            (project_id,),
        )
    return studio.db.rows("SELECT * FROM opentoonz_import_packages ORDER BY created_at DESC")
