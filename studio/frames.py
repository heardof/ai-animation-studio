"""Safe raster frame-sequence inspection, preview, import, and batch lifecycle."""
from __future__ import annotations
import json
import os
import re
import shutil
import struct
import uuid
import hashlib
from pathlib import Path
from .util import sha256_file, now

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class FrameBatchError(ValueError):
    pass


SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp"}


def image_dimensions(path: str | Path) -> tuple[int, int]:
    p = Path(path)
    if p.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise FrameBatchError(f"Unsupported image format: {p.suffix or '(no extension)'}")
    if p.suffix.lower() == ".png":
        with p.open("rb") as stream:
            header = stream.read(24)
        if len(header) < 24 or header[:8] != PNG_SIGNATURE or header[12:16] != b"IHDR":
            raise FrameBatchError(f"Invalid PNG file: {p.name}")
        width, height = struct.unpack(">II", header[16:24])
    else:
        try:
            from PIL import Image
        except ImportError as exc:
            raise FrameBatchError("Pillow is required for JPEG/TIFF/WebP/BMP; install with: pip install Pillow") from exc
        try:
            with Image.open(p) as image:
                image.verify()
            with Image.open(p) as image:
                width, height = image.size
        except Exception as exc:
            raise FrameBatchError(f"Invalid or unreadable image: {p.name}: {exc}") from exc
    if width < 1 or height < 1:
        raise FrameBatchError(f"Invalid image dimensions: {p.name}")
    return width, height


def _batch_fingerprint(shot_id: str, fps: int, report: dict) -> str:
    payload = "|".join([shot_id, str(fps), str(report["frame_start"]), str(report["frame_end"])] + [f"{x['frame_no']}:{x['sha256']}" for x in report["frames"]])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_batch_preview(manifest_path: str | Path, columns: int = 6, thumb_size: tuple[int, int] = (240, 135)) -> dict:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:
        raise FrameBatchError("Pillow is required for previews; install with: pip install Pillow") from exc
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frames = manifest["frames"]
    if not frames:
        raise FrameBatchError("Batch contains no frames")
    columns = max(1, min(int(columns), 12))
    rows = (len(frames) + columns - 1) // columns
    cell_w, cell_h = thumb_size[0], thumb_size[1] + 28
    sheet = Image.new("RGB", (columns * cell_w, rows * cell_h), "#20242b")
    draw = ImageDraw.Draw(sheet)
    try:
        for index, item in enumerate(frames):
            with Image.open(item["project_path"]) as source:
                frame = source.convert("RGBA")
                frame.thumbnail(thumb_size)
            x, y = (index % columns) * cell_w, (index // columns) * cell_h
            tile = Image.new("RGBA", thumb_size, "#3b414b")
            tile.alpha_composite(frame, ((thumb_size[0] - frame.width) // 2, (thumb_size[1] - frame.height) // 2))
            sheet.paste(tile.convert("RGB"), (x, y))
            draw.text((x + 8, y + thumb_size[1] + 6), f"Frame {item['frame_no']}", fill="white")
    except Exception as exc:
        raise FrameBatchError(f"Cannot generate preview; verify image files and install Pillow: {exc}") from exc
    contact = manifest_path.parent / "contact-sheet.jpg"
    sheet.save(contact, quality=88)
    preview = manifest_path.parent / "preview.gif"
    images = []
    for item in frames:
        with Image.open(item["project_path"]) as source:
            image = source.convert("RGBA")
            image.thumbnail((640, 360))
            images.append(image.copy())
    duration = max(20, round(1000 / int(manifest["fps"])))
    images[0].save(preview, save_all=True, append_images=images[1:], duration=duration, loop=0, optimize=False)
    manifest["preview"] = {"contact_sheet": str(contact), "animated_gif": str(preview), "columns": columns}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest["preview"]


def list_frame_batches(studio, project_id: str, shot_id: str | None = None) -> list[dict]:
    if shot_id:
        return studio.db.rows("SELECT * FROM frame_batches WHERE project_id=? AND shot_id=? ORDER BY created_at DESC", (project_id, shot_id))
    return studio.db.rows("SELECT * FROM frame_batches WHERE project_id=? ORDER BY created_at DESC", (project_id,))


def _rollback_inbetween_snapshot_batch(studio, batch: dict,
                                     manifest_path: Path, manifest: dict) -> dict:
    """Archive snapshot metadata only; never unregister its source frames/assets."""
    origin = manifest.get("batch_origin") or {}
    if origin.get("kind") != "AI_INBETWEEN_SNAPSHOT" or not origin.get("job_id"):
        raise FrameBatchError("Invalid AI in-between snapshot provenance")
    batch_dir = manifest_path.parent.resolve()
    project_root = (studio.root / studio.config["projects_dir"] / batch["project_id"]).resolve()
    if not batch_dir.is_dir() or not batch_dir.is_relative_to(project_root):
        raise FrameBatchError("AI in-between batch directory is missing or outside project storage")
    frameops_table = studio.db.one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='frame_ops_jobs'"
    )
    if frameops_table:
        active_verification = studio.db.one(
            """SELECT id,status FROM frame_ops_jobs
               WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED') LIMIT 1""",
            (batch["id"],),
        )
        if active_verification:
            raise FrameBatchError(
                f"FrameOps verification job {active_verification['id']} "
                f"({active_verification['status']}) must finish or be cancelled before snapshot rollback"
            )
    archive_dir = batch_dir.parent / "archive" / batch["id"]
    archive_dir.parent.mkdir(parents=True, exist_ok=True)
    if archive_dir.exists():
        raise FrameBatchError("Archive destination already exists; refusing to overwrite")
    os.replace(batch_dir, archive_dir)
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT status,manifest_path FROM frame_batches WHERE id=?", (batch["id"],)
            ).fetchone()
            project = con.execute(
                "SELECT status FROM projects WHERE id=?", (batch["project_id"],)
            ).fetchone()
            package_table = con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='opentoonz_import_packages'"
            ).fetchone()
            active_package = None
            if package_table:
                active_package = con.execute(
                    """SELECT id,status FROM opentoonz_import_packages
                       WHERE batch_id=? AND status IN ('READY','IMPORTED') LIMIT 1""",
                    (batch["id"],),
                ).fetchone()
            frameops_table = con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='frame_ops_jobs'"
            ).fetchone()
            active_verification = None
            if frameops_table:
                active_verification = con.execute(
                    """SELECT id,status FROM frame_ops_jobs
                       WHERE batch_id=? AND status IN ('READY','RUNNING','PAUSED') LIMIT 1""",
                    (batch["id"],),
                ).fetchone()
            if active_verification:
                raise FrameBatchError(
                    f"FrameOps verification job {active_verification['id']} "
                    f"({active_verification['status']}) must finish or be cancelled before snapshot rollback"
                )
            later_batch = con.execute(
                """SELECT id FROM frame_batches
                   WHERE shot_id=? AND status='IMPORTED'
                     AND rowid > (SELECT rowid FROM frame_batches WHERE id=?)
                   LIMIT 1""",
                (batch["shot_id"], batch["id"]),
            ).fetchone()
            if not current or current["status"] != "IMPORTED":
                raise FrameBatchError("Snapshot batch state changed before archive")
            if current["manifest_path"] != str(manifest_path):
                raise FrameBatchError("Snapshot batch manifest path changed before archive")
            if not project or project["status"] in {
                "PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"
            }:
                raise PermissionError("Project entered a protected state before snapshot archive")
            if active_package:
                raise FrameBatchError(
                    f"Snapshot is referenced by active OpenToonz package {active_package['id']} "
                    f"({active_package['status']}); archive or detach it first"
                )
            if later_batch:
                raise FrameBatchError(
                    f"Rollback newer imported batch {later_batch['id']} before {batch['id']}"
                )
            archived_manifest = archive_dir / manifest_path.name
            archived = json.loads(archived_manifest.read_text(encoding="utf-8"))
            if (archived.get("batch_id") != batch["id"]
                    or (archived.get("batch_origin") or {}).get("job_id") != origin["job_id"]):
                raise FrameBatchError("Archived snapshot manifest identity changed")
            if archived.get("preview"):
                for key, value in list(archived["preview"].items()):
                    if isinstance(value, str):
                        archived["preview"][key] = value.replace(str(batch_dir), str(archive_dir))
            archived_manifest.write_text(
                json.dumps(archived, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            con.execute(
                """UPDATE frame_batches
                   SET status='ROLLED_BACK',manifest_path=?,preview_path='',updated_at=?
                   WHERE id=? AND status='IMPORTED'""",
                (str(archived_manifest), now(), batch["id"]),
            )
            # Deliberately do not modify Shot frames, assets, asset versions or Shot FPS/range.
    except Exception:
        os.replace(archive_dir, batch_dir)
        raise
    from .util import log_event
    log_event(
        studio.db, "FRAMEOPS", "user", "inbetween_frame_batch_archived",
        "frame_batch", batch["id"],
        {"job_id": origin["job_id"], "archive": str(archive_dir),
         "source_frames_preserved": True, "frame_assets_preserved": True},
    )
    return {
        "status": "ROLLED_BACK",
        "batch_id": batch["id"],
        "archive": str(archive_dir),
        "source_frames_preserved": True,
        "frame_assets_preserved": True,
        "snapshot_only": True,
    }


def rollback_frame_batch(studio, batch_id: str) -> dict:
    batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (batch_id,))
    if not batch:
        raise FrameBatchError("Frame batch not found")
    if batch["status"] != "IMPORTED":
        raise FrameBatchError(f"Only IMPORTED batches can be rolled back (current: {batch['status']})")
    table = studio.db.one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='frame_ops_fps_plans'"
    )
    if table:
        active_conversion = studio.db.one(
            """SELECT id FROM frame_ops_fps_plans
            WHERE output_batch_id=? AND status='COMPLETED' LIMIT 1""",
            (batch_id,),
        )
        if active_conversion:
            raise FrameBatchError(
                f"Batch belongs to FPS conversion {active_conversion['id']}; use frame-fps-rollback instead"
            )
    package_table = studio.db.one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='opentoonz_import_packages'"
    )
    if package_table:
        active_package = studio.db.one(
            """SELECT id,status FROM opentoonz_import_packages
            WHERE batch_id=? AND status IN ('READY','IMPORTED') LIMIT 1""",
            (batch_id,),
        )
        if active_package:
            raise FrameBatchError(
                f"Frame batch is referenced by OpenToonz package {active_package['id']} "
                f"({active_package['status']}); verify/archive or detach the package first"
            )
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (batch["project_id"],))
    if project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    manifest_path = Path(batch["manifest_path"]).expanduser().resolve()
    try:
        batch_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FrameBatchError(f"Cannot read frame batch manifest before rollback: {exc}") from exc
    if (batch_manifest.get("batch_origin") or {}).get("kind") == "AI_INBETWEEN_SNAPSHOT":
        return _rollback_inbetween_snapshot_batch(
            studio, batch, manifest_path, batch_manifest
        )
    # Rollbacks must follow reverse import order (LIFO), otherwise a newer
    # batch's Shot metadata could be overwritten by an older batch.
    later_batch = studio.db.one(
        """SELECT id FROM frame_batches
        WHERE shot_id=? AND status='IMPORTED'
          AND rowid > (SELECT rowid FROM frame_batches WHERE id=?)
        LIMIT 1""",
        (batch["shot_id"], batch_id),
    )
    if later_batch:
        raise FrameBatchError(
            f"Rollback newer imported batch {later_batch['id']} before {batch_id}"
        )
    shot_state = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (batch["shot_id"],)
    )
    if (shot_state["fps"], shot_state["frame_start"], shot_state["frame_end"]) != (
        batch["fps"], batch["frame_start"], batch["frame_end"]
    ):
        raise FrameBatchError(
            "Shot metadata changed after this batch; refusing to overwrite newer FPS/frame range"
        )
    manifest_path = Path(batch["manifest_path"])
    batch_dir = manifest_path.parent
    archive_dir = batch_dir.parent / "archive" / batch_id
    archive_dir.parent.mkdir(parents=True, exist_ok=True)
    if archive_dir.exists():
        raise FrameBatchError("Archive destination already exists; refusing to overwrite")
    import os
    os.replace(batch_dir, archive_dir)
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_batch = con.execute("SELECT * FROM frame_batches WHERE id=?", (batch_id,)).fetchone()
            later_batch = con.execute(
                """SELECT id FROM frame_batches
                WHERE shot_id=? AND status='IMPORTED'
                  AND rowid > (SELECT rowid FROM frame_batches WHERE id=?)
                LIMIT 1""",
                (batch["shot_id"], batch_id),
            ).fetchone()
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (batch["shot_id"],)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (batch["project_id"],)
            ).fetchone()
            if not current_project or current_project["status"] in {
                "PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"
            }:
                raise PermissionError("Project entered a protected state before rollback could commit")
            if not current_batch or current_batch["status"] != "IMPORTED":
                raise FrameBatchError("Batch state changed before rollback could commit")
            package_table = con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='opentoonz_import_packages'"
            ).fetchone()
            if package_table:
                active_package = con.execute(
                    """SELECT id,status FROM opentoonz_import_packages
                    WHERE batch_id=? AND status IN ('READY','IMPORTED') LIMIT 1""",
                    (batch_id,),
                ).fetchone()
                if active_package:
                    raise FrameBatchError(
                        f"Frame batch is referenced by OpenToonz package {active_package['id']} "
                        f"({active_package['status']}); verify/archive or detach the package first"
                    )

            if later_batch:
                raise FrameBatchError(
                    f"Rollback newer imported batch {later_batch['id']} before {batch_id}"
                )
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                batch["fps"], batch["frame_start"], batch["frame_end"]
            ):
                raise FrameBatchError(
                    "Shot metadata changed during rollback; refusing to overwrite it"
                )
            archived_manifest = archive_dir / manifest_path.name
            manifest = json.loads(archived_manifest.read_text(encoding="utf-8"))
            for item in manifest["frames"]:
                archived_path = item["project_path"].replace(str(batch_dir), str(archive_dir))
                frame_row = con.execute(
                    "SELECT id,asset_id FROM frames WHERE shot_id=? AND frame_no=? AND path=?",
                    (batch["shot_id"], item["frame_no"], item["project_path"]),
                ).fetchone()
                if frame_row and frame_row["asset_id"]:
                    asset_id = frame_row["asset_id"]
                    # Preserve the current version pointer when the frame asset
                    # was revised outside the imported batch directory. Only the
                    # initial batch-owned version path moves into the archive.
                    con.execute(
                        "UPDATE assets SET status='ARCHIVED',updated_at=? WHERE id=?",
                        (now(), asset_id),
                    )
                    con.execute(
                        "UPDATE assets SET path=? WHERE id=? AND path=?",
                        (archived_path, asset_id, item["project_path"]),
                    )
                    con.execute(
                        "UPDATE asset_versions SET path=? WHERE asset_id=? AND path=?",
                        (archived_path, asset_id, item["project_path"]),
                    )
                    item["asset_id"] = asset_id
                    item["asset_status"] = "ARCHIVED"
                con.execute(
                    "DELETE FROM frames WHERE shot_id=? AND frame_no=? AND path=?",
                    (batch["shot_id"], item["frame_no"], item["project_path"]),
                )
                item["project_path"] = archived_path
            if manifest.get("preview"):
                for key, value in list(manifest["preview"].items()):
                    if isinstance(value, str):
                        manifest["preview"][key] = value.replace(str(batch_dir), str(archive_dir))
            archived_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            con.execute("UPDATE frame_batches SET status='ROLLED_BACK',manifest_path=?,preview_path='',updated_at=? WHERE id=?",
                        (str(archived_manifest), now(), batch_id))
            if (batch["previous_fps"] is not None
                    and batch["previous_frame_start"] is not None
                    and batch["previous_frame_end"] is not None):
                con.execute(
                    "UPDATE shots SET fps=?,frame_start=?,frame_end=? WHERE id=?",
                    (batch["previous_fps"], batch["previous_frame_start"],
                     batch["previous_frame_end"], batch["shot_id"]),
                )
    except Exception:
        os.replace(archive_dir, batch_dir)
        raise
    from .util import log_event
    log_event(studio.db, "ASSET", "user", "frame_batch_rolled_back", "frame_batch", batch_id, {"archive": str(archive_dir)})
    return {"status": "ROLLED_BACK", "batch_id": batch_id, "archive": str(archive_dir), "files_preserved": True}


def inspect_frame_files(files: list[str | Path], expected_start: int | None = None,
                        expected_end: int | None = None) -> dict:
    if not files:
        raise FrameBatchError("No frame files supplied")
    parsed = []
    seen = {}
    for value in files:
        path = Path(value).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        match = re.search(r"(\d+)(?=\.[^.]+$)", path.name)
        if not match:
            raise FrameBatchError(f"Filename must end with a frame number, e.g. shot_0001.png: {path.name}")
        number = int(match.group(1))
        if number in seen:
            raise FrameBatchError(f"Duplicate frame number {number}: {seen[number]} and {path.name}")
        seen[number] = path.name
        width, height = image_dimensions(path)
        parsed.append({"frame_no": number, "source": str(path), "filename": path.name,
                       "width": width, "height": height, "sha256": sha256_file(path)})
    parsed.sort(key=lambda item: item["frame_no"])
    start = expected_start if expected_start is not None else parsed[0]["frame_no"]
    end = expected_end if expected_end is not None else parsed[-1]["frame_no"]
    if start < 1 or end < start:
        raise FrameBatchError("Invalid expected frame range")
    present = {item["frame_no"] for item in parsed}
    missing = [n for n in range(start, end + 1) if n not in present]
    dimensions = sorted({(item["width"], item["height"]) for item in parsed})
    outside = [n for n in present if n < start or n > end]
    return {"frame_count": len(parsed), "frame_start": start, "frame_end": end,
            "missing_frame_numbers": missing, "out_of_range_frame_numbers": sorted(outside),
            "dimensions_consistent": len(dimensions) == 1, "dimensions": [list(x) for x in dimensions],
            "frames": parsed,
            "passed": not missing and not outside and len(dimensions) == 1}


def import_frame_batch(studio, project_id: str, shot_id: str, files: list[str | Path],
                       fps: int | None = None, expected_start: int | None = None,
                       expected_end: int | None = None, allow_incomplete: bool = False) -> dict:
    shot = studio.db.one("SELECT * FROM shots WHERE id=? AND project_id=?", (shot_id, project_id))
    if not shot:
        raise FrameBatchError("Shot does not exist in the specified project")
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (project_id,))
    if project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    rate = fps if fps is not None else shot["fps"]
    if rate < 1 or rate > 240:
        raise FrameBatchError("FPS must be between 1 and 240")
    start = expected_start if expected_start is not None else shot["frame_start"]
    end = expected_end if expected_end is not None else shot["frame_end"]
    report = inspect_frame_files(files, start, end)
    if not report["passed"] and not allow_incomplete:
        raise FrameBatchError("Frame batch validation failed; use --allow-incomplete only after reviewing the report: " +
                              json.dumps({k: report[k] for k in ("missing_frame_numbers", "out_of_range_frame_numbers", "dimensions_consistent", "dimensions")}, ensure_ascii=False))
    fingerprint = _batch_fingerprint(shot_id, rate, report)
    prior = studio.db.one("SELECT * FROM frame_batches WHERE shot_id=? AND fingerprint=? AND status='IMPORTED' ORDER BY created_at DESC LIMIT 1", (shot_id, fingerprint))
    if prior:
        return {"status": "ALREADY_IMPORTED", "batch_id": prior["id"], "manifest": prior["manifest_path"],
                "imported_frames": prior["frame_count"], "fps": prior["fps"], "idempotent": True}
    existing = {row["frame_no"] for row in studio.db.rows("SELECT frame_no FROM frames WHERE shot_id=?", (shot_id,))}
    collisions = sorted(existing.intersection(x["frame_no"] for x in report["frames"]))
    if collisions:
        raise FrameBatchError(f"Frames already registered in this shot: {collisions}")
    batch_id = uuid.uuid4().hex[:12]
    project_root = studio.root / studio.config["projects_dir"] / project_id
    batch_dir = (project_root / "shots" / shot_id / "frame_batches" / batch_id).resolve()
    batch_dir.mkdir(parents=True, exist_ok=False)
    copied = []
    try:
        for item in report["frames"]:
            dest = batch_dir / f"frame_{item['frame_no']:06d}{Path(item['source']).suffix.lower()}"
            shutil.copy2(item["source"], dest)
            if sha256_file(dest) != item["sha256"]:
                raise FrameBatchError(f"Hash mismatch after copy: {dest.name}")
            item["project_path"] = str(dest)
            item["asset_id"] = f"ast_{uuid.uuid4().hex[:12]}"
            copied.append(item)
        # Build the complete manifest and previews before touching relational state.
        # The DB registration below is one transaction, so failures cannot leave
        # orphaned frame rows or mutate shot metadata without a frame_batches row.
        manifest = {"batch_id": batch_id, "project_id": project_id, "shot_id": shot_id,
                    "fps": rate, "imported_at": now(), "source_files_preserved": True,
                    **report, "frames": copied}
        manifest_path = batch_dir / "frame-batch-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        preview_info = {}
        try:
            preview_info = create_batch_preview(manifest_path)
        except Exception as preview_error:
            manifest["preview_error"] = str(preview_error)
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=? AND project_id=?",
                (shot_id, project_id),
            ).fetchone()
            if not current_shot:
                raise FrameBatchError("Shot was removed before batch registration")
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                shot["fps"], shot["frame_start"], shot["frame_end"]
            ):
                raise FrameBatchError(
                    "Shot metadata changed while preparing the batch; re-run import against the latest Shot state"
                )
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (project_id,)
            ).fetchone()
            if not current_project or current_project["status"] in {
                "PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"
            }:
                raise PermissionError("Project entered a protected state before batch registration")
            concurrent_prior = con.execute(
                """SELECT id,manifest_path,frame_count,fps FROM frame_batches
                WHERE shot_id=? AND fingerprint=? AND status='IMPORTED'
                ORDER BY rowid DESC LIMIT 1""",
                (shot_id, fingerprint),
            ).fetchone()
            if concurrent_prior:
                shutil.rmtree(batch_dir, ignore_errors=True)
                return {
                    "status": "ALREADY_IMPORTED", "batch_id": concurrent_prior["id"],
                    "manifest": concurrent_prior["manifest_path"],
                    "imported_frames": concurrent_prior["frame_count"],
                    "fps": concurrent_prior["fps"], "idempotent": True,
                }
            concurrent_existing = {
                row["frame_no"] for row in con.execute(
                    "SELECT frame_no FROM frames WHERE shot_id=?", (shot_id,)
                ).fetchall()
            }
            concurrent_collisions = sorted(
                concurrent_existing.intersection(item["frame_no"] for item in copied)
            )
            if concurrent_collisions:
                raise FrameBatchError(
                    f"Frames were registered by another operation while preparing this batch: {concurrent_collisions}"
                )
            for item in copied:
                ts = now()
                con.execute(
                    """INSERT INTO assets
                    (id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (item["asset_id"], project_id, shot_id, "FRAME", item["project_path"], 1,
                     "AI_DRAFT", 0, item["sha256"], f"Imported frame {item['frame_no']} from batch {batch_id}", ts, ts),
                )
                con.execute(
                    """INSERT INTO asset_versions
                    (asset_id,version,path,sha256,change_reason,created_at)
                    VALUES(?,?,?,?,?,?)""",
                    (item["asset_id"], 1, item["project_path"], item["sha256"],
                     f"Initial frame import from batch {batch_id}", ts),
                )
                con.execute(
                    """INSERT INTO frames
                    (id,shot_id,frame_no,path,width,height,status,asset_id,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?)""",
                    (f"frm_{uuid.uuid4().hex[:12]}", shot_id, item["frame_no"], item["project_path"],
                     item["width"], item["height"], "AI_DRAFT", item["asset_id"], ts),
                )
            con.execute(
                "UPDATE shots SET fps=?,frame_start=?,frame_end=? WHERE id=?",
                (rate, start, end, shot_id),
            )
            con.execute(
                """INSERT INTO frame_batches
                (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,fingerprint,
                 manifest_path,preview_path,created_at,updated_at,previous_fps,previous_frame_start,previous_frame_end)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (batch_id, project_id, shot_id, "IMPORTED", rate, start, end, len(copied), fingerprint,
                 str(manifest_path), preview_info.get("contact_sheet", ""), now(), now(),
                 shot["fps"], shot["frame_start"], shot["frame_end"]),
            )
        from .util import log_event
        log_event(studio.db, "ASSET", "user", "frame_batch_imported", "shot", shot_id,
                  {"batch_id": batch_id, "count": len(copied), "fps": rate, "manifest": str(manifest_path)})
        return {"status": "IMPORTED", "batch_id": batch_id, "manifest": str(manifest_path),
                "imported_frames": len(copied), "fps": rate, "validation": report,
                "source_files_preserved": True, "preview": preview_info, "idempotent": False}
    except Exception:
        shutil.rmtree(batch_dir, ignore_errors=True)
        raise
