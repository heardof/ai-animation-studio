"""Bridge approved AI in-between frames into the existing FrameOps batch lifecycle."""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from pathlib import Path

from .frames import image_dimensions
from .util import log_event, now, sha256_file, uid


class InbetweenBatchError(RuntimeError):
    pass


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def create_inbetween_frame_batch(studio, job_id: str) -> dict:
    """Create a rollback-capable FrameOps batch from a fully approved full-shot job."""
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    if job["status"] in {"RUNNING", "CANCELLED", "BLOCKED", "FAILED"} or job["cancel_requested"]:
        raise InbetweenBatchError("The in-between job must be finished and not cancelled")
    shot = studio.db.one(
        "SELECT * FROM shots WHERE id=? AND project_id=?",
        (job["shot_id"], job["project_id"]),
    )
    if not shot:
        raise InbetweenBatchError("Owning shot no longer exists")
    if (int(job["start_frame"]), int(job["end_frame"])) != (
        int(shot["frame_start"]), int(shot["frame_end"])
    ):
        raise InbetweenBatchError("Promotion requires the complete Shot frame range")
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (job["project_id"],))
    if not project or project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}:
        raise PermissionError("Project control state prevents batch promotion")

    checkpoints = studio.db.rows(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no", (job_id,)
    )
    expected = list(range(int(job["start_frame"]) + 1, int(job["end_frame"])))
    if [int(row["frame_no"]) for row in checkpoints] != expected:
        raise InbetweenBatchError("Job checkpoints do not cover every intermediate frame")
    if any(row["status"] != "APPROVED" for row in checkpoints):
        raise InbetweenBatchError("Every generated intermediate frame must be individually approved")
    if job["status"] not in {"APPROVED", "REVIEWED"}:
        raise InbetweenBatchError("The in-between job state does not match its approved checkpoints")

    # Promotion is idempotent: after the first promotion the Shot frame rows point
    # at batch-owned copies, while the original generation checkpoints remain intact.
    for existing_batch in studio.db.rows(
        "SELECT * FROM frame_batches WHERE shot_id=? AND status='IMPORTED' ORDER BY created_at DESC",
        (job["shot_id"],),
    ):
        try:
            existing_manifest = json.loads(
                Path(existing_batch["manifest_path"]).read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            continue
        if existing_manifest.get("source_inbetween_job_id") == job_id:
            return {
                "status": "ALREADY_PROMOTED", "batch_id": existing_batch["id"],
                "manifest": existing_batch["manifest_path"], "idempotent": True,
            }

    project_root = (studio.root / studio.config["projects_dir"] / job["project_id"]).resolve()
    batch_id = "ibatch_" + uuid.uuid4().hex[:12]
    batch_dir = (project_root / "shots" / job["shot_id"] / "frame_batches" / batch_id).resolve()
    if not _inside(batch_dir, project_root):
        raise InbetweenBatchError("Batch directory escaped project storage")
    batch_dir.mkdir(parents=True, exist_ok=False)
    registered = False
    try:
        checkpoint_by_number = {int(row["frame_no"]): row for row in checkpoints}
        sources, copied, assets = [], [], []
        for number in range(int(job["start_frame"]), int(job["end_frame"]) + 1):
            frame = studio.db.one(
                "SELECT * FROM frames WHERE shot_id=? AND frame_no=?", (job["shot_id"], number)
            )
            if not frame:
                raise InbetweenBatchError(f"Frame {number} is not registered")
            asset = (studio.db.one("SELECT * FROM assets WHERE id=?", (frame["asset_id"],))
                     if frame["asset_id"] else None)
            if frame["asset_id"] and (
                not asset or asset["locked"] or asset["status"] == "ARCHIVED"
            ):
                raise InbetweenBatchError(f"Frame {number} asset is missing, locked or archived")
            source = Path(frame["path"]).expanduser().resolve()
            if not source.is_file():
                raise InbetweenBatchError(f"Frame {number} source is missing")
            # Endpoint keyframes may have been registered from an external source
            # directory. They are copied into the managed batch folder below.
            # AI-generated intermediate outputs must already live in project storage.
            if number in checkpoint_by_number and not _inside(source, project_root):
                raise InbetweenBatchError(f"Generated frame {number} is outside project storage")
            if asset and Path(asset["path"]).expanduser().resolve() != source:
                raise InbetweenBatchError(f"Frame {number} asset path differs from its frame row")
            digest = sha256_file(source)
            if asset and asset["sha256"] and asset["sha256"] != digest:
                raise InbetweenBatchError(f"Frame {number} source hash differs from its asset")
            width, height = image_dimensions(source)
            if (int(frame["width"]), int(frame["height"])) != (width, height):
                raise InbetweenBatchError(f"Frame {number} dimensions differ from its frame row")
            if number in checkpoint_by_number:
                cp = checkpoint_by_number[number]
                if (frame["status"] != "AI_DRAFT" or cp["output_sha256"] != digest
                        or Path(cp["output_path"]).resolve() != source):
                    raise InbetweenBatchError(f"Approved AI frame {number} no longer matches its checkpoint")
            suffix = source.suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}:
                raise InbetweenBatchError(f"Unsupported frame extension: {suffix}")
            destination = batch_dir / f"frame_{number:06d}{suffix}"
            shutil.copy2(source, destination)
            if sha256_file(destination) != digest:
                raise InbetweenBatchError(f"Copied frame {number} failed SHA-256 verification")
            new_asset_id = asset["id"] if asset else uid("ast")
            sources.append({
                "frame_id": frame["id"], "frame_no": number, "path": str(source),
                "asset_id": asset["id"] if asset else None,
                "asset_version": int(asset["version"]) if asset else None,
                "sha256": digest,
            })
            copied.append({
                "frame_no": number, "filename": destination.name, "source": str(source),
                "project_path": str(destination), "width": width, "height": height,
                "sha256": digest, "asset_id": new_asset_id,
            })
            assets.append({
                "id": new_asset_id, "frame_id": frame["id"], "frame_no": number,
                "path": str(destination), "sha256": digest, "status": frame["status"],
                "source_asset_id": asset["id"] if asset else None,
                "source_asset_version": int(asset["version"]) if asset else None,
                "existing_asset": bool(asset),
            })

        fingerprint_data = {
            "job_id": job_id, "shot_id": job["shot_id"], "fps": int(shot["fps"]),
            "frames": [(item["frame_no"], item["sha256"]) for item in copied],
        }
        fingerprint = hashlib.sha256(
            json.dumps(fingerprint_data, sort_keys=True).encode("utf-8")
        ).hexdigest()
        prior = studio.db.one(
            "SELECT * FROM frame_batches WHERE shot_id=? AND fingerprint=? AND status='IMPORTED'",
            (job["shot_id"], fingerprint),
        )
        if prior:
            shutil.rmtree(batch_dir, ignore_errors=True)
            return {"status": "ALREADY_PROMOTED", "batch_id": prior["id"],
                    "manifest": prior["manifest_path"], "idempotent": True}

        manifest = {
            "batch_id": batch_id, "project_id": job["project_id"], "shot_id": job["shot_id"],
            "fps": int(shot["fps"]), "imported_at": now(), "source_files_preserved": True,
            "passed": True, "missing_frame_numbers": [], "out_of_range_frame_numbers": [],
            "dimensions_consistent": True,
            "dimensions": [[copied[0]["width"], copied[0]["height"]]],
            "source_inbetween_job_id": job_id,
            "source_keyframes": {"start_sha256": job["source_start_sha256"],
                                 "end_sha256": job["source_end_sha256"]},
            "frames": copied,
        }
        manifest_path = batch_dir / "frame-batch-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        timestamp = now()
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            live_job = con.execute(
                "SELECT status,cancel_requested FROM inbetween_jobs WHERE id=?", (job_id,)
            ).fetchone()
            live_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (job["project_id"],)
            ).fetchone()
            live_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (job["shot_id"],)
            ).fetchone()
            if not live_job or live_job["status"] not in {"APPROVED", "REVIEWED"} or live_job["cancel_requested"]:
                raise InbetweenBatchError("In-between job state changed during promotion")
            if not live_project or live_project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}:
                raise PermissionError("Project entered a protected state during promotion")
            if (live_shot["fps"], live_shot["frame_start"], live_shot["frame_end"]) != (
                shot["fps"], shot["frame_start"], shot["frame_end"]
            ):
                raise InbetweenBatchError("Shot metadata changed during promotion")
            for source, asset in zip(sources, assets):
                current_frame = con.execute(
                    "SELECT id,path,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
                    (job["shot_id"], source["frame_no"]),
                ).fetchone()
                current_asset = (con.execute(
                    "SELECT path,version,sha256,status,locked FROM assets WHERE id=?",
                    (source["asset_id"],),
                ).fetchone() if source["asset_id"] else None)
                asset_changed = False
                if source["asset_id"]:
                    asset_changed = (
                        not current_asset or current_asset["locked"]
                        or current_asset["status"] == "ARCHIVED"
                        or Path(current_asset["path"]).resolve() != Path(source["path"])
                        or int(current_asset["version"]) != source["asset_version"]
                        or current_asset["sha256"] not in {"", source["sha256"]}
                    )
                if (not current_frame or current_frame["id"] != source["frame_id"]
                        or Path(current_frame["path"]).resolve() != Path(source["path"])
                        or current_frame["asset_id"] != source["asset_id"] or asset_changed):
                    raise InbetweenBatchError(f"Frame {source['frame_no']} changed during promotion")
                if asset["existing_asset"]:
                    next_version = int(source["asset_version"]) + 1
                    cur_asset = con.execute(
                        """UPDATE assets SET path=?,version=?,sha256=?,updated_at=?
                        WHERE id=? AND path=? AND version=? AND locked=0 AND status!='ARCHIVED'""",
                        (asset["path"], next_version, asset["sha256"], timestamp,
                         source["asset_id"], source["path"], source["asset_version"]),
                    )
                    if cur_asset.rowcount != 1:
                        raise InbetweenBatchError(f"Asset for frame {source['frame_no']} changed during promotion")
                    con.execute(
                        """INSERT INTO asset_versions
                        (asset_id,version,path,sha256,change_reason,created_at)
                        VALUES(?,?,?,?,?,?)""",
                        (source["asset_id"], next_version, asset["path"], asset["sha256"],
                         f"FrameOps batch promotion from in-between job {job_id}", timestamp),
                    )
                else:
                    con.execute(
                        """INSERT INTO assets
                        (id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at)
                        VALUES(?,?,?,?,?,1,?,0,?,?,?,?)""",
                        (asset["id"], job["project_id"], job["shot_id"], "FRAME", asset["path"],
                         asset["status"], asset["sha256"],
                         json.dumps({"generated_by": "inbetween-frameops-bridge", "job_id": job_id,
                                     "frame_no": asset["frame_no"]}, ensure_ascii=False), timestamp, timestamp),
                    )
                    con.execute(
                        """INSERT INTO asset_versions
                        (asset_id,version,path,sha256,change_reason,created_at)
                        VALUES(?,1,?,?,?,?)""",
                        (asset["id"], asset["path"], asset["sha256"],
                         f"FrameOps batch promotion from in-between job {job_id}", timestamp),
                    )
                cur = con.execute(
                    "UPDATE frames SET path=?,asset_id=? WHERE id=? AND path=? AND asset_id IS ?",
                    (asset["path"], asset["id"], source["frame_id"], source["path"], source["asset_id"]),
                )
                if cur.rowcount != 1:
                    raise InbetweenBatchError(f"Frame {source['frame_no']} changed before registration")
            con.execute(
                """INSERT INTO frame_batches
                (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,fingerprint,
                 manifest_path,preview_path,created_at,updated_at,previous_fps,previous_frame_start,previous_frame_end)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (batch_id, job["project_id"], job["shot_id"], "IMPORTED", int(shot["fps"]),
                 int(job["start_frame"]), int(job["end_frame"]), len(copied), fingerprint,
                 str(manifest_path), "", timestamp, timestamp, int(shot["fps"]),
                 int(shot["frame_start"]), int(shot["frame_end"])),
            )
        registered = True
        log_event(studio.db, "ANIMATION", "user", "inbetween_job_promoted_to_frame_batch",
                  "frame_batch", batch_id,
                  {"job_id": job_id, "shot_id": job["shot_id"], "frame_count": len(copied)})
        return {"status": "IMPORTED", "batch_id": batch_id, "manifest": str(manifest_path),
                "imported_frames": len(copied), "fps": int(shot["fps"]),
                "source_inbetween_job_id": job_id, "source_files_preserved": True,
                "idempotent": False}
    except Exception:
        if not registered:
            shutil.rmtree(batch_dir, ignore_errors=True)
        raise
