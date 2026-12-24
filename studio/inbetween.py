from __future__ import annotations

import hashlib
import json
import os
import uuid
from contextlib import contextmanager
from pathlib import Path

from .frames import FrameBatchError, image_dimensions
from .providers import ProviderError, build_image_provider
from .util import log_event, now, sha256_file, uid


MAX_INTERMEDIATE_FRAMES = 120
REVIEWABLE_STATES = {"GENERATED_REVIEW", "APPROVED", "REJECTED"}
FINAL_JOB_STATES = {"APPROVED", "REVIEWED", "CANCELLED"}


class InbetweenError(RuntimeError):
    pass


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _job_directory(studio, job: dict) -> Path:
    project_root = (
        studio.root / studio.config["projects_dir"] / job["project_id"]
    ).resolve()
    output_dir = Path(job["output_dir"]).expanduser().resolve()
    if not _inside(output_dir, project_root) or output_dir == project_root:
        raise InbetweenError("In-between job output directory escaped the project workspace")
    return output_dir


@contextmanager
def _job_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    stream = lock_path.open("a+b")
    locked = False
    try:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                locked = True
            except OSError as exc:
                raise InbetweenError("This in-between job already has an active runner") from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
            except OSError as exc:
                raise InbetweenError("This in-between job already has an active runner") from exc
        yield
    finally:
        if locked:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        stream.close()


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(
        f".{path.stem}.{uuid.uuid4().hex}.tmp{path.suffix}"
    )
    try:
        with temp_path.open("xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temp_path), str(path))
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _snapshot(studio, job_id: str) -> dict:
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    frames = studio.db.rows(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no",
        (job_id,),
    )
    from .task_engine import ProductionTaskEngine

    status_map = {
        "PAUSED": "RETRY_WAIT", "PARTIAL": "RETRY_WAIT",
        "REVIEW_REQUIRED": "REVIEWING", "REVIEWED": "COMPLETED",
        "APPROVED": "COMPLETED",
    }
    task_status = status_map.get(job["status"], job["status"])
    engine = ProductionTaskEngine(studio)
    engine.register_external(
        job["project_id"], "INBETWEEN", job_id,
        "In-between frames: " + job_id, status=task_status,
        task_type="INBETWEEN",
        metadata={"shot_id": job["shot_id"], "start_frame": job["start_frame"],
                  "end_frame": job["end_frame"], "total_frames": job["total_frames"]},
    )
    engine.sync_external_status("INBETWEEN", job_id, task_status, metadata={
        "domain_status": job["status"], "completed_frames": job["completed_frames"],
        "last_error": job["last_error"],
    })
    return {"job": job, "frames": frames}


def _project_control(studio, project_id: str) -> str:
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (project_id,))
    if not project:
        return "MISSING"
    return project["status"]


def _validate_generated_image(path: Path) -> tuple[int, int]:
    try:
        from PIL import Image
    except ImportError as exc:
        raise InbetweenError(
            "Pillow is required to validate AI-generated images; install with: "
            "python -m pip install -e .[images]"
        ) from exc
    try:
        with Image.open(path) as image:
            image_format = image.format
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
    except Exception as exc:
        raise InbetweenError(f"Generated image is corrupt or unreadable: {exc}") from exc
    if image_format not in {"PNG", "JPEG", "WEBP"} or width < 1 or height < 1:
        raise InbetweenError("Generated image format or dimensions are unsupported")
    return width, height


def _check_source_snapshot(job: dict) -> None:
    start_path = Path(job["source_start_path"])
    end_path = Path(job["source_end_path"])
    if not start_path.is_file() or not end_path.is_file():
        raise InbetweenError("A source keyframe file is missing")
    if sha256_file(start_path) != job["source_start_sha256"]:
        raise InbetweenError("The first keyframe changed after this job was created")
    if sha256_file(end_path) != job["source_end_sha256"]:
        raise InbetweenError("The last keyframe changed after this job was created")


def _refresh_job_state(studio, job_id: str, last_error: str = "") -> dict:
    rows = studio.db.rows(
        "SELECT status FROM inbetween_job_frames WHERE job_id=?", (job_id,)
    )
    states = [row["status"] for row in rows]
    completed = sum(state in REVIEWABLE_STATES for state in states)
    failed = states.count("FAILED")
    pending = states.count("PENDING") + states.count("RUNNING")
    cancelled = states.count("CANCELLED")
    if states and all(state == "APPROVED" for state in states):
        status = "APPROVED"
    elif states and all(state in {"APPROVED", "REJECTED"} for state in states):
        status = "REVIEWED"
    elif states and all(state in REVIEWABLE_STATES for state in states):
        status = "REVIEW_REQUIRED"
    elif failed and completed == 0 and pending == 0:
        status = "FAILED"
    elif cancelled and pending == 0 and completed + failed + cancelled == len(states):
        status = "CANCELLED"
    else:
        status = "PARTIAL"
    timestamp = now()
    with studio.db.connect() as con:
        con.execute(
            """UPDATE inbetween_jobs
               SET status=?, completed_frames=?, last_error=?, updated_at=?,
                   completed_at=CASE WHEN ? IN ('REVIEW_REQUIRED','REVIEWED','APPROVED','FAILED','CANCELLED')
                                     THEN ? ELSE completed_at END
               WHERE id=?""",
            (status, completed, last_error[:1000], timestamp, status, timestamp, job_id),
        )
    return _snapshot(studio, job_id)



MAX_PROVIDER_REFERENCE_BYTES = 25 * 1024 * 1024
MAX_SHOT_REFERENCE_IMAGES = 4


def _validated_reference_asset_path(studio, project_id: str, row: dict) -> Path:
    project_root = (
        studio.root / studio.config["projects_dir"] / project_id
    ).resolve()
    references_root = project_root / "assets" / "references"
    if references_root.is_symlink() or not _inside(references_root, project_root):
        raise InbetweenError("Shot reference storage is not a safe project directory")
    raw_path = Path(row["stored_path"]).expanduser()
    try:
        relative = raw_path.relative_to(references_root)
    except ValueError:
        raise InbetweenError("Shot reference path is outside the project reference library") from None
    cursor = references_root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise InbetweenError("Shot reference storage must not contain symbolic links")
    try:
        resolved = raw_path.resolve(strict=True)
    except OSError:
        raise InbetweenError("A bound Shot reference file is missing") from None
    if not _inside(resolved, references_root) or resolved == references_root or not resolved.is_file():
        raise InbetweenError("Shot reference path escaped the project reference library")
    size = resolved.stat().st_size
    if size <= 0 or size > MAX_PROVIDER_REFERENCE_BYTES or size != int(row["size_bytes"]):
        raise InbetweenError("Shot reference size is invalid or exceeds the 25 MiB Provider limit")
    if sha256_file(resolved) != row["sha256"]:
        raise InbetweenError("Shot reference SHA-256 changed; recreate the in-between job")
    with resolved.open("rb") as stream:
        signature = stream.read(12)
    supported = (
        signature.startswith(bytes((137, 80, 78, 71, 13, 10, 26, 10)))
        or signature.startswith(bytes((255, 216, 255)))
        or (len(signature) >= 12 and signature[:4] == b"RIFF" and signature[8:12] == b"WEBP")
    )
    if not supported:
        raise InbetweenError("Shot reference must be a valid PNG, JPEG or WebP image")
    return resolved


def _capture_shot_reference_rows(studio, con, project_id: str, shot_id: str) -> list[dict]:
    image_config = studio.config.get("image_generation", {})
    limit = image_config.get("max_shot_references", MAX_SHOT_REFERENCE_IMAGES)
    if isinstance(limit, bool) or not isinstance(limit, int) or not 0 <= limit <= MAX_SHOT_REFERENCE_IMAGES:
        raise ValueError("image_generation.max_shot_references must be an integer from 0 to 4")
    rows = con.execute(
        """SELECT a.id AS reference_asset_id,a.project_id,a.category,b.usage,
                  b.is_primary,b.weight,a.version,a.stored_path,a.sha256,a.size_bytes,
                  a.name,a.description,a.tags_json,a.metadata_json,a.status
           FROM shot_reference_assets b
           JOIN reference_assets a ON a.id=b.reference_asset_id
           WHERE b.shot_id=? AND b.project_id=?
           ORDER BY b.usage,b.is_primary DESC,b.weight DESC,a.id""",
        (shot_id, project_id),
    ).fetchall()
    active = []
    for row in rows:
        item = dict(row)
        if item["status"] == "ARCHIVED":
            continue
        if item["status"] != "APPROVED":
            raise InbetweenError(
                "A bound Shot reference is no longer APPROVED; approve or unbind it before creating a job"
            )
        _validated_reference_asset_path(studio, project_id, item)
        active.append(item)
    if len(active) > limit:
        raise InbetweenError(
            "Shot has %d approved references but image_generation.max_shot_references is %d; "
            "reduce bindings or raise the configured limit (maximum 4)" % (len(active), limit)
        )
    return active


def _job_reference_inputs(studio, job: dict):
    rows = studio.db.rows(
        """SELECT r.*,a.status AS current_status,a.version AS current_version,
                  a.stored_path AS current_stored_path,a.sha256 AS current_sha256,
                  a.size_bytes AS current_size_bytes
           FROM inbetween_job_references r
           JOIN reference_assets a ON a.id=r.reference_asset_id
           WHERE r.job_id=?
           ORDER BY r.usage,r.is_primary DESC,r.weight DESC,r.reference_asset_id""",
        (job["id"],),
    )
    paths = []
    manifest = []
    for row in rows:
        if (row["current_status"] != "APPROVED"
                or row["current_version"] != row["version"]
                or row["current_stored_path"] != row["stored_path"]
                or row["current_sha256"] != row["sha256"]
                or row["current_size_bytes"] != row["size_bytes"]):
            raise InbetweenError(
                "A Shot reference was archived or revised after job creation; create a new in-between job"
            )
        path = _validated_reference_asset_path(studio, job["project_id"], row)
        try:
            tags = json.loads(row["tags_json"])
            metadata = json.loads(row["metadata_json"])
        except (TypeError, ValueError):
            raise InbetweenError("Shot reference metadata snapshot is invalid") from None
        if not isinstance(tags, list) or not isinstance(metadata, dict):
            raise InbetweenError("Shot reference metadata snapshot has an invalid structure")
        paths.append(str(path))
        manifest.append({
            "reference_id": row["reference_asset_id"],
            "category": row["category"],
            "usage": row["usage"],
            "priority": "primary" if row["is_primary"] else "supporting",
            "weight": row["weight"],
            "name": row["name"],
            "version": row["version"],
            "sha256": row["sha256"],
            "size_bytes": row["size_bytes"],
            "tags": tags,
            "metadata": metadata,
            "stored_path": path.relative_to(
                (studio.root / studio.config["projects_dir"] / job["project_id"]).resolve()
            ).as_posix(),
        })
    fingerprint = hashlib.sha256(
        json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return paths, manifest, fingerprint


def create_inbetween_job(studio, shot_id: str, start_frame: int,
                         end_frame: int, prompt: str) -> dict:
    prompt = (prompt or "").strip()
    if not prompt:
        raise ValueError("An animation-direction prompt is required")
    if len(prompt) > 6000:
        raise ValueError("Prompt must not exceed 6000 characters")
    try:
        start_frame, end_frame = int(start_frame), int(end_frame)
    except (TypeError, ValueError) as exc:
        raise ValueError("Frame numbers must be integers") from exc
    shot = studio.db.one("SELECT * FROM shots WHERE id=?", (shot_id,))
    if not shot:
        raise ValueError("Shot not found")
    control = _project_control(studio, shot["project_id"])
    if control in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}:
        raise PermissionError(f"Project is under control or unavailable: {control}")
    if start_frame < shot["frame_start"] or end_frame > shot["frame_end"] or end_frame <= start_frame:
        raise ValueError("Source keyframes must be an increasing range inside the shot")
    total = end_frame - start_frame - 1
    if total < 1:
        raise ValueError("At least one in-between frame is required")
    if total > MAX_INTERMEDIATE_FRAMES:
        raise ValueError(
            f"This job is limited to {MAX_INTERMEDIATE_FRAMES} generated frames; split the range"
        )
    start = studio.db.one(
        "SELECT * FROM frames WHERE shot_id=? AND frame_no=?", (shot_id, start_frame)
    )
    end = studio.db.one(
        "SELECT * FROM frames WHERE shot_id=? AND frame_no=?", (shot_id, end_frame)
    )
    if not start or not end:
        raise ValueError("Both endpoint keyframes must already be registered in the shot")
    start_path = Path(start["path"]).expanduser().resolve()
    end_path = Path(end["path"]).expanduser().resolve()
    if not start_path.is_file() or not end_path.is_file():
        raise FileNotFoundError("An endpoint keyframe file is missing")
    try:
        start_size = _validate_generated_image(start_path)
        end_size = _validate_generated_image(end_path)
    except (FrameBatchError, InbetweenError) as exc:
        raise ValueError(f"Endpoint keyframe image validation failed: {exc}") from exc
    if start_size != end_size:
        raise ValueError("Endpoint keyframes must have identical canvas dimensions")

    job_id = uid("ibj")
    project_root = (
        studio.root / studio.config["projects_dir"] / shot["project_id"]
    ).resolve()
    output_dir = (
        project_root / "shots" / shot_id / "inbetween" / job_id
    ).resolve()
    if not _inside(output_dir, project_root):
        raise InbetweenError("Resolved output directory is outside the project workspace")
    timestamp = now()
    output_dir.mkdir(parents=True, exist_ok=False)
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                """INSERT INTO inbetween_jobs
                (id,project_id,shot_id,start_frame,end_frame,
                 source_start_path,source_start_sha256,source_end_path,source_end_sha256,
                 output_dir,prompt,status,total_frames,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (job_id, shot["project_id"], shot_id, start_frame, end_frame,
                 str(start_path), sha256_file(start_path), str(end_path), sha256_file(end_path),
                 str(output_dir), prompt, "READY", total, timestamp, timestamp),
            )
            con.executemany(
                """INSERT INTO inbetween_job_frames
                (job_id,frame_no,status,created_at,updated_at) VALUES(?,?,'PENDING',?,?)""",
                [(job_id, number, timestamp, timestamp)
                 for number in range(start_frame + 1, end_frame)],
            )
            reference_rows = _capture_shot_reference_rows(
                studio, con, shot["project_id"], shot_id
            )
            for reference in reference_rows:
                con.execute(
                    """INSERT INTO inbetween_job_references
                    (job_id,reference_asset_id,category,usage,is_primary,weight,version,
                     stored_path,sha256,size_bytes,name,description,tags_json,metadata_json,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (job_id, reference["reference_asset_id"], reference["category"],
                     reference["usage"], reference["is_primary"], reference["weight"],
                     reference["version"], reference["stored_path"], reference["sha256"],
                     reference["size_bytes"], reference["name"], reference["description"],
                     reference["tags_json"], reference["metadata_json"], timestamp),
                )
    except Exception:
        try:
            output_dir.rmdir()
        except OSError:
            pass
        raise
    log_event(
        studio.db, "ANIMATION", "user", "inbetween_job_created",
        "inbetween_job", job_id,
        {"shot_id": shot_id, "start_frame": start_frame, "end_frame": end_frame,
         "total_frames": total, "source_start_sha256": sha256_file(start_path),
         "source_end_sha256": sha256_file(end_path),
         "shot_reference_count": len(studio.db.rows(
             "SELECT reference_asset_id FROM inbetween_job_references WHERE job_id=?", (job_id,)
         ))},
    )
    return _snapshot(studio, job_id)


def _make_frame_prompt(job: dict, frame_no: int) -> str:
    span = job["end_frame"] - job["start_frame"]
    numerator = frame_no - job["start_frame"]
    fraction = numerator / span
    return (
        "Create exactly ONE intermediate hand-drawn animation frame between the two "
        "provided reference keyframes. The first reference is the earlier pose and the "
        "second reference is the later pose. Generate the missing pose at temporal "
        f"position {numerator}/{span} ({fraction:.6f}) from the first keyframe. "
        "Preserve the same character identity, facial features, anatomy, clothing, "
        "line quality, palette, lighting, background, camera, scale and composition. "
        "Continue the movement naturally and consistently; do not create a contact sheet, "
        "split panel, storyboard, labels, text, border or multiple frames. "
        "The first two attached images are temporal endpoint keyframes. Any additional "
        "attached images are approved Shot references in the order recorded by the "
        "reference manifest; use them as identity, environment, prop or visual-style "
        "constraints, not as additional temporal endpoints. "
        "Respect the following animation direction: "
        + job["prompt"]
    )


def run_inbetween_job(studio, job_id: str, max_frames: int | None = None) -> dict:
    if max_frames is not None and (int(max_frames) < 1 or int(max_frames) > MAX_INTERMEDIATE_FRAMES):
        raise ValueError(f"max_frames must be between 1 and {MAX_INTERMEDIATE_FRAMES}")
    initial = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not initial:
        raise ValueError("In-between job not found")
    output_dir = _job_directory(studio, initial)
    with _job_lock(output_dir / ".runner.lock"):
        job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
        if job["status"] in FINAL_JOB_STATES or job["status"] == "BLOCKED":
            raise InbetweenError(f"Job is not runnable in state: {job['status']}")
        if job["cancel_requested"]:
            with studio.db.connect() as con:
                con.execute(
                    "UPDATE inbetween_jobs SET status='CANCELLED',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
                con.execute(
                    "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                    "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                    (now(), job_id),
                )
            return _snapshot(studio, job_id)

        control = _project_control(studio, job["project_id"])
        if control in {"PAUSED", "USER_OVERRIDE"}:
            with studio.db.connect() as con:
                con.execute(
                    "UPDATE inbetween_jobs SET status='PAUSED',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
            return _snapshot(studio, job_id)
        if control in {"CANCELLED", "BLOCKED", "FAILED", "MISSING"}:
            raise PermissionError(f"Project cannot run in-between generation: {control}")

        image_config = studio.config.get("image_generation", {})
        provider = build_image_provider(studio.config)
        try:
            _check_source_snapshot(job)
        except InbetweenError as exc:
            with studio.db.connect() as con:
                con.execute(
                    "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                    (str(exc), now(), job_id),
                )
            log_event(studio.db, "ANIMATION", "system", "inbetween_source_changed",
                      "inbetween_job", job_id, {"error": str(exc)})
            raise

        try:
            _job_reference_inputs(studio, job)
        except InbetweenError as exc:
            with studio.db.connect() as con:
                con.execute(
                    "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                    (str(exc), now(), job_id),
                )
            log_event(studio.db, "ANIMATION", "system", "inbetween_reference_changed",
                      "inbetween_job", job_id, {"error": str(exc)})
            raise

        cancelled_before_start = False
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT status,cancel_requested FROM inbetween_jobs WHERE id=?", (job_id,)
            ).fetchone()
            if current["cancel_requested"]:
                con.execute(
                    "UPDATE inbetween_jobs SET status='CANCELLED',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
                con.execute(
                    "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                    "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                    (now(), job_id),
                )
                cancelled_before_start = True
            else:
                # Acquiring the OS lock proves any persisted RUNNING checkpoint is stale.
                con.execute(
                    "UPDATE inbetween_job_frames SET status='PENDING',error='',updated_at=? "
                    "WHERE job_id=? AND status='RUNNING'",
                    (now(), job_id),
                )
                con.execute(
                    """UPDATE inbetween_jobs SET status='RUNNING',provider=?,model=?,
                       started_at=CASE WHEN started_at='' THEN ? ELSE started_at END,
                       last_error='',updated_at=? WHERE id=?""",
                    ("openai-compatible-image-edit", getattr(provider, "model", ""),
                     now(), now(), job_id),
                )
        if cancelled_before_start:
            return _snapshot(studio, job_id)

        pending = studio.db.rows(
            "SELECT * FROM inbetween_job_frames WHERE job_id=? AND status='PENDING' ORDER BY frame_no",
            (job_id,),
        )
        limit = len(pending) if max_frames is None else min(len(pending), int(max_frames))
        last_error = ""
        for checkpoint in pending[:limit]:
            try:
                _check_source_snapshot(job)
            except InbetweenError as exc:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                        "WHERE job_id=? AND status='RUNNING'",
                        (now(), job_id),
                    )
                    con.execute(
                        "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                        (str(exc), now(), job_id),
                    )
                log_event(studio.db, "ANIMATION", "system", "inbetween_source_changed",
                          "inbetween_job", job_id,
                          {"frame_no": checkpoint["frame_no"], "error": str(exc)})
                break
            control = _project_control(studio, job["project_id"])
            current_job = studio.db.one(
                "SELECT cancel_requested FROM inbetween_jobs WHERE id=?", (job_id,)
            )
            if current_job["cancel_requested"]:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_jobs SET status='CANCELLED',updated_at=? WHERE id=?",
                        (now(), job_id),
                    )
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                        "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                        (now(), job_id),
                    )
                break
            if control in {"PAUSED", "USER_OVERRIDE"}:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                        "WHERE job_id=? AND status='RUNNING'",
                        (now(), job_id),
                    )
                    con.execute(
                        "UPDATE inbetween_jobs SET status='PAUSED',updated_at=? WHERE id=?",
                        (now(), job_id),
                    )
                break
            if control in {"CANCELLED", "BLOCKED", "FAILED", "MISSING"}:
                last_error = f"Project control changed to {control}"
                break

            try:
                reference_paths, reference_manifest, reference_fingerprint = _job_reference_inputs(
                    studio, job
                )
            except InbetweenError as exc:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                        (str(exc), now(), job_id),
                    )
                log_event(studio.db, "ANIMATION", "system", "inbetween_reference_changed",
                          "inbetween_job", job_id,
                          {"frame_no": checkpoint["frame_no"], "error": str(exc)})
                break

            with studio.db.connect() as con:
                con.execute("BEGIN IMMEDIATE")
                current = con.execute(
                    "SELECT status FROM inbetween_job_frames WHERE job_id=? AND frame_no=?",
                    (job_id, checkpoint["frame_no"]),
                ).fetchone()
                if not current or current["status"] != "PENDING":
                    continue
                con.execute(
                    """UPDATE inbetween_job_frames
                       SET status='RUNNING',attempts=attempts+1,error='',updated_at=?
                       WHERE job_id=? AND frame_no=? AND status='PENDING'""",
                    (now(), job_id, checkpoint["frame_no"]),
                )
                claimed = con.execute(
                    "SELECT attempts FROM inbetween_job_frames WHERE job_id=? AND frame_no=?",
                    (job_id, checkpoint["frame_no"]),
                ).fetchone()
                attempt = claimed["attempts"]

            try:
                generated = provider.generate_image(
                    _make_frame_prompt(job, checkpoint["frame_no"]),
                    [job["source_start_path"], job["source_end_path"]] + reference_paths,
                    image_config,
                )
                current_job = studio.db.one(
                    "SELECT cancel_requested FROM inbetween_jobs WHERE id=?", (job_id,)
                )
                control = _project_control(studio, job["project_id"])
                if current_job["cancel_requested"] or control in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}:
                    with studio.db.connect() as con:
                        con.execute(
                            "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                            "WHERE job_id=? AND frame_no=? AND status='RUNNING'",
                            (now(), job_id, checkpoint["frame_no"]),
                        )
                    if control in {"BLOCKED", "FAILED", "CANCELLED"}:
                        break
                    continue
                extensions = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
                try:
                    _check_source_snapshot(job)
                except InbetweenError as exc:
                    with studio.db.connect() as con:
                        con.execute(
                            "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                            "WHERE job_id=? AND frame_no=? AND status='RUNNING'",
                            (now(), job_id, checkpoint["frame_no"]),
                        )
                        con.execute(
                            "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                            (str(exc), now(), job_id),
                        )
                    log_event(
                        studio.db, "ANIMATION", "system", "inbetween_source_changed",
                        "inbetween_job", job_id,
                        {"frame_no": checkpoint["frame_no"], "error": str(exc)},
                    )
                    break
                if not isinstance(generated.data, bytes) or not generated.data:
                    raise InbetweenError("Image provider must return non-empty bytes")
                if len(generated.data) > 50 * 1024 * 1024:
                    raise InbetweenError("Generated image exceeds the 50 MiB artifact limit")
                extension = extensions.get(generated.mime_type)
                if not extension:
                    raise InbetweenError(f"Unsupported generated image MIME type: {generated.mime_type}")
                signatures = {
                    "image/png": generated.data.startswith(bytes((137, 80, 78, 71, 13, 10, 26, 10))),
                    "image/jpeg": generated.data.startswith(bytes((255, 216, 255))),
                    "image/webp": (
                        len(generated.data) >= 12
                        and generated.data[:4] == b"RIFF"
                        and generated.data[8:12] == b"WEBP"
                    ),
                }
                if not signatures.get(generated.mime_type, False):
                    raise InbetweenError("Generated image bytes do not match the declared MIME type")
                output_path = output_dir / (
                    f"frame_{checkpoint['frame_no']:06d}_attempt_{attempt}{extension}"
                )
                metadata_path = output_path.with_suffix(".json")
                if output_path.exists() or metadata_path.exists():
                    raise InbetweenError("Generated output path already exists; refusing to overwrite")
                _atomic_write(output_path, generated.data)
                try:
                    width, height = _validate_generated_image(output_path)
                    start_width, start_height = image_dimensions(job["source_start_path"])
                    if (width, height) != (start_width, start_height):
                        raise InbetweenError(
                            f"Generated frame dimensions {(width, height)} do not match "
                            f"keyframe canvas {(start_width, start_height)}"
                        )
                    output_hash = sha256_file(output_path)
                    metadata = {
                        "schema_version": 1,
                        "job_id": job_id,
                        "shot_id": job["shot_id"],
                        "frame_no": checkpoint["frame_no"],
                        "source_frames": {
                            "start_frame": job["start_frame"],
                            "start_sha256": job["source_start_sha256"],
                            "end_frame": job["end_frame"],
                            "end_sha256": job["source_end_sha256"],
                        },
                        "temporal_position": {
                            "numerator": checkpoint["frame_no"] - job["start_frame"],
                            "denominator": job["end_frame"] - job["start_frame"],
                        },
                        "prompt": _make_frame_prompt(job, checkpoint["frame_no"]),
                        "provider": generated.provider,
                        "model": generated.model,
                        "request_id": generated.request_id,
                        "revised_prompt": generated.revised_prompt,
                        "reference_manifest_sha256": reference_fingerprint,
                        "reference_inputs": reference_manifest,
                        "provider_image_input_count": 2 + len(reference_paths),
                        "output_path": str(output_path),
                        "output_sha256": output_hash,
                        "width": width,
                        "height": height,
                        "generated_at": now(),
                        "review_status": "PENDING_HUMAN_REVIEW",
                    }
                    _atomic_write(
                        metadata_path,
                        json.dumps(metadata, ensure_ascii=False, indent=2).encode("utf-8"),
                    )
                except Exception:
                    if output_path.exists():
                        output_path.unlink()
                    raise
                with studio.db.connect() as con:
                    con.execute("BEGIN IMMEDIATE")
                    con.execute(
                        """UPDATE inbetween_job_frames SET status='GENERATED_REVIEW',
                           output_path=?,output_sha256=?,metadata_path=?,error='',updated_at=?
                           WHERE job_id=? AND frame_no=? AND status='RUNNING'""",
                        (str(output_path), output_hash, str(metadata_path), now(),
                         job_id, checkpoint["frame_no"]),
                    )
                log_event(
                    studio.db, "ANIMATION", "provider", "inbetween_frame_generated",
                    "inbetween_job", job_id,
                    {"frame_no": checkpoint["frame_no"], "model": generated.model,
                     "request_id": generated.request_id, "output_sha256": output_hash,
                     "reference_count": len(reference_manifest),
                     "reference_manifest_sha256": reference_fingerprint},
                )
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {exc}"[:1000]
                with studio.db.connect() as con:
                    con.execute(
                        """UPDATE inbetween_job_frames SET status='FAILED',error=?,updated_at=?
                           WHERE job_id=? AND frame_no=? AND status='RUNNING'""",
                        (last_error, now(), job_id, checkpoint["frame_no"]),
                    )
                    con.execute(
                        "UPDATE inbetween_jobs SET last_error=?,updated_at=? WHERE id=?",
                        (last_error, now(), job_id),
                    )
                log_event(studio.db, "ANIMATION", "provider", "inbetween_frame_failed",
                          "inbetween_job", job_id,
                          {"frame_no": checkpoint["frame_no"], "error": last_error})
                break

        latest = studio.db.one("SELECT status,cancel_requested FROM inbetween_jobs WHERE id=?", (job_id,))
        if latest["status"] not in {"CANCELLED", "PAUSED", "BLOCKED", "FAILED"}:
            control = _project_control(studio, job["project_id"])
            if control in {"PAUSED", "USER_OVERRIDE"}:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                        "WHERE job_id=? AND status='RUNNING'", (now(), job_id)
                    )
                    con.execute(
                        "UPDATE inbetween_jobs SET status='PAUSED',updated_at=? WHERE id=?",
                        (now(), job_id),
                    )
            elif latest["cancel_requested"] or control == "CANCELLED":
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_jobs SET status='CANCELLED',updated_at=? WHERE id=?",
                        (now(), job_id),
                    )
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                        "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                        (now(), job_id),
                    )
            elif control in {"BLOCKED", "FAILED", "MISSING"}:
                with studio.db.connect() as con:
                    con.execute(
                        "UPDATE inbetween_job_frames SET status='PENDING',updated_at=? "
                        "WHERE job_id=? AND status='RUNNING'",
                        (now(), job_id),
                    )
                    con.execute(
                        "UPDATE inbetween_jobs SET status='BLOCKED',last_error=?,updated_at=? WHERE id=?",
                        (f"Project control changed to {control}", now(), job_id),
                    )
            else:
                return _refresh_job_state(studio, job_id, last_error)
        return _snapshot(studio, job_id)


def retry_inbetween_job(studio, job_id: str, frame_no: int | None = None) -> dict:
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    output_dir = _job_directory(studio, job)
    with _job_lock(output_dir / ".runner.lock"):
        job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
        if job["status"] in FINAL_JOB_STATES or job["status"] == "BLOCKED":
            raise InbetweenError(f"Cannot retry a job in state {job['status']}")
        control = _project_control(studio, job["project_id"])
        if control in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED", "FAILED"}:
            raise PermissionError(f"Project control state prevents retry: {control}")

        cancelled_before_retry = False
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT cancel_requested,status FROM inbetween_jobs WHERE id=?", (job_id,)
            ).fetchone()
            if current["cancel_requested"] or current["status"] == "CANCELLED":
                con.execute(
                    "UPDATE inbetween_jobs SET status='CANCELLED',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
                con.execute(
                    "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                    "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                    (now(), job_id),
                )
                cancelled_before_retry = True
            else:
                con.execute(
                    "UPDATE inbetween_job_frames SET status='PENDING',error='',updated_at=? "
                    "WHERE job_id=? AND status='RUNNING'",
                    (now(), job_id),
                )
                if frame_no is None:
                    cur = con.execute(
                        """UPDATE inbetween_job_frames SET status='PENDING',error='',updated_at=?
                           WHERE job_id=? AND status='FAILED'""",
                        (now(), job_id),
                    )
                else:
                    cur = con.execute(
                        """UPDATE inbetween_job_frames SET status='PENDING',error='',updated_at=?
                           WHERE job_id=? AND frame_no=? AND status='FAILED'""",
                        (now(), job_id, int(frame_no)),
                    )
                if not cur.rowcount:
                    raise InbetweenError("No failed frame checkpoint matched the retry request")
                con.execute(
                    "UPDATE inbetween_jobs SET status='PARTIAL',last_error='',updated_at=? WHERE id=?",
                    (now(), job_id),
                )
        if cancelled_before_retry:
            return _snapshot(studio, job_id)

    log_event(studio.db, "ANIMATION", "user", "inbetween_retry_requested",
              "inbetween_job", job_id, {"frame_no": frame_no})
    return _snapshot(studio, job_id)


def cancel_inbetween_job(studio, job_id: str) -> dict:
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute(
            "SELECT status FROM inbetween_jobs WHERE id=?", (job_id,)
        ).fetchone()
        if current["status"] in FINAL_JOB_STATES:
            raise InbetweenError(f"Job is already final: {current['status']}")
        if current["status"] == "RUNNING":
            con.execute(
                "UPDATE inbetween_jobs SET cancel_requested=1,updated_at=? WHERE id=?",
                (now(), job_id),
            )
        else:
            con.execute(
                "UPDATE inbetween_jobs SET status='CANCELLED',cancel_requested=1,updated_at=? WHERE id=?",
                (now(), job_id),
            )
            con.execute(
                "UPDATE inbetween_job_frames SET status='CANCELLED',updated_at=? "
                "WHERE job_id=? AND status IN ('PENDING','RUNNING')",
                (now(), job_id),
            )
    log_event(studio.db, "ANIMATION", "user", "inbetween_cancel_requested",
              "inbetween_job", job_id, {})
    return _snapshot(studio, job_id)


def approve_inbetween_frame(studio, job_id: str, frame_no: int) -> dict:
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    if job["status"] in {"RUNNING", "CANCELLED", "BLOCKED"}:
        raise InbetweenError(f"Cannot approve a frame while job is {job['status']}")
    if _project_control(studio, job["project_id"]) in {"PAUSED", "USER_OVERRIDE", "CANCELLED"}:
        raise PermissionError("Project control state prevents approval")
    _check_source_snapshot(job)
    checkpoint = studio.db.one(
        "SELECT * FROM inbetween_job_frames WHERE job_id=? AND frame_no=?",
        (job_id, int(frame_no)),
    )
    if not checkpoint or checkpoint["status"] != "GENERATED_REVIEW":
        raise InbetweenError("Only generated frames awaiting review can be approved")
    job_output_dir = _job_directory(studio, job)
    output_path = Path(checkpoint["output_path"]).expanduser().resolve()
    if not _inside(output_path, job_output_dir) or output_path == job_output_dir:
        raise InbetweenError("Generated frame path escaped its in-between job directory")
    metadata_path = Path(checkpoint["metadata_path"]).expanduser().resolve()
    if not _inside(metadata_path, job_output_dir) or metadata_path == job_output_dir:
        raise InbetweenError("Generated metadata path escaped its in-between job directory")
    if not output_path.is_file() or sha256_file(output_path) != checkpoint["output_sha256"]:
        raise InbetweenError("Generated frame is missing or its SHA-256 has changed")
    try:
        width, height = _validate_generated_image(output_path)
    except (FrameBatchError, InbetweenError) as exc:
        raise InbetweenError(f"Generated frame is no longer a valid image: {exc}") from exc
    if not metadata_path.is_file():
        raise InbetweenError("Generated frame metadata sidecar is missing")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InbetweenError(f"Generated frame metadata sidecar is invalid: {exc}") from exc
    if (
        metadata.get("job_id") != job_id
        or metadata.get("frame_no") != int(frame_no)
        or metadata.get("output_sha256") != checkpoint["output_sha256"]
        or metadata.get("source_frames", {}).get("start_sha256") != job["source_start_sha256"]
        or metadata.get("source_frames", {}).get("end_sha256") != job["source_end_sha256"]
    ):
        raise InbetweenError("Generated frame metadata does not match its persisted job checkpoint")

    asset_id, frame_id, timestamp = uid("ast"), uid("frm"), now()
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        live_job = con.execute(
            "SELECT status,project_id FROM inbetween_jobs WHERE id=?", (job_id,)
        ).fetchone()
        live_frame = con.execute(
            "SELECT status,output_path,output_sha256 FROM inbetween_job_frames "
            "WHERE job_id=? AND frame_no=?", (job_id, int(frame_no))
        ).fetchone()
        project = con.execute(
            "SELECT status FROM projects WHERE id=?", (job["project_id"],)
        ).fetchone()
        existing = con.execute(
            "SELECT id FROM frames WHERE shot_id=? AND frame_no=?",
            (job["shot_id"], int(frame_no)),
        ).fetchone()
        if not live_job or live_job["status"] in {"RUNNING", "CANCELLED", "BLOCKED"}:
            raise InbetweenError("Job state changed before frame approval")
        if not project or project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED"}:
            raise PermissionError("Project control state changed before approval")
        if not live_frame or live_frame["status"] != "GENERATED_REVIEW":
            raise InbetweenError("Frame review state changed; reload the job")
        if live_frame["output_path"] != str(output_path) or live_frame["output_sha256"] != checkpoint["output_sha256"]:
            raise InbetweenError("Frame output metadata changed; reload the job")
        if existing:
            raise InbetweenError("A frame is already registered at this shot/frame number")
        con.execute(
            """INSERT INTO assets
            (id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at)
            VALUES(?,?,?,?,?,1,'AI_DRAFT',0,?,?,?,?)""",
            (asset_id, job["project_id"], job["shot_id"], "FRAME", str(output_path),
             checkpoint["output_sha256"],
             json.dumps({"generated_by": "inbetween", "job_id": job_id,
                         "frame_no": int(frame_no)}, ensure_ascii=False),
             timestamp, timestamp),
        )
        con.execute(
            """INSERT INTO asset_versions
            (asset_id,version,path,sha256,change_reason,created_at)
            VALUES(?,1,?,?,? ,?)""",
            (asset_id, str(output_path), checkpoint["output_sha256"],
             f"Approved AI in-between frame from job {job_id}", timestamp),
        )
        con.execute(
            """INSERT INTO frames
            (id,shot_id,frame_no,path,width,height,status,asset_id,created_at)
            VALUES(?,?,?,?,?,?,'AI_DRAFT',?,?)""",
            (frame_id, job["shot_id"], int(frame_no), str(output_path),
             width, height, asset_id, timestamp),
        )
        con.execute(
            """UPDATE inbetween_job_frames SET status='APPROVED',review_note='Approved by user',
               updated_at=? WHERE job_id=? AND frame_no=?""",
            (timestamp, job_id, int(frame_no)),
        )
    result = _refresh_job_state(studio, job_id)
    log_event(
        studio.db, "ANIMATION", "user", "inbetween_frame_approved",
        "inbetween_job", job_id,
        {"frame_no": int(frame_no), "asset_id": asset_id, "frame_id": frame_id,
         "output_sha256": checkpoint["output_sha256"]},
    )
    return result


def reject_inbetween_frame(studio, job_id: str, frame_no: int, reason: str) -> dict:
    reason = (reason or "").strip()
    if not reason:
        raise ValueError("A rejection reason is required")
    if len(reason) > 2000:
        raise ValueError("Rejection reason must not exceed 2000 characters")
    job = studio.db.one("SELECT * FROM inbetween_jobs WHERE id=?", (job_id,))
    if not job:
        raise ValueError("In-between job not found")
    if job["status"] in {"RUNNING", "CANCELLED", "BLOCKED"}:
        raise InbetweenError(f"Cannot review a frame while job is {job['status']}")
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        project = con.execute(
            "SELECT status FROM projects WHERE id=?", (job["project_id"],)
        ).fetchone()
        if not project or project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED"}:
            raise PermissionError("Project control state prevents review")
        cur = con.execute(
            """UPDATE inbetween_job_frames
               SET status='REJECTED',review_note=?,updated_at=?
               WHERE job_id=? AND frame_no=? AND status='GENERATED_REVIEW'""",
            (reason, now(), job_id, int(frame_no)),
        )
        if not cur.rowcount:
            raise InbetweenError("Only generated frames awaiting review can be rejected")
    result = _refresh_job_state(studio, job_id)
    log_event(studio.db, "ANIMATION", "user", "inbetween_frame_rejected",
              "inbetween_job", job_id, {"frame_no": int(frame_no), "reason": reason})
    return result


def get_inbetween_job(studio, job_id: str) -> dict:
    return _snapshot(studio, job_id)
