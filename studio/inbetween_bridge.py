"""Bridge fully approved AI in-between jobs into FrameOps and OpenToonz batches.

The bridge creates a read-only batch snapshot of already registered Shot frames.
It does not copy, move, or unregister the underlying frame assets.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

from .frames import FrameBatchError, _batch_fingerprint, create_batch_preview, image_dimensions
from .frameops import _ensure_schema, create_verify_job
from .inbetween import InbetweenError, _inside, _validate_generated_image
from .util import log_event, now, sha256_file


class InbetweenBridgeError(ValueError):
    pass


BLOCKING_PROJECT_STATES = {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}


def create_inbetween_frame_batch(studio, job_id: str, batch_size: int = 25) -> dict:
    """Create a provenance-preserving, read-only FrameBatch snapshot.

    The entire in-between job range must match the Shot range and every
    intermediate checkpoint must be human-approved. Existing endpoint and
    approved intermediate frame rows are snapshotted without copying them.
    """
    if not 1 <= int(batch_size) <= 1000:
        raise ValueError("batch_size must be between 1 and 1000")
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")

    project = studio.db.one("SELECT * FROM projects WHERE id=?", (job["project_id"],))
    shot = studio.db.one(
        "SELECT * FROM shots WHERE id=? AND project_id=?",
        (job["shot_id"], job["project_id"]),
    )
    if not project or not shot:
        raise InbetweenBridgeError("Owning project or Shot no longer exists")
    if project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError(f"Project state prevents export: {project['status']}")
    if (int(shot["frame_start"]), int(shot["frame_end"])) != (
        int(job["start_frame"]), int(job["end_frame"])
    ):
        raise InbetweenBridgeError(
            "The in-between job must cover the current complete Shot frame range before export"
        )
    if job["status"] not in {"APPROVED"}:
        raise InbetweenBridgeError(
            f"Every intermediate frame must be approved before export (job status: {job['status']})"
        )

    checkpoints = studio.db.rows(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no",
        (job_id,),
    )
    expected_intermediate = list(range(int(job["start_frame"]) + 1, int(job["end_frame"])))
    if [int(row["frame_no"]) for row in checkpoints] != expected_intermediate:
        raise InbetweenBridgeError("In-between checkpoints do not cover the complete missing-frame range")
    if any(row["status"] != "APPROVED" for row in checkpoints):
        raise InbetweenBridgeError("Every intermediate checkpoint must be individually approved")

    project_root = (
        studio.root / studio.config["projects_dir"] / job["project_id"]
    ).resolve()
    expected_endpoints = {
        int(job["start_frame"]): (Path(job["source_start_path"]).resolve(), job["source_start_sha256"]),
        int(job["end_frame"]): (Path(job["source_end_path"]).resolve(), job["source_end_sha256"]),
    }
    rows_by_number = {
        int(row["frame_no"]): row
        for row in studio.db.rows(
            "SELECT * FROM frames WHERE shot_id=? AND frame_no BETWEEN ? AND ? ORDER BY frame_no",
            (job["shot_id"], job["start_frame"], job["end_frame"]),
        )
    }
    expected_numbers = list(range(int(job["start_frame"]), int(job["end_frame"]) + 1))
    if sorted(rows_by_number) != expected_numbers:
        missing = sorted(set(expected_numbers) - set(rows_by_number))
        raise InbetweenBridgeError(f"Shot frame sequence is not complete; missing frames: {missing}")

    frame_items = []
    dimensions = set()
    extensions = set()
    ai_provenance = {}
    for checkpoint in checkpoints:
        frame_no = int(checkpoint["frame_no"])
        frame_row = rows_by_number[frame_no]
        output_path = Path(checkpoint["output_path"]).expanduser().resolve()
        metadata_path = Path(checkpoint["metadata_path"]).expanduser().resolve()
        job_output_dir = Path(job["output_dir"]).expanduser().resolve()
        if not _inside(output_path, job_output_dir) or not _inside(metadata_path, job_output_dir):
            raise InbetweenBridgeError(f"Generated frame {frame_no} has escaped its job directory")
        if (frame_row["status"] != "AI_DRAFT"
                or Path(frame_row["path"]).resolve() != output_path):
            raise InbetweenBridgeError(f"Registered Shot frame {frame_no} no longer matches its approved output")
        if not frame_row["asset_id"]:
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} has no FRAME asset")
        asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame_row["asset_id"],))
        if (not asset or asset["kind"] != "FRAME" or asset["locked"]
                or asset["status"] != "AI_DRAFT"
                or Path(asset["path"]).resolve() != output_path
                or asset["sha256"] != checkpoint["output_sha256"]):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} asset is missing, locked or changed")
        version = studio.db.one(
            "SELECT * FROM asset_versions WHERE asset_id=? AND version=1",
            (frame_row["asset_id"],),
        )
        if (not version or version["sha256"] != checkpoint["output_sha256"]
                or Path(version["path"]).resolve() != output_path):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} version-1 hash record is missing or changed")
        if not output_path.is_file() or sha256_file(output_path) != checkpoint["output_sha256"]:
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} file SHA-256 mismatch")
        if not metadata_path.is_file():
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} metadata sidecar is missing")
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} metadata is invalid: {exc}") from exc
        if (metadata.get("job_id") != job_id
                or int(metadata.get("frame_no", -1)) != frame_no
                or metadata.get("output_sha256") != checkpoint["output_sha256"]
                or metadata.get("source_frames", {}).get("start_sha256") != job["source_start_sha256"]
                or metadata.get("source_frames", {}).get("end_sha256") != job["source_end_sha256"]):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} metadata does not match the job")
        try:
            asset_notes = json.loads(asset["notes"] or "{}")
        except (TypeError, ValueError) as exc:
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} asset provenance is invalid") from exc
        if (asset_notes.get("generated_by") != "inbetween"
                or asset_notes.get("job_id") != job_id
                or int(asset_notes.get("frame_no", -1)) != frame_no):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} asset provenance does not match the job")
        width, height = _validate_generated_image(output_path)
        if (int(frame_row["width"]), int(frame_row["height"])) != (width, height):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} dimensions differ from its Shot row")
        if not _inside(output_path, project_root):
            raise InbetweenBridgeError(f"Approved AI frame {frame_no} is outside project storage")
        prompt_digest = __import__("hashlib").sha256(
            str(metadata.get("prompt") or "").encode("utf-8")
        ).hexdigest()
        provenance = {
            "kind": "AI_INBETWEEN",
            "job_id": job_id,
            "frame_no": frame_no,
            "provider": metadata.get("provider", ""),
            "model": metadata.get("model", ""),
            "request_id": metadata.get("request_id", ""),
            "prompt_sha256": prompt_digest,
            "metadata_sha256": sha256_file(metadata_path),
            "source_start_frame": int(job["start_frame"]),
            "source_end_frame": int(job["end_frame"]),
            "source_start_sha256": job["source_start_sha256"],
            "source_end_sha256": job["source_end_sha256"],
            "output_sha256": checkpoint["output_sha256"],
        }
        ai_provenance[frame_no] = provenance

    for frame_no in expected_numbers:
        frame_row = rows_by_number[frame_no]
        path = Path(frame_row["path"]).expanduser().resolve()
        if not _inside(path, project_root) or not path.is_file():
            raise InbetweenBridgeError(f"Frame {frame_no} is missing or outside project storage")
        digest = sha256_file(path)
        if frame_no in expected_endpoints:
            expected_path, expected_hash = expected_endpoints[frame_no]
            if path != expected_path or digest != expected_hash:
                raise InbetweenBridgeError(f"Source endpoint frame {frame_no} changed after generation")
        if frame_row["asset_id"]:
            asset = studio.db.one(
                "SELECT kind,path,version,sha256,locked,status FROM assets WHERE id=?",
                (frame_row["asset_id"],),
            )
            if (not asset or asset["kind"] != "FRAME" or asset["locked"] or asset["status"] == "ARCHIVED"
                    or Path(asset["path"]).resolve() != path
                    or asset["sha256"] != digest or int(asset["version"]) < 1):
                raise InbetweenBridgeError(
                    f"Shot frame {frame_no} references a missing, locked, archived or changed asset"
                )
        width, height = image_dimensions(path)
        if (int(frame_row["width"]), int(frame_row["height"])) != (width, height):
            raise InbetweenBridgeError(f"Frame {frame_no} dimensions differ from its Shot row")
        dimensions.add((width, height))
        extensions.add(path.suffix.lower())
        provenance = next(
            (value for value in ai_provenance.values()
             if int(value.get("frame_no", -1)) == int(frame_no)),
            None,
        )
        if frame_no not in expected_endpoints and provenance is None:
            raise InbetweenBridgeError(
                f"Approved AI frame {frame_no} provenance was not captured"
            )
        frame_items.append({
            "frame_no": frame_no,
            "source": str(path),
            "filename": path.name,
            "width": width,
            "height": height,
            "sha256": digest,
            "project_path": str(path),
            "asset_id": frame_row["asset_id"] or "",
            "provenance": provenance or {
                "kind": "REGISTERED_ENDPOINT",
                "frame_no": frame_no,
                "asset_id": frame_row["asset_id"] or "",
            },
        })
    if len(dimensions) != 1:
        raise InbetweenBridgeError("All Shot frames in the export range must have identical dimensions")
    if len(extensions) != 1:
        raise InbetweenBridgeError("All Shot frames in the export range must use one raster extension")
    if next(iter(extensions)) not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        raise InbetweenBridgeError(
            "OpenToonz export supports PNG, JPEG, TIFF and BMP; convert WebP frames before export"
        )

    report = {
        "frame_count": len(frame_items),
        "frame_start": int(job["start_frame"]),
        "frame_end": int(job["end_frame"]),
        "missing_frame_numbers": [],
        "out_of_range_frame_numbers": [],
        "dimensions_consistent": True,
        "dimensions": [list(next(iter(dimensions)))],
        "frames": frame_items,
        "passed": True,
    }
    fingerprint = hashlib.sha256(
        (_batch_fingerprint(job["shot_id"], int(shot["fps"]), report) + "|" + job_id)
        .encode("utf-8")
    ).hexdigest()
    existing = studio.db.one(
        "SELECT * FROM frame_batches WHERE shot_id=? AND fingerprint=? AND status='IMPORTED' "
        "ORDER BY rowid DESC LIMIT 1",
        (job["shot_id"], fingerprint),
    )
    if existing:
        existing_manifest_path = Path(existing["manifest_path"]).expanduser().resolve()
        if not existing_manifest_path.is_file():
            raise InbetweenBridgeError("Previously created AI snapshot manifest is missing")
        try:
            existing_manifest = json.loads(
                existing_manifest_path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError) as exc:
            raise InbetweenBridgeError(f"Previously created AI snapshot manifest is invalid: {exc}") from exc
        if (existing_manifest.get("batch_id") != existing["id"]
                or (existing_manifest.get("batch_origin") or {}).get("job_id") != job_id
                or existing_manifest.get("frames") != frame_items
                or int(existing_manifest.get("fps", -1)) != int(shot["fps"])):
            raise InbetweenBridgeError(
                "Previously created AI snapshot no longer matches the approved job and frame provenance"
            )
        batch_result = {
            "status": "ALREADY_IMPORTED",
            "batch_id": existing["id"],
            "manifest": existing["manifest_path"],
            "frame_count": existing["frame_count"],
            "fps": existing["fps"],
            "idempotent": True,
        }
    else:
        batch_id = "ibatch_" + uuid.uuid4().hex[:12]
        batch_dir = (
            project_root / "shots" / job["shot_id"] / "frame_batches" / batch_id
        ).resolve()
        if not _inside(batch_dir, project_root):
            raise InbetweenBridgeError("Batch snapshot directory escaped project workspace")
        batch_dir.mkdir(parents=True, exist_ok=False)
        manifest = {
            "schema_version": 1,
            "batch_id": batch_id,
            "project_id": job["project_id"],
            "shot_id": job["shot_id"],
            "fps": int(shot["fps"]),
            "imported_at": now(),
            "source_files_preserved": True,
            "batch_origin": {
                "kind": "AI_INBETWEEN_SNAPSHOT",
                "job_id": job_id,
                "prompt": job["prompt"],
                "provider": job["provider"],
                "model": job["model"],
                "source_start_frame": int(job["start_frame"]),
                "source_end_frame": int(job["end_frame"]),
                "source_start_sha256": job["source_start_sha256"],
                "source_end_sha256": job["source_end_sha256"],
            },
            **report,
        }
        manifest_path = batch_dir / "frame-batch-manifest.json"
        try:
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            preview_info = {}
            try:
                preview_info = create_batch_preview(manifest_path)
            except Exception as exc:
                manifest["preview_error"] = str(exc)
                manifest_path.write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            with studio.db.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                current_job = con.execute(
                    "SELECT status,source_start_sha256,source_end_sha256 "
                    "FROM inbetween_jobs WHERE id=?", (job_id,)
                ).fetchone()
                current_shot = con.execute(
                    "SELECT fps,frame_start,frame_end FROM shots WHERE id=?",
                    (job["shot_id"],),
                ).fetchone()
                current_project = con.execute(
                    "SELECT status FROM projects WHERE id=?", (job["project_id"],)
                ).fetchone()
                if (not current_job or current_job["status"] != "APPROVED"
                        or current_job["source_start_sha256"] != job["source_start_sha256"]
                        or current_job["source_end_sha256"] != job["source_end_sha256"]):
                    raise InbetweenBridgeError("In-between job changed before batch snapshot registration")
                current_checkpoints = con.execute(
                    "SELECT frame_no,status,output_sha256 FROM inbetween_job_frames "
                    "WHERE job_id=? ORDER BY frame_no", (job_id,)
                ).fetchall()
                if (len(current_checkpoints) != len(checkpoints)
                        or any(row["status"] != "APPROVED" for row in current_checkpoints)
                        or any(int(row["frame_no"]) != int(checkpoints[index]["frame_no"])
                               or row["output_sha256"] != checkpoints[index]["output_sha256"]
                               for index, row in enumerate(current_checkpoints))):
                    raise InbetweenBridgeError(
                        "An in-between approval checkpoint changed before batch registration"
                    )
                if (not current_shot or current_shot["fps"] != shot["fps"]
                        or current_shot["frame_start"] != job["start_frame"]
                        or current_shot["frame_end"] != job["end_frame"]):
                    raise InbetweenBridgeError("Shot metadata changed before batch snapshot registration")
                if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                    raise PermissionError("Project entered a protected state before batch snapshot registration")
                for number, snapshot in rows_by_number.items():
                    current_frame = con.execute(
                        "SELECT id,path,status,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
                        (job["shot_id"], number),
                    ).fetchone()
                    if (not current_frame or current_frame["id"] != snapshot["id"]
                            or Path(current_frame["path"]).resolve() != Path(snapshot["path"]).resolve()
                            or current_frame["status"] != snapshot["status"]
                            or current_frame["asset_id"] != snapshot["asset_id"]):
                        raise InbetweenBridgeError(
                            f"Shot frame {number} changed while preparing the batch snapshot"
                        )
                    if number in ai_provenance:
                        asset = con.execute(
                            "SELECT path,sha256,locked,status FROM assets WHERE id=?",
                            (snapshot["asset_id"],),
                        ).fetchone()
                        if (not asset or asset["locked"] or asset["status"] != "AI_DRAFT"
                                or Path(asset["path"]).resolve() != Path(snapshot["path"]).resolve()
                                or asset["sha256"] != ai_provenance[number]["output_sha256"]):
                            raise InbetweenBridgeError(
                                f"AI frame {number} asset changed while preparing the batch snapshot"
                            )
                concurrent = con.execute(
                    "SELECT id,manifest_path,frame_count,fps FROM frame_batches "
                    "WHERE shot_id=? AND fingerprint=? AND status='IMPORTED' "
                    "ORDER BY rowid DESC LIMIT 1",
                    (job["shot_id"], fingerprint),
                ).fetchone()
                if concurrent:
                    shutil.rmtree(batch_dir, ignore_errors=True)
                    batch_result = {
                        "status": "ALREADY_IMPORTED",
                        "batch_id": concurrent["id"],
                        "manifest": concurrent["manifest_path"],
                        "frame_count": concurrent["frame_count"],
                        "fps": concurrent["fps"],
                        "idempotent": True,
                    }
                else:
                    con.execute(
                        """INSERT INTO frame_batches
                        (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,
                         fingerprint,manifest_path,preview_path,created_at,updated_at,
                         previous_fps,previous_frame_start,previous_frame_end)
                        VALUES(?,?,?,'IMPORTED',?,?,?,?,?,?,?,?,?,NULL,NULL,NULL)""",
                        (batch_id, job["project_id"], job["shot_id"], int(shot["fps"]),
                         int(job["start_frame"]), int(job["end_frame"]), len(frame_items),
                         fingerprint, str(manifest_path), preview_info.get("contact_sheet", ""),
                         now(), now()),
                    )
                    batch_result = {
                        "status": "IMPORTED",
                        "batch_id": batch_id,
                        "manifest": str(manifest_path),
                        "frame_count": len(frame_items),
                        "fps": int(shot["fps"]),
                        "idempotent": False,
                        "preview": preview_info,
                    }
        except Exception:
            shutil.rmtree(batch_dir, ignore_errors=True)
            raise
        if batch_result["status"] == "IMPORTED":
            log_event(
                studio.db, "FRAMEOPS", "user", "inbetween_frame_batch_created",
                "frame_batch", batch_id,
                {"job_id": job_id, "frames": len(frame_items), "fingerprint": fingerprint},
            )

    _ensure_schema(studio)
    existing_jobs = studio.db.rows(
        "SELECT * FROM frame_ops_jobs WHERE batch_id=? ORDER BY created_at DESC,rowid DESC",
        (batch_result["batch_id"],),
    )
    verification_job = next(
        (row for row in existing_jobs
         if row["status"] in {"READY", "RUNNING", "COMPLETED", "FAILED", "PAUSED"}),
        None,
    )
    if verification_job is None:
        verification_job = create_verify_job(
            studio, batch_result["batch_id"], int(batch_size)
        )
    else:
        from .frameops import get_job
        verification_job = get_job(studio, verification_job["id"])
    return {
        **batch_result,
        "batch_origin": "AI_INBETWEEN_SNAPSHOT",
        "source_frames_modified": False,
        "verification_job": verification_job,
        "next_steps": [
            f"aianim frame-ops-run {verification_job['id']}",
            "# after FrameOps reports COMPLETED: aianim opentoonz-package-frames ...",
        ],
    }
