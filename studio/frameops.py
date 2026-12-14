"""FrameOps: resumable, auditable frame-batch verification and planning.

This module deliberately verifies and plans; it never edits source frames or OpenToonz
scenes. Every execution checkpoint is persisted in SQLite before the next frame begins.
"""
from __future__ import annotations

import hashlib
import json
import os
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
                handle.write(b"\\0")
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
          created_at TEXT NOT NULL, approved_at TEXT DEFAULT ''
        );
        """)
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


def get_job(studio, job_id: str) -> dict:
    _ensure_schema(studio)
    job = studio.db.one("SELECT * FROM frame_ops_jobs WHERE id=?", (job_id,))
    if not job:
        raise FrameOpsError(f"FrameOps job not found: {job_id}")
    job["checkpoints"] = studio.db.rows(
        "SELECT * FROM frame_ops_checkpoints WHERE job_id=? ORDER BY frame_no", (job_id,))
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


def create_fps_plan(studio, batch_id: str, target_fps: int, strategy: str) -> dict:
    _ensure_schema(studio)
    batch = _get_batch(studio, batch_id)
    if not 1 <= int(target_fps) <= 240:
        raise FrameOpsError("target_fps must be between 1 and 240")
    if strategy not in FPS_STRATEGIES:
        raise FrameOpsError(f"strategy must be one of: {', '.join(sorted(FPS_STRATEGIES))}")
    plan_id = "fps_" + uuid.uuid4().hex[:12]
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_ops_fps_plans
            (id,batch_id,project_id,shot_id,source_fps,target_fps,strategy,created_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (plan_id, batch_id, batch["project_id"], batch["shot_id"], int(batch["fps"]),
             int(target_fps), strategy, now()),
        )
    result = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    result["status"] = "AWAITING_USER_APPROVAL"
    result["execution_status"] = "NOT_IMPLEMENTED"
    log_event(studio.db, "FRAMEOPS", "user", "frame_fps_plan_created", "fps_plan", plan_id,
              {"batch_id": batch_id, "source_fps": batch["fps"], "target_fps": target_fps, "strategy": strategy})
    return result


def approve_fps_plan(studio, plan_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required; approval does not execute frame conversion")
    _ensure_schema(studio)
    with studio.db.connect() as con:
        cur = con.execute("UPDATE frame_ops_fps_plans SET approved=1,approved_at=? WHERE id=? AND approved=0",
                          (now(), plan_id))
        if not cur.rowcount:
            raise FrameOpsError("FPS plan not found or already approved")
    log_event(studio.db, "FRAMEOPS", "user", "frame_fps_plan_approved", "fps_plan", plan_id,
              {"execution": "NOT_IMPLEMENTED"})
    result = studio.db.one("SELECT * FROM frame_ops_fps_plans WHERE id=?", (plan_id,))
    result["execution_status"] = "NOT_IMPLEMENTED"
    return result


def diff_batches(studio, left_batch_id: str, right_batch_id: str) -> dict:
    left = _get_batch(studio, left_batch_id)
    right = _get_batch(studio, right_batch_id)
    _, lm = _read_manifest(left)
    _, rm = _read_manifest(right)
    lframes = {int(x["frame_no"]): x for x in lm["frames"]}
    rframes = {int(x["frame_no"]): x for x in rm["frames"]}
    added, removed, changed, unchanged = [], [], [], []
    for number in sorted(set(lframes) | set(rframes)):
        if number not in lframes:
            added.append(number)
        elif number not in rframes:
            removed.append(number)
        else:
            a, b = lframes[number], rframes[number]
            if (a.get("sha256") != b.get("sha256") or a.get("width") != b.get("width")
                    or a.get("height") != b.get("height")):
                changed.append({"frame_no": number, "hash_changed": a.get("sha256") != b.get("sha256"),
                                "dimensions_changed": (a.get("width"), a.get("height")) !=
                                                     (b.get("width"), b.get("height"))})
            else:
                unchanged.append(number)
    result = {"left_batch_id": left_batch_id, "right_batch_id": right_batch_id,
              "added": added, "removed": removed, "changed": changed, "unchanged": unchanged}
    log_event(studio.db, "FRAMEOPS", "user", "frame_batch_diff_created", "frame_batch",
              right_batch_id, result)
    return result
