"""FrameOps: resumable verification, auditable retiming and batch lifecycle operations.

FPS conversion is copy-on-write: source images remain untouched while a derived frame
batch becomes active. Sampling can drop or repeat existing drawings; it never claims
to synthesize in-between artwork or modify OpenToonz scenes.
"""
from __future__ import annotations

import hashlib
import math
import json
import os
import shutil
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .util import log_event, now

BLOCKING_PROJECT_STATES = {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}
FPS_STRATEGIES = {"keep-frame-numbers", "resample", "drop-frames", "duplicate-frames"}


class FrameOpsError(ValueError):
    """Invalid FrameOps request or state transition."""



@contextmanager
def _job_lock(studio, job_id: str):
    """Hold an OS-level per-job lock; the OS releases it if the process crashes."""
    lock_dir = Path(studio.db.path).parent / ".frameops-locks"
    lock_dir.mkdir(parents=True, exist_ok=True)
    lock_name = hashlib.sha256(str(job_id).encode("utf-8")).hexdigest() + ".lock"
    lock_path = lock_dir / lock_name
    handle = lock_path.open("a+b")
    locked = False
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                locked = True
            except OSError as exc:
                raise FrameOpsError("FrameOps job is already being processed by another runner") from exc
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except BlockingIOError as exc:
                raise FrameOpsError("FrameOps job is already being processed by another runner") from exc
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()
        else:
            handle.close()


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS frame_ops_jobs (
          id TEXT PRIMARY KEY, batch_id TEXT NOT NULL, project_id TEXT NOT NULL,
          shot_id TEXT NOT NULL, status TEXT NOT NULL, total_frames INTEGER NOT NULL,
          verified_frames INTEGER NOT NULL DEFAULT 0, failed_frames INTEGER NOT NULL DEFAULT 0,
          batch_size INTEGER NOT NULL DEFAULT 25, cancel_requested INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS frame_ops_checkpoints (
          job_id TEXT NOT NULL REFERENCES frame_ops_jobs(id) ON DELETE CASCADE,
          frame_no INTEGER NOT NULL, status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
          expected_sha256 TEXT NOT NULL, actual_sha256 TEXT DEFAULT '', message TEXT DEFAULT '',
          updated_at TEXT NOT NULL, PRIMARY KEY(job_id, frame_no)
        );
        CREATE TABLE IF NOT EXISTS frame_ops_fps_plans (
          id TEXT PRIMARY KEY, batch_id TEXT NOT NULL, project_id TEXT NOT NULL,
          shot_id TEXT NOT NULL, source_fps INTEGER NOT NULL, target_fps INTEGER NOT NULL,
          strategy TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
          created_at TEXT NOT NULL, approved_at TEXT DEFAULT '',
          status TEXT NOT NULL DEFAULT 'PLANNED', output_batch_id TEXT NOT NULL DEFAULT '',
          backup_manifest_path TEXT NOT NULL DEFAULT '', backup_sha256 TEXT NOT NULL DEFAULT '',
          completed_at TEXT NOT NULL DEFAULT '', rolled_back_at TEXT NOT NULL DEFAULT '',
          error_text TEXT NOT NULL DEFAULT ''
        );
        """)
        fps_columns = {
            row["name"] for row in con.execute("PRAGMA table_info(frame_ops_fps_plans)").fetchall()
        }
        fps_migrations = {
            "status": "TEXT NOT NULL DEFAULT 'PLANNED'",
            "output_batch_id": "TEXT NOT NULL DEFAULT ''",
            "backup_manifest_path": "TEXT NOT NULL DEFAULT ''",
            "backup_sha256": "TEXT NOT NULL DEFAULT ''",
            "completed_at": "TEXT NOT NULL DEFAULT ''",
            "rolled_back_at": "TEXT NOT NULL DEFAULT ''",
            "error_text": "TEXT NOT NULL DEFAULT ''",
        }
        for column, definition in fps_migrations.items():
            if column not in fps_columns:
                con.execute(f"ALTER TABLE frame_ops_fps_plans ADD COLUMN {column} {definition}")
        # Preserve explicitly approved plans created by the pre-executor version.
        con.execute(
            "UPDATE frame_ops_fps_plans SET status='APPROVED' WHERE approved=1 AND status='PLANNED'"
        )
        con.execute("CREATE INDEX IF NOT EXISTS idx_frame_ops_jobs_batch ON frame_ops_jobs(batch_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_frame_ops_checkpoints_status ON frame_ops_checkpoints(job_id,status)")


def _get_batch(studio, batch_id: str) -> dict:
    batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (batch_id,))
    if not batch:
        raise FrameOpsError(f"Frame batch not found: {batch_id}")
    if batch["status"] != "IMPORTED":
        raise FrameOpsError(f"Frame batch must be IMPORTED (current: {batch['status']})")
    return batch


def _read_manifest(batch: dict) -> tuple[Path, dict]:
    path = Path(batch["manifest_path"]).expanduser().resolve()
    if not path.is_file():
        raise FrameOpsError(f"Frame batch manifest is missing: {path}")
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FrameOpsError(f"Cannot read frame batch manifest: {exc}") from exc
    frames = manifest.get("frames")
    if not isinstance(frames, list) or not frames:
        raise FrameOpsError("Manifest must contain a non-empty frames array")
    numbers = [int(x["frame_no"]) for x in frames]
    if len(numbers) != len(set(numbers)):
        raise FrameOpsError("Manifest contains duplicate frame numbers")
    return path, manifest


def _safe_frame_path(studio, batch: dict, value: str) -> Path:
    candidate = Path(value).expanduser().resolve()
    project_root = (studio.root / studio.config["projects_dir"] / batch["project_id"]).resolve()
    try:
        candidate.relative_to(project_root)
    except ValueError as exc:
        raise FrameOpsError(f"Frame path escapes project workspace: {candidate}") from exc
    if not candidate.is_file():
        raise FileNotFoundError(candidate)
    return candidate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_verify_job(studio, batch_id: str, batch_size: int = 25) -> dict:
    if not 1 <= int(batch_size) <= 1000:
        raise FrameOpsError("batch_size must be between 1 and 1000")
    _ensure_schema(studio)
    batch = _get_batch(studio, batch_id)
    _, manifest = _read_manifest(batch)
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (batch["project_id"],))
    if not project:
        raise FrameOpsError("Owning project no longer exists")
    job_id = "fop_" + uuid.uuid4().hex[:12]
    timestamp = now()
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_ops_jobs
            (id,batch_id,project_id,shot_id,status,total_frames,batch_size,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (job_id, batch_id, batch["project_id"], batch["shot_id"], "READY",
             len(manifest["frames"]), int(batch_size), timestamp, timestamp),
        )
        for item in manifest["frames"]:
            frame_no = int(item["frame_no"])
            expected = str(item.get("sha256") or "").lower()
            if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
                raise FrameOpsError(f"Frame {frame_no} has no valid SHA-256 in manifest")
            con.execute(
                """INSERT INTO frame_ops_checkpoints
                (job_id,frame_no,status,expected_sha256,updated_at) VALUES(?,?,?,?,?)""",
                (job_id, frame_no, "PENDING", expected, timestamp),
            )
    log_event(studio.db, "FRAMEOPS", "user", "frame_ops_job_created", "frame_ops_job",
              job_id, {"batch_id": batch_id, "frames": len(manifest["frames"]), "batch_size": batch_size})
    return get_job(studio, job_id)


def _sync_production_task(studio, job: dict) -> None:
    from .task_engine import ProductionTaskEngine

    status_map = {"PAUSED": "RETRY_WAIT"}
    task_status = status_map.get(job["status"], job["status"])
    engine = ProductionTaskEngine(studio)
    engine.register_external(
        job["project_id"], "FRAMEOPS", job["id"],
        "Frame verification: " + job["id"], status=task_status,
        task_type="FRAMEOPS",
        metadata={"batch_id": job["batch_id"], "shot_id": job["shot_id"],
                  "total_frames": job["total_frames"]},
    )
    engine.sync_external_status("FRAMEOPS", job["id"], task_status, metadata={
        "domain_status": job["status"], "verified_frames": job.get("verified_frames", 0),
        "failed_frames": job.get("failed_frames", 0),
    })


def get_job(studio, job_id: str) -> dict:
    _ensure_schema(studio)
    job = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
    if not job:
        raise FrameOpsError(f"FrameOps job not found: {job_id}")
    job["checkpoints"] = studio.db.rows(
        "SELECT * FROM frame_ops_checkpoints WHERE job_id=? ORDER BY frame_no", (job_id,))
    _sync_production_task(studio, job)
    return job


def _guard_project(studio, job: dict) -> str:
    row = studio.db.one("SELECT status FROM projects WHERE id=?", (job["project_id"],))
    if not row:
        return "BLOCKED"
    return row["status"]


def _verify_one(studio, batch: dict, frame: dict) -> tuple[bool, str, str]:
    path = _safe_frame_path(studio, batch, frame["project_path"])
    actual = _sha256(path)
    expected = str(frame["sha256"]).lower()
    if actual != expected:
        return False, actual, "SHA-256 mismatch"
    from .frames import image_dimensions
    width, height = image_dimensions(path)
    if int(width) != int(frame["width"]) or int(height) != int(frame["height"]):
        return False, actual, f"Image dimensions changed: expected {frame['width']}x{frame['height']}, got {width}x{height}"
    return True, actual, "verified"


def _run_job_locked(studio, job_id: str, batch_size: int | None = None) -> dict:
    _ensure_schema(studio)
    job = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
    if not job:
        raise FrameOpsError(f"FrameOps job not found: {job_id}")
    if job["status"] in {"COMPLETED", "CANCELLED"}:
        return get_job(studio, job_id)
    if job["cancel_requested"]:
        with studio.db.connect() as con:
            con.execute(
                """UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=?
                WHERE id=? AND cancel_requested=1 AND status NOT IN ('COMPLETED','CANCELLED')""",
                (now(), job_id),
            )
        log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id, {})
        return get_job(studio, job_id)
    if job["status"] != "READY":
        raise FrameOpsError(
            f"Job is not ready to run (current status: {job['status']}); "
            "use frame-ops-resume for a stale RUNNING job"
        )
    batch = _get_batch(studio, job["batch_id"])
    manifest_path, manifest = _read_manifest(batch)
    by_number = {int(x["frame_no"]): x for x in manifest["frames"]}
    limit = int(batch_size or job["batch_size"])
    if not 1 <= limit <= 1000:
        raise FrameOpsError("batch_size must be between 1 and 1000")
    cancelled_during_claim = False
    # Claim the job with a compare-and-set update. Without this guard two CLI
    # processes can both read PENDING checkpoints and process the same frame.
    # The claim is intentionally short; pause/cancel are observed at frame boundaries.
    with studio.db.connect() as con:
        cur = con.execute(
            """UPDATE frame_ops_jobs SET status='RUNNING',batch_size=?,updated_at=?
            WHERE id=? AND status='READY' AND cancel_requested=0""",
            (limit, now(), job_id),
        )
        if cur.rowcount != 1:
            latest = con.execute("SELECT status,cancel_requested FROM frame_ops_jobs WHERE id=?",
                                 (job_id,)).fetchone()
            if latest is None:
                raise FrameOpsError(f"FrameOps job not found: {job_id}")
            if latest["cancel_requested"]:
                con.execute(
                    """UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=?
                    WHERE id=? AND cancel_requested=1 AND status='READY'""",
                    (now(), job_id),
                )
                cancelled_during_claim = True
            else:
                cancelled_during_claim = False
            if not cancelled_during_claim:
                raise FrameOpsError(
                    f"Job cannot be claimed (current status: {latest['status']}); "
                    "another runner may already own it"
                )
    if cancelled_during_claim:
        log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job",
                  job_id, {"cancelled_during_claim": True})
        return get_job(studio, job_id)

    processed = 0
    for checkpoint in studio.db.rows(
        "SELECT * FROM frame_ops_checkpoints WHERE job_id=? AND status='PENDING' ORDER BY frame_no",
        (job_id,),
    ):
        current = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
        if current["cancel_requested"]:
            with studio.db.connect() as con:
                con.execute("UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=? WHERE id=?", (now(), job_id))
            log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id, {})
            break
        project_status = _guard_project(studio, current)
        if project_status in BLOCKING_PROJECT_STATES:
            with studio.db.connect() as con:
                con.execute("UPDATE frame_ops_jobs SET status='PAUSED',updated_at=? WHERE id=?", (now(), job_id))
            log_event(studio.db, "FRAMEOPS", "system", "frame_ops_paused_by_project", "frame_ops_job",
                      job_id, {"project_status": project_status})
            break
        item = by_number.get(int(checkpoint["frame_no"]))
        ok, actual, message = (False, "", "Frame is missing from manifest")
        if item:
            try:
                ok, actual, message = _verify_one(studio, batch, item)
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
        status = "VERIFIED" if ok else "FAILED"
        with studio.db.connect() as con:
            con.execute(
                """UPDATE frame_ops_checkpoints SET status=?,attempts=attempts+1,
                actual_sha256=?,message=?,updated_at=? WHERE job_id=? AND frame_no=?""",
                (status, actual, message, now(), job_id, checkpoint["frame_no"]),
            )
            con.execute(
                """UPDATE frame_ops_jobs SET verified_frames=(SELECT COUNT(*) FROM frame_ops_checkpoints WHERE job_id=? AND status='VERIFIED'),
                failed_frames=(SELECT COUNT(*) FROM frame_ops_checkpoints WHERE job_id=? AND status='FAILED'),
                updated_at=? WHERE id=?""", (job_id, job_id, now(), job_id)
            )
        log_event(studio.db, "FRAMEOPS", "system", "frame_ops_frame_" + status.lower(),
                  "frame", f"{job['shot_id']}:{checkpoint['frame_no']}",
                  {"job_id": job_id, "attempt": int(checkpoint["attempts"]) + 1, "message": message})
        processed += 1
        if processed >= limit:
            break
    latest = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
    if latest["status"] == "RUNNING":
        counts = studio.db.one(
            "SELECT SUM(CASE WHEN status='PENDING' THEN 1 ELSE 0 END) AS pending, "
            "SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed "
            "FROM frame_ops_checkpoints WHERE job_id=?", (job_id,))
        status = "COMPLETED" if not counts["pending"] and not counts["failed"] else (
            "FAILED" if not counts["pending"] and counts["failed"] else "READY")
        # Resolve a late cancellation atomically with finalization so a request
        # arriving after the last frame cannot be overwritten by COMPLETED.
        with studio.db.connect() as con:
            con.execute(
                """UPDATE frame_ops_jobs
                SET status=CASE WHEN cancel_requested=1 THEN 'CANCELLED' ELSE ? END,
                    updated_at=?
                WHERE id=? AND status='RUNNING'""",
                (status, now(), job_id),
            )
        final_status = studio.db.one("SELECT status FROM frame_ops_jobs WHERE id=?", (job_id,))["status"]
        if final_status == "CANCELLED":
            log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id,
                      {"cancelled_during_finalization": True})
    log_event(studio.db, "FRAMEOPS", "system", "frame_ops_run_batch", "frame_ops_job",
              job_id, {"processed": processed, "manifest": str(manifest_path)})
    return get_job(studio, job_id)



def run_job(studio, job_id: str, batch_size: int | None = None) -> dict:
    """Run one bounded batch while holding a process-safe per-job lock."""
    with _job_lock(studio, job_id):
        return _run_job_locked(studio, job_id, batch_size)



def resume_job(studio, job_id: str, batch_size: int | None = None) -> dict:
    # Acquiring the same OS lock proves no runner currently owns this job. If the
    # previous process crashed, the OS has released its lock and RUNNING is stale.
    with _job_lock(studio, job_id):
        job = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
        if not job:
            raise FrameOpsError(f"FrameOps job not found: {job_id}")
        if job["status"] == "CANCELLED":
            raise FrameOpsError("Cancelled jobs cannot be resumed; create a new verification job")
        if job["cancel_requested"]:
            with studio.db.connect() as con:
                con.execute(
                    "UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=? WHERE id=? AND cancel_requested=1",
                    (now(), job_id),
                )
            log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id,
                      {"recovered_cancel_request": True})
            return get_job(studio, job_id)
        if _guard_project(studio, job) in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        if job["status"] not in {"READY", "PAUSED", "RUNNING"}:
            raise FrameOpsError(
                f"Job cannot be resumed from {job['status']}; retry failed frames instead"
            )
        with studio.db.connect() as con:
            cur = con.execute(
                """UPDATE frame_ops_jobs SET status='READY',updated_at=?
                WHERE id=? AND status=? AND cancel_requested=0""",
                (now(), job_id, job["status"]),
            )
            if cur.rowcount != 1:
                latest = con.execute(
                    "SELECT status,cancel_requested FROM frame_ops_jobs WHERE id=?", (job_id,)
                ).fetchone()
                if latest and latest["cancel_requested"]:
                    con.execute(
                        """UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=?
                        WHERE id=? AND cancel_requested=1""",
                        (now(), job_id),
                    )
                    cancelled_during_resume = True
                else:
                    raise FrameOpsError("Job state changed while attempting recovery")
            else:
                cancelled_during_resume = False
        if cancelled_during_resume:
            log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id,
                      {"cancelled_during_resume": True})
            return get_job(studio, job_id)
        log_event(studio.db, "FRAMEOPS", "user", "frame_ops_resumed", "frame_ops_job", job_id,
                  {"recovered_stale_running": job["status"] == "RUNNING"})
        return _run_job_locked(studio, job_id, batch_size)


def retry_failed(studio, job_id: str, frame_no: int | None = None) -> dict:
    # Retry mutates checkpoint state, so it must share the runner lock. Otherwise
    # it could reset FAILED rows while another process is finalizing the same job.
    with _job_lock(studio, job_id):
        _ensure_schema(studio)
        job = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
        if not job:
            raise FrameOpsError(f"FrameOps job not found: {job_id}")
        if job["status"] == "CANCELLED":
            raise FrameOpsError("Cancelled jobs cannot be retried; create a new verification job")
        if job["status"] == "COMPLETED":
            raise FrameOpsError("Completed jobs do not have retryable checkpoints")
        if job["cancel_requested"]:
            with studio.db.connect() as con:
                con.execute(
                    """UPDATE frame_ops_jobs SET status='CANCELLED',updated_at=?
                    WHERE id=? AND cancel_requested=1""",
                    (now(), job_id),
                )
            log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancelled", "frame_ops_job", job_id,
                      {"cancelled_before_retry": True})
            return get_job(studio, job_id)
        if _guard_project(studio, job) in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        with studio.db.connect() as con:
            if frame_no is None:
                cur = con.execute(
                    """UPDATE frame_ops_checkpoints SET status='PENDING',message='',updated_at=?
                    WHERE job_id=? AND status='FAILED'""",
                    (now(), job_id),
                )
            else:
                cur = con.execute(
                    """UPDATE frame_ops_checkpoints SET status='PENDING',message='',updated_at=?
                    WHERE job_id=? AND frame_no=? AND status='FAILED'""",
                    (now(), job_id, int(frame_no)),
                )
            if not cur.rowcount:
                raise FrameOpsError("No matching FAILED checkpoint to retry")
            con.execute(
                """UPDATE frame_ops_jobs SET status='READY',
                failed_frames=(SELECT COUNT(*) FROM frame_ops_checkpoints WHERE job_id=? AND status='FAILED'),
                updated_at=? WHERE id=?""",
                (job_id, now(), job_id),
            )
        log_event(studio.db, "FRAMEOPS", "user", "frame_ops_retry_requested", "frame_ops_job",
                  job_id, {"frame_no": frame_no})
        return _run_job_locked(studio, job_id)


def cancel_job(studio, job_id: str) -> dict:
    _ensure_schema(studio)
    with studio.db.connect() as con:
        cur = con.execute(
            """UPDATE frame_ops_jobs
            SET cancel_requested=1,
                status=CASE WHEN status='RUNNING' THEN status ELSE 'CANCELLED' END,
                updated_at=?
            WHERE id=? AND status NOT IN ('COMPLETED','CANCELLED')""",
            (now(), job_id),
        )
        if not cur.rowcount:
            raise FrameOpsError("Job not found or already terminal")
    log_event(studio.db, "FRAMEOPS", "user", "frame_ops_cancel_requested", "frame_ops_job", job_id,
              {"finalized_immediately": get_job(studio, job_id)["status"] == "CANCELLED"})
    return get_job(studio, job_id)


def _fps_output_sources(frame_count: int, source_fps: int, target_fps: int, strategy: str) -> list[int]:
    if frame_count < 1:
        raise FrameOpsError("FPS conversion requires at least one frame")
    if strategy == "keep-frame-numbers":
        return list(range(frame_count))
    if strategy == "drop-frames" and target_fps >= source_fps:
        raise FrameOpsError("drop-frames requires target_fps lower than source_fps")
    if strategy == "duplicate-frames" and target_fps <= source_fps:
        raise FrameOpsError("duplicate-frames requires target_fps higher than source_fps")
    output_count = max(1, (frame_count * target_fps + source_fps // 2) // source_fps)
    # Sample each destination frame at its temporal midpoint. This is nearest-frame
    # retiming: it can drop or repeat drawings, but does not synthesize in-betweens.
    return [
        max(0, min(
            frame_count - 1,
            int(math.ceil((index + 0.5) * source_fps / target_fps - 1.0)),
        ))
        for index in range(output_count)
    ]


def create_fps_plan(studio, batch_id: str, target_fps: int, strategy: str) -> dict:
    _ensure_schema(studio)
    batch = _get_batch(studio, batch_id)
    target_fps = int(target_fps)
    if not 1 <= target_fps <= 240:
        raise FrameOpsError("target_fps must be between 1 and 240")
    if target_fps == int(batch["fps"]):
        raise FrameOpsError("target_fps is already the source FPS; conversion would be a no-op")
    if strategy not in FPS_STRATEGIES:
        raise FrameOpsError(f"strategy must be one of: {', '.join(sorted(FPS_STRATEGIES))}")
    # Validate direction before approval so the plan cannot be approved with
    # a strategy that cannot execute for this source/target ratio.
    manifest_path, manifest = _read_manifest(batch)
    frame_count = len(manifest["frames"])
    output_sources = _fps_output_sources(frame_count, int(batch["fps"]), target_fps, strategy)
    plan_id = "fps_" + uuid.uuid4().hex[:12]
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_ops_fps_plans
            (id,batch_id,project_id,shot_id,source_fps,target_fps,strategy,created_at,status)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            (plan_id, batch_id, batch["project_id"], batch["shot_id"], int(batch["fps"]),
             target_fps, strategy, now(), "PLANNED"),
        )
    result = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    result["status"] = "AWAITING_USER_APPROVAL"
    result["execution_status"] = "AWAITING_APPROVAL"
    result["source_frame_count"] = frame_count
    result["estimated_output_frame_count"] = len(output_sources)
    result["preserves_duration"] = strategy != "keep-frame-numbers"
    log_event(studio.db, "FRAMEOPS", "user", "frame_fps_plan_created", "fps_plan", plan_id,
              {"batch_id": batch_id, "source_fps": batch["fps"], "target_fps": target_fps,
               "strategy": strategy, "estimated_output_frame_count": len(output_sources)})
    return result


def approve_fps_plan(studio, plan_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required before FPS conversion can execute")
    _ensure_schema(studio)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        plan = con.execute("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,)).fetchone()
        if not plan:
            raise FrameOpsError("FPS plan not found")
        if plan["status"] != "PLANNED" or plan["approved"]:
            raise FrameOpsError("FPS plan is not awaiting approval")
        batch = con.execute("SELECT * FROM frame_batches WHERE id=?", (plan["batch_id"],)).fetchone()
        if not batch or batch["status"] != "IMPORTED":
            raise FrameOpsError("Source frame batch is no longer imported")
        project = con.execute("SELECT status FROM projects WHERE id=?", (plan["project_id"],)).fetchone()
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        con.execute(
            "UPDATE frame_ops_fps_plans SET approved=1,approved_at=?,status='APPROVED' WHERE id=?",
            (now(), plan_id),
        )
    log_event(studio.db, "FRAMEOPS", "user", "frame_fps_plan_approved", "fps_plan", plan_id,
              {"execution": "READY_FOR_EXPLICIT_EXECUTION"})
    result = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    result["execution_status"] = "READY"
    return result


def execute_fps_plan(studio, plan_id: str) -> dict:
    """Create a new retimed batch while preserving a complete source snapshot."""
    _ensure_schema(studio)
    plan = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    if not plan:
        raise FrameOpsError("FPS plan not found")
    if not plan["approved"] or plan["status"] != "APPROVED":
        raise PermissionError("FPS plan must be explicitly approved before execution")
    source_batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (plan["batch_id"],))
    if not source_batch or source_batch["status"] != "IMPORTED":
        raise FrameOpsError("Source frame batch is no longer imported")
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (plan["project_id"],))
    if not project or project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    shot = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (plan["shot_id"],)
    )
    if (shot["fps"], shot["frame_start"], shot["frame_end"]) != (
        source_batch["fps"], source_batch["frame_start"], source_batch["frame_end"]
    ):
        raise FrameOpsError("Shot metadata no longer matches the source batch")
    active_job = studio.db.one(
        """SELECT id,status FROM frame_ops_jobs
        WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED','FAILED','BLOCKED')
        LIMIT 1""",
        (source_batch["id"],),
    )
    if active_job:
        raise FrameOpsError(
            f"FrameOps job {active_job['id']} is {active_job['status']}; finish or cancel it before FPS conversion"
        )

    source_manifest_path, source_manifest = _read_manifest(source_batch)
    source_items = sorted(source_manifest["frames"], key=lambda item: int(item["frame_no"]))
    expected_source_numbers = list(
        range(int(source_batch["frame_start"]), int(source_batch["frame_end"]) + 1)
    )
    actual_source_numbers = [int(item["frame_no"]) for item in source_items]
    if actual_source_numbers != expected_source_numbers:
        raise FrameOpsError(
            "FPS conversion requires a complete, contiguous source batch; fill missing frames first"
        )
    source_paths = []
    for item in source_items:
        path = _safe_frame_path(studio, source_batch, item["project_path"])
        if _sha256(path) != item.get("sha256"):
            raise FrameOpsError(f"Source frame hash mismatch: {path}")
        source_paths.append(path)
    source_numbers = [int(item["frame_no"]) for item in source_items]
    source_number_set = set(source_numbers)
    all_shot_rows = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (source_batch["shot_id"],)
    )
    source_rows = [row for row in all_shot_rows if int(row["frame_no"]) in source_number_set]
    source_rows_by_no = {int(row["frame_no"]): row for row in source_rows}
    if len(source_rows_by_no) != len(source_items):
        raise FrameOpsError("Database frame rows do not match the source batch manifest")
    output_numbers_preview = (
        [int(item["frame_no"]) for item in source_items]
        if plan["strategy"] == "keep-frame-numbers"
        else list(range(int(source_batch["frame_start"]),
                        int(source_batch["frame_start"]) + len(_fps_output_sources(
                            len(source_items), int(plan["source_fps"]), int(plan["target_fps"]), plan["strategy"]
                        ))))
    )
    other_frame_numbers = {
        int(row["frame_no"]) for row in all_shot_rows
        if int(row["frame_no"]) not in source_number_set
    }
    collisions = sorted(set(output_numbers_preview).intersection(other_frame_numbers))
    if collisions:
        raise FrameOpsError(
            "FPS output frame numbers collide with another active batch: " + str(collisions)
        )
    source_assets = []
    for item, path in zip(source_items, source_paths):
        frame_row = source_rows_by_no.get(int(item["frame_no"]))
        if not frame_row or Path(frame_row["path"]).resolve() != path:
            raise FrameOpsError(f"Source database frame record mismatch at frame {item['frame_no']}")
        if (frame_row["width"], frame_row["height"]) != (int(item["width"]), int(item["height"])):
            raise FrameOpsError(f"Source database dimensions mismatch at frame {item['frame_no']}")
        if frame_row["asset_id"]:
            asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame_row["asset_id"],))
            if not asset:
                raise FrameOpsError(f"Frame asset {frame_row['asset_id']} is missing")
            if asset["locked"]:
                raise PermissionError(f"Frame asset {asset['id']} is locked")
            if (Path(asset["path"]).resolve() != path or asset["sha256"] != item.get("sha256")
                    or asset["version"] < 1 or asset["status"] == "ARCHIVED"):
                raise FrameOpsError(
                    f"Frame asset {asset['id']} differs from the imported frame; re-import or resolve its revision first"
                )
            source_assets.append({
                "id": asset["id"], "path": asset["path"], "version": asset["version"],
                "sha256": asset["sha256"], "locked": asset["locked"], "status": asset["status"],
            })

    source_rows_snapshot = [dict(row) for row in source_rows]
    shot_snapshot = dict(shot)
    source_batch_snapshot = dict(source_batch)
    source_asset_ids = {asset["id"] for asset in source_assets}
    if len(source_asset_ids) != len(source_assets):
        raise FrameOpsError("Source batch contains duplicate frame asset references")

    source_indices = _fps_output_sources(
        len(source_items), int(plan["source_fps"]), int(plan["target_fps"]), plan["strategy"]
    )
    output_start = int(source_batch["frame_start"])
    output_numbers = (
        [int(item["frame_no"]) for item in source_items]
        if plan["strategy"] == "keep-frame-numbers"
        else list(range(output_start, output_start + len(source_indices)))
    )
    output_end = (
        int(source_batch["frame_end"])
        if plan["strategy"] == "keep-frame-numbers"
        else output_start + len(source_indices) - 1
    )
    batch_id = uuid.uuid4().hex[:12]
    project_root = (studio.root / studio.config["projects_dir"] / plan["project_id"]).resolve()
    batch_dir = project_root / "shots" / plan["shot_id"] / "frame_batches" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=False)
    created_at = now()
    output_items = []
    output_frame_rows = []
    output_asset_ids = []
    try:
        for output_index, source_index in enumerate(source_indices):
            source_item = source_items[source_index]
            frame_no = output_numbers[output_index]
            source_path = source_paths[source_index]
            suffix = source_path.suffix.lower()
            dest = batch_dir / f"frame_{frame_no:06d}{suffix}"
            shutil.copy2(source_path, dest)
            digest = _sha256(dest)
            if digest != source_item["sha256"]:
                raise FrameOpsError(f"Copied output frame hash mismatch: {dest.name}")
            asset_id = "ast_" + uuid.uuid4().hex[:12]
            frame_id = "frm_" + uuid.uuid4().hex[:12]
            item = {
                "frame_no": frame_no, "source_frame_no": int(source_item["frame_no"]),
                "project_path": str(dest), "filename": dest.name, "sha256": digest,
                "width": int(source_item["width"]), "height": int(source_item["height"]),
                "asset_id": asset_id, "source_batch_id": source_batch["id"],
            }
            output_items.append(item)
            output_asset_ids.append(asset_id)
            output_frame_rows.append({
                "id": frame_id, "shot_id": plan["shot_id"], "frame_no": frame_no,
                "path": str(dest), "width": int(source_item["width"]), "height": int(source_item["height"]),
                "status": "AI_DRAFT", "asset_id": asset_id, "created_at": created_at,
            })

        source_duration = len(source_items) / float(plan["source_fps"])
        output_duration = len(output_items) / float(plan["target_fps"])
        duration_delta = output_duration - source_duration
        output_manifest = {
            "batch_id": batch_id, "project_id": plan["project_id"], "shot_id": plan["shot_id"],
            "fps": int(plan["target_fps"]), "frame_start": output_start, "frame_end": output_end,
            "frame_count": len(output_items), "source_files_preserved": True,
            "conversion": {
                "plan_id": plan_id, "source_batch_id": source_batch["id"],
                "source_fps": int(plan["source_fps"]), "target_fps": int(plan["target_fps"]),
                "strategy": plan["strategy"], "sampling": "nearest-frame temporal midpoint",
                "source_duration_seconds": round(source_duration, 6),
                "output_duration_seconds": round(output_duration, 6),
                "duration_delta_seconds": round(duration_delta, 6),
                "generated_inbetweens": False,
            },
            "frames": output_items,
        }
        output_manifest_path = batch_dir / "frame-batch-manifest.json"
        output_manifest_path.write_text(
            json.dumps(output_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        preview = {}
        try:
            from .frames import create_batch_preview
            preview = create_batch_preview(output_manifest_path)
        except Exception as preview_error:
            output_manifest["preview_error"] = str(preview_error)
            output_manifest_path.write_text(
                json.dumps(output_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        backup = {
            "schema_version": 1, "plan_id": plan_id,
            "source_batch": source_batch_snapshot, "source_shot": shot_snapshot,
            "source_frames": source_rows_snapshot, "source_assets": source_assets,
            "output_frames": output_frame_rows, "output_asset_ids": output_asset_ids,
            "output_assets": [
                {"id": item["asset_id"], "path": item["project_path"], "version": 1,
                 "sha256": item["sha256"], "locked": 0, "status": "AI_DRAFT"}
                for item in output_items
            ],
        }
        backup_path = batch_dir / "fps-rollback-backup.json"
        backup_bytes = json.dumps(backup, ensure_ascii=False, indent=2).encode("utf-8")
        backup_path.write_bytes(backup_bytes)
        backup_hash = hashlib.sha256(backup_bytes).hexdigest()

        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_plan = con.execute(
                "SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,)
            ).fetchone()
            current_batch = con.execute(
                "SELECT * FROM frame_batches WHERE id=?", (source_batch["id"],)
            ).fetchone()
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (plan["shot_id"],)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (plan["project_id"],)
            ).fetchone()
            if not current_plan or current_plan["status"] != "APPROVED" or not current_plan["approved"]:
                raise FrameOpsError("FPS plan state changed before execution")
            if not current_batch or current_batch["status"] != "IMPORTED":
                raise FrameOpsError("Source frame batch state changed before execution")
            if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state before FPS conversion")
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                source_batch["fps"], source_batch["frame_start"], source_batch["frame_end"]
            ):
                raise FrameOpsError("Shot metadata changed while FPS output files were being prepared")
            pending_job = con.execute(
                """SELECT id FROM frame_ops_jobs
                WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED','FAILED','BLOCKED')
                LIMIT 1""",
                (source_batch["id"],),
            ).fetchone()
            if pending_job:
                raise FrameOpsError(f"FrameOps job {pending_job['id']} became active during FPS conversion")
            current_all_frames = [
                dict(row) for row in con.execute(
                    "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (plan["shot_id"],)
                ).fetchall()
            ]
            current_frames = [
                row for row in current_all_frames if int(row["frame_no"]) in source_number_set
            ]
            if current_frames != source_rows_snapshot:
                raise FrameOpsError("Source frame records changed while FPS output files were being prepared")
            current_other_numbers = {
                int(row["frame_no"]) for row in current_all_frames
                if int(row["frame_no"]) not in source_number_set
            }
            collisions = sorted(set(output_numbers).intersection(current_other_numbers))
            if collisions:
                raise FrameOpsError(
                    "FPS output frame numbers were claimed by another batch during preparation: "
                    + str(collisions)
                )
            for item, source_path in zip(source_items, source_paths):
                if _sha256(source_path) != item.get("sha256"):
                    raise FrameOpsError(
                        f"Source frame changed while FPS output files were being prepared: {source_path}"
                    )
            for asset_snapshot in source_assets:
                current_asset = con.execute(
                    "SELECT path,version,sha256,locked,status FROM assets WHERE id=?",
                    (asset_snapshot["id"],),
                ).fetchone()
                if (not current_asset or current_asset["locked"]
                        or current_asset["path"] != asset_snapshot["path"]
                        or current_asset["version"] != asset_snapshot["version"]
                        or current_asset["sha256"] != asset_snapshot["sha256"]
                        or current_asset["status"] != asset_snapshot["status"]):
                    raise FrameOpsError(f"Frame asset {asset_snapshot['id']} changed during FPS preparation")

            for source_frame in source_rows_snapshot:
                deleted = con.execute(
                    "DELETE FROM frames WHERE id=? AND shot_id=? AND path=?",
                    (source_frame["id"], source_frame["shot_id"], source_frame["path"]),
                )
                if deleted.rowcount != 1:
                    raise FrameOpsError("Source frame changed during FPS registration")
            for asset_snapshot in source_assets:
                updated = con.execute(
                    "UPDATE assets SET status='ARCHIVED',updated_at=? WHERE id=? AND locked=0 AND version=? AND path=?",
                    (now(), asset_snapshot["id"], asset_snapshot["version"], asset_snapshot["path"]),
                )
                if updated.rowcount != 1:
                    raise FrameOpsError(f"Could not archive source asset {asset_snapshot['id']}")
            for item, frame_row in zip(output_items, output_frame_rows):
                con.execute(
                    """INSERT INTO assets
                    (id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (item["asset_id"], plan["project_id"], plan["shot_id"], "FRAME",
                     item["project_path"], 1, "AI_DRAFT", 0, item["sha256"],
                     f"FPS conversion {plan_id}; source frame {item['source_frame_no']}",
                     created_at, created_at),
                )
                con.execute(
                    """INSERT INTO asset_versions
                    (asset_id,version,path,sha256,change_reason,created_at)
                    VALUES(?,?,?,?,?,?)""",
                    (item["asset_id"], 1, item["project_path"], item["sha256"],
                     f"Output of FPS conversion {plan_id}", created_at),
                )
                con.execute(
                    """INSERT INTO frames
                    (id,shot_id,frame_no,path,width,height,status,asset_id,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (frame_row["id"], frame_row["shot_id"], frame_row["frame_no"],
                     frame_row["path"], frame_row["width"], frame_row["height"],
                     frame_row["status"], frame_row["asset_id"], frame_row["created_at"]),
                )
            con.execute(
                "UPDATE frame_batches SET status='SUPERSEDED',updated_at=? WHERE id=? AND status='IMPORTED'",
                (now(), source_batch["id"]),
            )
            con.execute(
                "UPDATE shots SET fps=?,frame_start=?,frame_end=? WHERE id=?",
                (int(plan["target_fps"]), output_start, output_end, plan["shot_id"]),
            )
            fingerprint_payload = "|".join(
                [plan["shot_id"], str(plan["target_fps"]), str(output_start), str(output_end)]
                + [f"{item['frame_no']}:{item['sha256']}" for item in output_items]
            )
            fingerprint = hashlib.sha256(fingerprint_payload.encode("utf-8")).hexdigest()
            con.execute(
                """INSERT INTO frame_batches
                (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,fingerprint,
                 manifest_path,preview_path,created_at,updated_at,previous_fps,previous_frame_start,previous_frame_end)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (batch_id, plan["project_id"], plan["shot_id"], "IMPORTED", int(plan["target_fps"]),
                 output_start, output_end, len(output_items), fingerprint, str(output_manifest_path),
                 preview.get("contact_sheet", ""), created_at, created_at,
                 int(source_batch["fps"]), int(source_batch["frame_start"]), int(source_batch["frame_end"])),
            )
            con.execute(
                """UPDATE frame_ops_fps_plans SET status='COMPLETED',output_batch_id=?,
                backup_manifest_path=?,backup_sha256=?,completed_at=?,error_text=''
                WHERE id=? AND status='APPROVED'""",
                (batch_id, str(backup_path), backup_hash, now(), plan_id),
            )
        log_event(studio.db, "FRAMEOPS", "user", "frame_fps_conversion_executed", "fps_plan", plan_id,
                  {"source_batch_id": source_batch["id"], "output_batch_id": batch_id,
                   "source_fps": plan["source_fps"], "target_fps": plan["target_fps"],
                   "strategy": plan["strategy"], "output_frame_count": len(output_items),
                   "backup_manifest": str(backup_path), "backup_sha256": backup_hash})
        return {
            "status": "COMPLETED", "plan_id": plan_id, "source_batch_id": source_batch["id"],
            "output_batch_id": batch_id, "fps": int(plan["target_fps"]),
            "frame_count": len(output_items), "frame_start": output_start, "frame_end": output_end,
            "backup_manifest": str(backup_path), "backup_sha256": backup_hash,
            "generated_inbetweens": False, "rollback_supported": True,
        }
    except Exception as exc:
        shutil.rmtree(batch_dir, ignore_errors=True)
        with studio.db.connect() as con:
            con.execute(
                "UPDATE frame_ops_fps_plans SET error_text=? WHERE id=? AND status='APPROVED'",
                (str(exc)[:2000], plan_id),
            )
        raise


def rollback_fps_conversion(studio, plan_id: str) -> dict:
    """Restore the original frame rows/assets after an executed FPS conversion."""
    _ensure_schema(studio)
    plan = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    if not plan or plan["status"] != "COMPLETED" or not plan["output_batch_id"]:
        raise FrameOpsError("Only a completed FPS conversion can be rolled back")
    source_batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (plan["batch_id"],))
    output_batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (plan["output_batch_id"],))
    if not source_batch or source_batch["status"] != "SUPERSEDED":
        raise FrameOpsError("Original source batch is not available for restoration")
    if not output_batch or output_batch["status"] != "IMPORTED":
        raise FrameOpsError("Converted output batch is no longer active")
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (plan["project_id"],))
    if not project or project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    shot = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (plan["shot_id"],)
    )
    if (shot["fps"], shot["frame_start"], shot["frame_end"]) != (
        output_batch["fps"], output_batch["frame_start"], output_batch["frame_end"]
    ):
        raise FrameOpsError("Shot metadata changed after FPS conversion; refusing rollback")
    later_batch = studio.db.one(
        """SELECT id FROM frame_batches WHERE shot_id=? AND status='IMPORTED'
        AND rowid>(SELECT rowid FROM frame_batches WHERE id=?) LIMIT 1""",
        (plan["shot_id"], output_batch["id"]),
    )
    if later_batch:
        raise FrameOpsError(f"Rollback newer imported batch {later_batch['id']} before FPS conversion rollback")
    active_job = studio.db.one(
        """SELECT id,status FROM frame_ops_jobs
        WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED','FAILED','BLOCKED')
        LIMIT 1""",
        (output_batch["id"],),
    )
    if active_job:
        raise FrameOpsError(
            f"FrameOps job {active_job['id']} is {active_job['status']}; finish or cancel it before rollback"
        )

    backup_path = Path(plan["backup_manifest_path"]).expanduser().resolve()
    if not backup_path.is_file():
        raise FileNotFoundError(backup_path)
    backup_bytes = backup_path.read_bytes()
    if hashlib.sha256(backup_bytes).hexdigest() != plan["backup_sha256"]:
        raise FrameOpsError("FPS rollback backup hash mismatch; refusing to restore")
    backup = json.loads(backup_bytes.decode("utf-8"))
    # Verify both sides of the conversion before moving the generated batch.
    # Never restore DB references to missing or modified source images.
    _, source_manifest = _read_manifest(source_batch)
    for item in source_manifest["frames"]:
        source_path = _safe_frame_path(studio, source_batch, item["project_path"])
        if _sha256(source_path) != item.get("sha256"):
            raise FrameOpsError(f"Original source frame changed after conversion: {source_path}")
    output_batch_manifest_path, output_manifest = _read_manifest(output_batch)
    output_asset_snapshots = {asset["id"]: asset for asset in backup["output_assets"]}
    for item in output_manifest["frames"]:
        output_path = _safe_frame_path(studio, output_batch, item["project_path"])
        if _sha256(output_path) != item.get("sha256"):
            raise FrameOpsError(f"Converted output frame changed after conversion: {output_path}")
        asset_snapshot = output_asset_snapshots.get(item.get("asset_id"))
        if not asset_snapshot or asset_snapshot["path"] != str(output_path):
            raise FrameOpsError(f"Converted output asset snapshot is missing for frame {item['frame_no']}")
    output_dir = Path(output_batch["manifest_path"]).expanduser().resolve().parent
    archive_dir = output_dir.parent / "archive" / f"fps-{plan_id}"
    archive_dir.parent.mkdir(parents=True, exist_ok=True)
    if archive_dir.exists():
        raise FrameOpsError("FPS conversion archive destination already exists")
    original_manifest_path = Path(output_batch["manifest_path"])
    original_manifest_bytes = original_manifest_path.read_bytes()
    import os as _os
    _os.replace(output_dir, archive_dir)
    try:
        archived_manifest_path = archive_dir / original_manifest_path.name
        archived_manifest = json.loads(archived_manifest_path.read_text(encoding="utf-8"))
        for item in archived_manifest.get("frames", []):
            item["project_path"] = item["project_path"].replace(str(output_dir), str(archive_dir))
        if archived_manifest.get("preview"):
            for key, value in list(archived_manifest["preview"].items()):
                if isinstance(value, str):
                    archived_manifest["preview"][key] = value.replace(str(output_dir), str(archive_dir))
        archived_manifest_path.write_text(
            json.dumps(archived_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_plan = con.execute(
                "SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,)
            ).fetchone()
            current_source = con.execute(
                "SELECT status FROM frame_batches WHERE id=?", (source_batch["id"],)
            ).fetchone()
            current_output = con.execute(
                "SELECT * FROM frame_batches WHERE id=?", (output_batch["id"],)
            ).fetchone()
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (plan["shot_id"],)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (plan["project_id"],)
            ).fetchone()
            if not current_plan or current_plan["status"] != "COMPLETED":
                raise FrameOpsError("FPS conversion plan state changed before rollback")
            if not current_source or current_source["status"] != "SUPERSEDED":
                raise FrameOpsError("Source batch state changed before rollback")
            if not current_output or current_output["status"] != "IMPORTED":
                raise FrameOpsError("Output batch state changed before rollback")
            if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state before FPS rollback")
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                output_batch["fps"], output_batch["frame_start"], output_batch["frame_end"]
            ):
                raise FrameOpsError("Shot metadata changed during FPS rollback")
            later = con.execute(
                """SELECT id FROM frame_batches WHERE shot_id=? AND status='IMPORTED'
                AND rowid>(SELECT rowid FROM frame_batches WHERE id=?) LIMIT 1""",
                (plan["shot_id"], output_batch["id"]),
            ).fetchone()
            if later:
                raise FrameOpsError(f"Rollback newer imported batch {later['id']} before FPS rollback")
            active = con.execute(
                """SELECT id,status FROM frame_ops_jobs
                WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED','FAILED','BLOCKED')
                LIMIT 1""",
                (output_batch["id"],),
            ).fetchone()
            if active:
                raise FrameOpsError(f"FrameOps job {active['id']} is active")
            output_numbers = [int(row["frame_no"]) for row in backup["output_frames"]]
            output_number_set = set(output_numbers)
            current_all_frames = [
                dict(row) for row in con.execute(
                    "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (plan["shot_id"],)
                ).fetchall()
            ]
            current_output_rows = [
                row for row in current_all_frames if int(row["frame_no"]) in output_number_set
            ]
            if current_output_rows != backup["output_frames"]:
                raise FrameOpsError("Converted frame rows changed after FPS conversion")
            source_numbers = {int(row["frame_no"]) for row in backup["source_frames"]}
            other_frame_numbers = {
                int(row["frame_no"]) for row in current_all_frames
                if int(row["frame_no"]) not in output_number_set
            }
            conflicts = sorted(source_numbers.intersection(other_frame_numbers))
            if conflicts:
                raise FrameOpsError(
                    "Original frame numbers were reused after conversion; rollback cannot safely restore: "
                    + str(conflicts)
                )
            for asset_snapshot in backup["source_assets"]:
                current_asset = con.execute(
                    "SELECT path,version,sha256,locked,status FROM assets WHERE id=?",
                    (asset_snapshot["id"],),
                ).fetchone()
                if (not current_asset or current_asset["status"] != "ARCHIVED"
                        or current_asset["path"] != asset_snapshot["path"]
                        or current_asset["version"] != asset_snapshot["version"]
                        or current_asset["sha256"] != asset_snapshot["sha256"]
                        or current_asset["locked"] != asset_snapshot["locked"]):
                    raise FrameOpsError(
                        f"Source asset {asset_snapshot['id']} changed after conversion; refusing rollback"
                    )
            for output_asset_snapshot in backup["output_assets"]:
                output_asset = con.execute(
                    "SELECT path,version,sha256,locked,status FROM assets WHERE id=?",
                    (output_asset_snapshot["id"],),
                ).fetchone()
                if (not output_asset
                        or output_asset["path"] != output_asset_snapshot["path"]
                        or output_asset["version"] != output_asset_snapshot["version"]
                        or output_asset["sha256"] != output_asset_snapshot["sha256"]
                        or output_asset["locked"] != output_asset_snapshot["locked"]
                        or output_asset["status"] != output_asset_snapshot["status"]):
                    raise FrameOpsError(
                        f"Converted output asset {output_asset_snapshot['id']} changed after conversion"
                    )
                archived_asset_path = output_asset["path"].replace(str(output_dir), str(archive_dir))
                con.execute(
                    "UPDATE assets SET status='ARCHIVED',path=?,updated_at=? WHERE id=?",
                    (archived_asset_path, now(), output_asset_snapshot["id"]),
                )
                con.execute(
                    "UPDATE asset_versions SET path=? WHERE asset_id=? AND path=?",
                    (archived_asset_path, output_asset_snapshot["id"], output_asset["path"]),
                )
            for row in backup["output_frames"]:
                con.execute("DELETE FROM frames WHERE id=? AND shot_id=?", (row["id"], row["shot_id"]))
            for asset_snapshot in backup["source_assets"]:
                con.execute(
                    "UPDATE assets SET status=?,updated_at=? WHERE id=?",
                    (asset_snapshot["status"], now(), asset_snapshot["id"]),
                )
            for row in backup["source_frames"]:
                con.execute(
                    """INSERT INTO frames(id,shot_id,frame_no,path,width,height,status,asset_id,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (row["id"], row["shot_id"], row["frame_no"], row["path"], row["width"],
                     row["height"], row["status"], row["asset_id"], row["created_at"]),
                )
            con.execute(
                "UPDATE frame_batches SET status='IMPORTED',updated_at=? WHERE id=? AND status='SUPERSEDED'",
                (now(), source_batch["id"]),
            )
            con.execute(
                "UPDATE frame_batches SET status='ROLLED_BACK',manifest_path=?,preview_path='',updated_at=? WHERE id=?",
                (str(archived_manifest_path), now(), output_batch["id"]),
            )
            old_shot = backup["source_shot"]
            con.execute(
                "UPDATE shots SET fps=?,frame_start=?,frame_end=? WHERE id=?",
                (old_shot["fps"], old_shot["frame_start"], old_shot["frame_end"], plan["shot_id"]),
            )
            con.execute(
                """UPDATE frame_ops_fps_plans SET status='ROLLED_BACK',rolled_back_at=?,
                backup_manifest_path=? WHERE id=? AND status='COMPLETED'""",
                (now(), str(archive_dir / backup_path.name), plan_id),
            )
    except Exception:
        if archived_manifest_path.exists():
            archived_manifest_path.write_bytes(original_manifest_bytes)
        _os.replace(archive_dir, output_dir)
        raise

    log_event(studio.db, "FRAMEOPS", "user", "frame_fps_conversion_rolled_back", "fps_plan", plan_id,
              {"source_batch_id": source_batch["id"], "output_batch_id": output_batch["id"],
               "archive": str(archive_dir)})
    return {
        "status": "ROLLED_BACK", "plan_id": plan_id, "source_batch_id": source_batch["id"],
        "output_batch_id": output_batch["id"], "archive": str(archive_dir),
        "restored_fps": source_batch["fps"], "restored_frame_count": source_batch["frame_count"],
    }


def diff_batches(studio, left_batch_id: str, right_batch_id: str) -> dict:
    left = _get_batch(studio, left_batch_id)
    right = _get_batch(studio, right_batch_id)
    _, lm = _read_manifest(left)
    _, rm = _read_manifest(right)
    lframes = {int(x["frame_no"]): x for x in lm["frames"]}
    rframes = {int(x["frame_no"]): x for x in rm["frames"]}
    added, removed, changed, unchanged = [], [], [], []
    for number in sorted(set(lframes) | set(rframes)):
        if number not in lframes: added.append(number)
        elif number not in rframes: removed.append(number)
        else:
            a, b = lframes[number], rframes[number]
            if (a.get("sha256") != b.get("sha256") or a.get("width") != b.get("width") or a.get("height") != b.get("height")):
                changed.append({"frame_no": number, "hash_changed": a.get("sha256") != b.get("sha256"),
                                "dimensions_changed": (a.get("width"), a.get("height")) != (b.get("width"), b.get("height"))})
            else: unchanged.append(number)
    # Exact duplicate hashes are safe, deterministic anomaly signals; visual near-duplicates
    # remain the responsibility of the perceptual continuity audit.
    hash_frames = {}
    for number, item in rframes.items():
        digest = item.get("sha256")
        if digest: hash_frames.setdefault(digest, []).append(number)
    duplicates = [sorted(numbers) for numbers in hash_frames.values() if len(numbers) > 1]
    duplicates.sort(key=lambda group: group[0])
    incomplete = sorted(number for number, item in rframes.items()
                        if not item.get("sha256") or not item.get("width") or not item.get("height"))
    result = {"left_batch_id": left_batch_id, "right_batch_id": right_batch_id,
              "added": added, "removed": removed, "changed": changed, "unchanged": unchanged,
              "right_batch_exact_duplicate_frames": duplicates,
              "right_batch_incomplete_manifest_frames": incomplete,
              "near_duplicate_detection": "Use shot-continuity-audit; this batch comparison only checks exact SHA-256 duplicates."}
    log_event(studio.db, "FRAMEOPS", "user", "frame_batch_diff_created", "frame_batch", right_batch_id, result)
    return result
