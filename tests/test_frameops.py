import hashlib
import json
import multiprocessing
import os
import sqlite3
import time
import tracemalloc
import uuid
from contextlib import contextmanager
import struct
import threading
from pathlib import Path

import pytest

from studio.core import Studio
from studio.frameops import (
    FrameOpsError, approve_fps_plan, cancel_job, create_fps_plan, execute_fps_plan,
    rollback_fps_conversion, create_verify_job, diff_batches, get_job, resume_job, retry_failed, run_job,
)



def _crash_holding_job_lock(db_path, job_id, started):
    import time
    import studio.frameops as frameops

    class DummyDB:
        path = Path(db_path)

    class DummyStudio:
        db = DummyDB()

    with frameops._job_lock(DummyStudio(), job_id):
        with sqlite3.connect(db_path) as con:
            con.execute("UPDATE frame_ops_jobs SET status='RUNNING' WHERE id=?", (job_id,))
        started.set()
        time.sleep(30)


def png_header(width=1, height=1):
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
            + struct.pack(">II", width, height) + b"\x08\x06\x00\x00\x00")


def setup_batch(tmp_path, frame_map=None, batch_id="batch_a", fps=24):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("FrameOps test")
    effective_map = frame_map if frame_map is not None else {1: png_header(), 2: png_header()}
    frame_start, frame_end = min(effective_map), max(effective_map)
    shot = studio.create_shot(
        project["id"], "shot", 1, fps=fps, frame_start=frame_start, frame_end=frame_end
    )
    folder = tmp_path / studio.config["projects_dir"] / project["id"] / "shots" / shot["id"] / "frame_batches" / batch_id
    folder.mkdir(parents=True)
    frames = []
    for number, payload in effective_map.items():
        path = folder / f"frame_{number:06d}.png"
        path.write_bytes(payload)
        frames.append({
            "frame_no": number, "project_path": str(path), "sha256": hashlib.sha256(payload).hexdigest(),
            "width": 1, "height": 1, "filename": path.name,
        })
    manifest = {"batch_id": batch_id, "project_id": project["id"], "shot_id": shot["id"],
                "fps": fps, "frames": frames}
    manifest_path = folder / "frame-batch-manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_batches
            (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,fingerprint,
             manifest_path,preview_path,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (batch_id, project["id"], shot["id"], "IMPORTED", fps, frame_start,
             frame_end, len(frames), "fingerprint_" + batch_id,
             str(manifest_path), "", "now", "now"),
        )
    return studio, project, shot, manifest


def attach_batch_frame_rows(studio, manifest):
    """Create the frame/asset rows produced by a normal frame-batch import."""
    with studio.db.connect() as con:
        for item in manifest["frames"]:
            asset_id = "ast_" + uuid.uuid4().hex[:12]
            created_at = "now"
            con.execute(
                """INSERT INTO assets
                (id,project_id,shot_id,kind,path,version,status,locked,sha256,notes,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (asset_id, manifest["project_id"], manifest["shot_id"], "FRAME",
                 item["project_path"], 1, "AI_DRAFT", 0, item["sha256"],
                 "FPS conversion test fixture", created_at, created_at),
            )
            con.execute(
                """INSERT INTO asset_versions
                (asset_id,version,path,sha256,change_reason,created_at)
                VALUES(?,?,?,?,?,?)""",
                (asset_id, 1, item["project_path"], item["sha256"],
                 "Initial fixture import", created_at),
            )
            con.execute(
                """INSERT INTO frames
                (id,shot_id,frame_no,path,width,height,status,asset_id,created_at)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                ("frm_" + uuid.uuid4().hex[:12], manifest["shot_id"], item["frame_no"],
                 item["project_path"], item["width"], item["height"], "AI_DRAFT",
                 asset_id, created_at),
            )


def test_create_verify_job_persists_one_checkpoint_per_frame(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    assert job["status"] == "READY"
    assert job["total_frames"] == 2
    assert [x["status"] for x in job["checkpoints"]] == ["PENDING", "PENDING"]


def test_run_job_verifies_only_requested_batch_size_and_resume_completes(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)
    first = run_job(studio, job["id"])
    assert first["status"] == "READY"
    assert first["verified_frames"] == 1
    assert first["total_frames"] == 2
    second = resume_job(studio, job["id"], batch_size=1)
    assert second["status"] == "COMPLETED"
    assert second["verified_frames"] == 2


def test_failed_frame_is_recorded_and_can_be_retried_after_repair(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path)
    frame = Path(manifest["frames"][0]["project_path"])
    frame.write_bytes(b"tampered")
    job = create_verify_job(studio, "batch_a")
    result = run_job(studio, job["id"])
    assert result["status"] == "FAILED"
    failed = next(x for x in result["checkpoints"] if x["frame_no"] == 1)
    assert failed["status"] == "FAILED"
    frame.write_bytes(png_header())
    retried = retry_failed(studio, job["id"], frame_no=1)
    assert retried["status"] == "COMPLETED"


def test_job_rejects_batch_that_is_not_imported(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    with studio.db.connect() as con:
        con.execute("UPDATE frame_batches SET status='ROLLED_BACK' WHERE id='batch_a'")
    with pytest.raises(FrameOpsError):
        create_verify_job(studio, "batch_a")


def test_job_rejects_invalid_batch_size(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    with pytest.raises(FrameOpsError):
        create_verify_job(studio, "batch_a", 0)


def test_pause_state_stops_execution_and_resume_requires_release(tmp_path):
    studio, project, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    studio.set_project_status(project["id"], "PAUSED")
    result = run_job(studio, job["id"])
    assert result["status"] == "PAUSED"
    assert result["verified_frames"] == 0
    with pytest.raises(PermissionError):
        resume_job(studio, job["id"])
    studio.set_project_status(project["id"], "PRODUCTION")
    assert resume_job(studio, job["id"])["status"] == "COMPLETED"


def test_cancel_request_is_persisted_and_cancels_on_next_checkpoint(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    cancel_job(studio, job["id"])
    result = run_job(studio, job["id"])
    assert result["status"] == "CANCELLED"


def test_fps_plan_requires_explicit_confirmation_and_does_not_execute_until_command(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    plan = create_fps_plan(studio, "batch_a", 12, "resample")
    assert plan["status"] == "AWAITING_USER_APPROVAL"
    assert plan["execution_status"] == "AWAITING_APPROVAL"
    with pytest.raises(PermissionError):
        approve_fps_plan(studio, plan["id"], False)
    approved = approve_fps_plan(studio, plan["id"], True)
    assert approved["approved"] == 1
    assert approved["status"] == "APPROVED"
    assert approved["execution_status"] == "READY"
    assert studio.db.one("SELECT status FROM frame_batches WHERE id='batch_a'")["status"] == "IMPORTED"


def test_fps_source_index_mapping_is_nearest_center_and_directional():
    from studio.frameops import _fps_output_sources

    assert _fps_output_sources(4, 24, 12, "drop-frames") == [0, 2]
    assert _fps_output_sources(2, 24, 30, "duplicate-frames") == [0, 1, 1]
    assert _fps_output_sources(2, 24, 24, "keep-frame-numbers") == [0, 1]


def test_fps_plan_rejects_invalid_target_and_strategy_direction(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    with pytest.raises(FrameOpsError, match="no-op"):
        create_fps_plan(studio, "batch_a", 24, "resample")
    with pytest.raises(FrameOpsError, match="drop-frames requires"):
        create_fps_plan(studio, "batch_a", 30, "drop-frames")
    with pytest.raises(FrameOpsError, match="duplicate-frames requires"):
        create_fps_plan(studio, "batch_a", 12, "duplicate-frames")
    with pytest.raises(FrameOpsError):
        create_fps_plan(studio, "batch_a", 12, "invent-frames")


def test_fps_conversion_resamples_creates_a_new_batch_and_can_be_rolled_back(tmp_path):
    from studio.frames import FrameBatchError, rollback_frame_batch

    studio, _, shot, manifest = setup_batch(tmp_path, fps=24)
    attach_batch_frame_rows(studio, manifest)
    source_paths = [Path(item["project_path"]) for item in manifest["frames"]]
    source_rows = studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],))
    source_assets = studio.db.rows("SELECT * FROM assets WHERE shot_id=? ORDER BY id", (shot["id"],))

    plan = create_fps_plan(studio, "batch_a", 12, "resample")
    approve_fps_plan(studio, plan["id"], True)
    result = execute_fps_plan(studio, plan["id"])

    assert result["status"] == "COMPLETED"
    assert result["source_batch_id"] == "batch_a"
    assert result["fps"] == 12
    assert result["frame_count"] == 1
    assert result["generated_inbetweens"] is False
    assert all(path.is_file() for path in source_paths)
    assert studio.db.one("SELECT status FROM frame_batches WHERE id='batch_a'")["status"] == "SUPERSEDED"
    assert studio.db.one(
        "SELECT status FROM frame_batches WHERE id=?", (result["output_batch_id"],)
    )["status"] == "IMPORTED"
    assert studio.db.one("SELECT fps FROM shots WHERE id=?", (shot["id"],))["fps"] == 12
    active_frames = studio.db.rows("SELECT * FROM frames WHERE shot_id=?", (shot["id"],))
    assert len(active_frames) == 1
    assert Path(active_frames[0]["path"]).is_file()
    assert active_frames[0]["path"] != source_rows[0]["path"]
    assert all(
        studio.db.one("SELECT status FROM assets WHERE id=?", (asset["id"],))["status"] == "ARCHIVED"
        for asset in source_assets
    )
    with pytest.raises(FrameBatchError, match="frame-fps-rollback"):
        rollback_frame_batch(studio, result["output_batch_id"])

    rolled_back = rollback_fps_conversion(studio, plan["id"])
    assert rolled_back["status"] == "ROLLED_BACK"
    assert rolled_back["restored_fps"] == 24
    assert studio.db.one("SELECT status FROM frame_batches WHERE id='batch_a'")["status"] == "IMPORTED"
    assert studio.db.one(
        "SELECT status FROM frame_batches WHERE id=?", (result["output_batch_id"],)
    )["status"] == "ROLLED_BACK"
    assert studio.db.one("SELECT fps FROM shots WHERE id=?", (shot["id"],))["fps"] == 24
    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],)) == source_rows
    for asset in source_assets:
        restored_asset = studio.db.one("SELECT * FROM assets WHERE id=?", (asset["id"],))
        assert restored_asset["status"] == asset["status"]
        assert restored_asset["path"] == asset["path"]
        assert restored_asset["version"] == asset["version"]
    assert Path(rolled_back["archive"]).is_dir()


def test_fps_conversion_database_failure_keeps_source_batch_intact(tmp_path, monkeypatch):
    studio, _, shot, manifest = setup_batch(tmp_path, fps=24)
    attach_batch_frame_rows(studio, manifest)
    original_frames = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],)
    )
    original_assets = studio.db.rows(
        "SELECT * FROM assets WHERE shot_id=? ORDER BY id", (shot["id"],)
    )
    plan = create_fps_plan(studio, "batch_a", 12, "resample")
    approve_fps_plan(studio, plan["id"], True)
    original_connect = studio.db.connect

    @contextmanager
    def fail_output_batch_insert():
        with original_connect() as connection:
            class ConnectionProxy:
                def execute(self, sql, params=()):
                    if sql.lstrip().upper().startswith("INSERT INTO FRAME_BATCHES"):
                        raise RuntimeError("simulated converted batch registration failure")
                    return connection.execute(sql, params)

                def __getattr__(self, name):
                    return getattr(connection, name)

            yield ConnectionProxy()

    monkeypatch.setattr(studio.db, "connect", fail_output_batch_insert)
    with pytest.raises(RuntimeError, match="simulated converted batch registration failure"):
        execute_fps_plan(studio, plan["id"])
    monkeypatch.setattr(studio.db, "connect", original_connect)

    assert studio.db.one("SELECT status FROM frame_batches WHERE id='batch_a'")["status"] == "IMPORTED"
    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],)) == original_frames
    assert studio.db.rows("SELECT * FROM assets WHERE shot_id=? ORDER BY id", (shot["id"],)) == original_assets
    assert studio.db.one("SELECT fps FROM shots WHERE id=?", (shot["id"],))["fps"] == 24
    assert studio.db.one(
        "SELECT status,error_text FROM frame_ops_fps_plans WHERE id=?", (plan["id"],)
    )["status"] == "APPROVED"
    assert "simulated converted batch registration failure" in studio.db.one(
        "SELECT error_text FROM frame_ops_fps_plans WHERE id=?", (plan["id"],)
    )["error_text"]
    batch_dirs = list(
        (studio.root / studio.config["projects_dir"]).rglob("frame-batch-manifest.json")
    )
    assert len(batch_dirs) == 1


def test_fps_rollback_refuses_modified_source_or_output_files(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path, fps=24)
    attach_batch_frame_rows(studio, manifest)
    plan = create_fps_plan(studio, "batch_a", 12, "resample")
    approve_fps_plan(studio, plan["id"], True)
    result = execute_fps_plan(studio, plan["id"])

    source_path = Path(manifest["frames"][0]["project_path"])
    original_source_bytes = source_path.read_bytes()
    source_path.write_bytes(b"modified source after FPS conversion")
    with pytest.raises(FrameOpsError, match="Original source frame changed"):
        rollback_fps_conversion(studio, plan["id"])
    source_path.write_bytes(original_source_bytes)

    output_batch = studio.db.one(
        "SELECT * FROM frame_batches WHERE id=?", (result["output_batch_id"],)
    )
    output_manifest = json.loads(Path(output_batch["manifest_path"]).read_text(encoding="utf-8"))
    output_path = Path(output_manifest["frames"][0]["project_path"])
    original_output_bytes = output_path.read_bytes()
    output_path.write_bytes(b"modified output after FPS conversion")
    with pytest.raises(FrameOpsError, match="Converted output frame changed"):
        rollback_fps_conversion(studio, plan["id"])
    output_path.write_bytes(original_output_bytes)

    assert studio.db.one(
        "SELECT status FROM frame_batches WHERE id=?", (result["output_batch_id"],)
    )["status"] == "IMPORTED"
    assert studio.db.one(
        "SELECT status FROM frame_ops_fps_plans WHERE id=?", (plan["id"],)
    )["status"] == "COMPLETED"


def test_fps_conversion_keep_frame_numbers_changes_rate_without_sampling(tmp_path):
    studio, _, shot, manifest = setup_batch(tmp_path, fps=24)
    attach_batch_frame_rows(studio, manifest)
    plan = create_fps_plan(studio, "batch_a", 30, "keep-frame-numbers")
    approve_fps_plan(studio, plan["id"], True)
    result = execute_fps_plan(studio, plan["id"])
    assert result["frame_count"] == 2
    assert (result["frame_start"], result["frame_end"]) == (1, 2)
    assert studio.db.one("SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (shot["id"],)) == {
        "fps": 30, "frame_start": 1, "frame_end": 2
    }


def test_fps_conversion_rejects_active_frameops_job_and_hash_tampering(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path, fps=24)
    attach_batch_frame_rows(studio, manifest)
    plan = create_fps_plan(studio, "batch_a", 12, "resample")
    approve_fps_plan(studio, plan["id"], True)
    job = create_verify_job(studio, "batch_a")
    with pytest.raises(FrameOpsError, match="FrameOps job"):
        execute_fps_plan(studio, plan["id"])
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='CANCELLED' WHERE id=?", (job["id"],))
    Path(manifest["frames"][0]["project_path"]).write_bytes(b"tampered")
    with pytest.raises(FrameOpsError, match="hash mismatch"):
        execute_fps_plan(studio, plan["id"])
    assert studio.db.one("SELECT status FROM frame_batches WHERE id='batch_a'")["status"] == "IMPORTED"
    assert studio.db.one("SELECT status FROM frame_ops_fps_plans WHERE id=?", (plan["id"],))["status"] == "APPROVED"



def test_batch_diff_reports_added_removed_and_modified_frames(tmp_path):
    studio, project, shot, _ = setup_batch(tmp_path, {1: png_header(), 2: png_header()}, "batch_a")
    # Create a second imported batch with changed frame 2 and new frame 3.
    folder = tmp_path / studio.config["projects_dir"] / project["id"] / "shots" / shot["id"] / "frame_batches" / "batch_b"
    folder.mkdir(parents=True)
    payloads = {2: png_header(2, 1), 3: png_header()}
    items = []
    for number, payload in payloads.items():
        path = folder / f"frame_{number:06d}.png"
        path.write_bytes(payload)
        items.append({"frame_no": number, "project_path": str(path),
                      "sha256": hashlib.sha256(payload).hexdigest(), "width": 2 if number == 2 else 1,
                      "height": 1, "filename": path.name})
    manifest_path = folder / "frame-batch-manifest.json"
    manifest_path.write_text(json.dumps({"frames": items}), encoding="utf-8")
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_batches
            (id,project_id,shot_id,status,fps,frame_start,frame_end,frame_count,fingerprint,
             manifest_path,preview_path,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("batch_b", project["id"], shot["id"], "IMPORTED", 24, 2, 3, 2, "fingerprint_b",
             str(manifest_path), "", "now", "now"),
        )
    result = diff_batches(studio, "batch_a", "batch_b")
    assert result["added"] == [3]
    assert result["removed"] == [1]
    assert result["changed"][0]["frame_no"] == 2


def test_batch_diff_reports_exact_duplicate_hash_groups(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path)
    manifest["frames"].append({**manifest["frames"][0], "frame_no": 3})
    manifest_path = Path(studio.db.one("SELECT manifest_path FROM frame_batches WHERE id='batch_a'")["manifest_path"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with studio.db.connect() as con:
        con.execute("UPDATE frame_batches SET frame_count=3,frame_end=3 WHERE id='batch_a'")
    result = diff_batches(studio, "batch_a", "batch_a")
    assert result["right_batch_exact_duplicate_frames"] == [[1, 2, 3]]
    assert result["right_batch_incomplete_manifest_frames"] == []


def test_frame_path_outside_project_workspace_is_rejected(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path)
    external = tmp_path / "outside.png"
    external.write_bytes(png_header())
    manifest["frames"][0]["project_path"] = str(external)
    manifest_path = Path(studio.db.one("SELECT manifest_path FROM frame_batches WHERE id='batch_a'")["manifest_path"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    job = create_verify_job(studio, "batch_a")
    result = run_job(studio, job["id"])
    assert result["status"] == "FAILED"
    assert "escapes project workspace" in result["checkpoints"][0]["message"]


def test_completed_job_is_idempotent_on_run(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    completed = run_job(studio, job["id"])
    again = run_job(studio, job["id"])
    assert completed["status"] == "COMPLETED"
    assert again["status"] == "COMPLETED"
    assert again["verified_frames"] == 2


def test_retry_rejects_when_there_are_no_failed_checkpoints(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    run_job(studio, job["id"])
    with pytest.raises(FrameOpsError):
        retry_failed(studio, job["id"])


def test_runner_rejects_job_already_marked_running(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='RUNNING' WHERE id=?", (job["id"],))
    with pytest.raises(FrameOpsError, match="not ready to run"):
        run_job(studio, job["id"], batch_size=1)


def test_stale_running_job_recovers_only_after_runner_process_exits(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)

    context = multiprocessing.get_context("spawn")
    started = context.Event()
    process = context.Process(
        target=_crash_holding_job_lock,
        args=(str(studio.db.path), job["id"], started),
    )
    process.start()
    try:
        assert started.wait(10), "child runner did not acquire the job lock"
        with pytest.raises(FrameOpsError, match="already being processed"):
            resume_job(studio, job["id"], batch_size=1)
    finally:
        process.terminate()
        process.join(10)
        if process.is_alive():
            process.kill()
            process.join(5)

    assert process.exitcode is not None
    recovered = resume_job(studio, job["id"], batch_size=1)
    assert recovered["status"] == "READY"
    assert recovered["verified_frames"] == 1
    completed = resume_job(studio, job["id"], batch_size=1)
    assert completed["status"] == "COMPLETED"


def _hold_sqlite_writer_lock(db_path, acquired, release):
    connection = sqlite3.connect(db_path, timeout=5.0, isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        acquired.set()
        release.wait(5)
        connection.rollback()
    finally:
        connection.close()


def test_sqlite_busy_timeout_waits_for_short_writer_lock(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    acquired = threading.Event()
    release = threading.Event()
    holder = threading.Thread(
        target=_hold_sqlite_writer_lock,
        args=(str(studio.db.path), acquired, release),
        daemon=True,
    )
    holder.start()
    try:
        assert acquired.wait(5), "lock holder did not acquire SQLite write lock"
        timer = threading.Timer(0.2, release.set)
        timer.start()
        with studio.db.connect() as con:
            assert con.execute("PRAGMA busy_timeout").fetchone()[0] == 10000
            con.execute("UPDATE projects SET updated_at=updated_at WHERE id=?",
                        (studio.db.one("SELECT id FROM projects LIMIT 1")["id"],))
    finally:
        release.set()
        holder.join(5)
    assert not holder.is_alive()


def test_cancellation_arriving_during_last_frame_wins_finalization(tmp_path, monkeypatch):
    import studio.frameops as frameops

    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)
    original = frameops._verify_one

    def cancel_after_check(studio_arg, batch, frame):
        result = original(studio_arg, batch, frame)
        cancel_job(studio_arg, job["id"])
        return result

    monkeypatch.setattr(frameops, "_verify_one", cancel_after_check)
    result = run_job(studio, job["id"], batch_size=1)
    assert result["status"] == "CANCELLED"
    assert result["verified_frames"] == 1
    assert result["checkpoints"][1]["status"] == "PENDING"


def test_resume_preserves_pending_cancel_request_on_stale_job(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    with studio.db.connect() as con:
        con.execute(
            "UPDATE frame_ops_jobs SET status='RUNNING',cancel_requested=1 WHERE id=?",
            (job["id"],),
        )
    result = resume_job(studio, job["id"])
    assert result["status"] == "CANCELLED"
    assert result["verified_frames"] == 0


def test_cancel_arriving_during_resume_is_not_cleared(tmp_path, monkeypatch):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='RUNNING' WHERE id=?", (job["id"],))

    original_one = studio.db.one
    injected = {"done": False}

    def cancel_after_resume_read(sql, params=()):
        result = original_one(sql, params)
        if (not injected["done"] and "SELECT * FROM frame_ops_jobs WHERE id=?" in sql
                and params == (job["id"],)):
            injected["done"] = True
            cancel_job(studio, job["id"])
        return result

    monkeypatch.setattr(studio.db, "one", cancel_after_resume_read)
    result = resume_job(studio, job["id"])
    assert injected["done"]
    assert result["status"] == "CANCELLED"
    assert result["checkpoints"][0]["status"] == "PENDING"


def test_cancel_request_is_finalized_immediately_even_when_project_is_paused(tmp_path):
    studio, project, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    studio.set_project_status(project["id"], "PAUSED")
    result = cancel_job(studio, job["id"])
    assert result["status"] == "CANCELLED"
    assert result["verified_frames"] == 0


def test_cancel_idle_failed_job_finalizes_without_retry(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='FAILED' WHERE id=?", (job["id"],))
    result = cancel_job(studio, job["id"])
    assert result["status"] == "CANCELLED"
    assert result["cancel_requested"] == 1


def test_disk_full_during_checkpoint_commit_preserves_pending_frame(tmp_path, monkeypatch):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)
    original_connect = studio.db.connect

    @contextmanager
    def fail_checkpoint_write():
        with original_connect() as connection:
            class ConnectionProxy:
                def execute(self, sql, params=()):
                    if sql.lstrip().startswith("UPDATE frame_ops_checkpoints SET status="):
                        raise sqlite3.OperationalError("database or disk is full")
                    return connection.execute(sql, params)

                def __getattr__(self, name):
                    return getattr(connection, name)

            yield ConnectionProxy()

    monkeypatch.setattr(studio.db, "connect", fail_checkpoint_write)
    with pytest.raises(sqlite3.OperationalError, match="database or disk is full"):
        run_job(studio, job["id"], batch_size=1)

    monkeypatch.setattr(studio.db, "connect", original_connect)
    interrupted = get_job(studio, job["id"])
    assert interrupted["status"] == "RUNNING"
    assert interrupted["checkpoints"][0]["status"] == "PENDING"

    recovered = resume_job(studio, job["id"], batch_size=1)
    assert recovered["verified_frames"] == 1
    assert recovered["status"] == "READY"


def test_synthetic_500_frame_batch_memory_and_resume_baseline(tmp_path):
    frames = {number: png_header() for number in range(1, 501)}
    studio, _, _, _ = setup_batch(tmp_path, frames)
    tracemalloc.start()
    started = time.perf_counter()
    job = create_verify_job(studio, "batch_a", batch_size=50)
    result = run_job(studio, job["id"], batch_size=50)
    while result["status"] == "READY":
        result = resume_job(studio, job["id"], batch_size=50)
    elapsed = time.perf_counter() - started
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert result["status"] == "COMPLETED"
    assert result["verified_frames"] == 500
    assert peak < 128 * 1024 * 1024
    # tracemalloc adds substantial interpreter overhead, and Windows hosted
    # runners are slower than Ubuntu for this SQLite/file-I/O fixture.
    # These are CI regression ceilings, not production throughput targets.
    time_limit_seconds = 90 if os.name == "nt" else 30
    assert elapsed < time_limit_seconds


def test_retry_failed_cannot_mutate_while_another_process_owns_job(tmp_path):
    studio, _, _, manifest = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=25)
    with studio.db.connect() as con:
        con.execute(
            "UPDATE frame_ops_checkpoints SET status='FAILED' WHERE job_id=? AND frame_no=1",
            (job["id"],),
        )
        con.execute(
            "UPDATE frame_ops_jobs SET status='FAILED',failed_frames=1 WHERE id=?",
            (job["id"],),
        )

    context = multiprocessing.get_context("spawn")
    started = context.Event()
    process = context.Process(
        target=_crash_holding_job_lock,
        args=(str(studio.db.path), job["id"], started),
    )
    process.start()
    try:
        assert started.wait(10), "child runner did not acquire the job lock"
        with pytest.raises(FrameOpsError, match="already being processed"):
            retry_failed(studio, job["id"], frame_no=1)
        checkpoint = studio.db.one(
            "SELECT status FROM frame_ops_checkpoints WHERE job_id=? AND frame_no=1",
            (job["id"],),
        )
        assert checkpoint["status"] == "FAILED"
    finally:
        process.terminate()
        process.join(10)
        if process.is_alive():
            process.kill()
            process.join(5)

    result = retry_failed(studio, job["id"], frame_no=1)
    assert result["status"] == "COMPLETED"
    assert result["verified_frames"] == 2


def test_cancelled_job_cannot_be_revived_by_retry_failed(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    with studio.db.connect() as con:
        con.execute(
            "UPDATE frame_ops_checkpoints SET status='FAILED' WHERE job_id=? AND frame_no=1",
            (job["id"],),
        )
        con.execute(
            "UPDATE frame_ops_jobs SET status='CANCELLED',failed_frames=1 WHERE id=?",
            (job["id"],),
        )
    with pytest.raises(FrameOpsError, match="Cancelled jobs cannot be retried"):
        retry_failed(studio, job["id"], frame_no=1)
    checkpoint = studio.db.one(
        "SELECT status FROM frame_ops_checkpoints WHERE job_id=? AND frame_no=1",
        (job["id"],),
    )
    assert checkpoint["status"] == "FAILED"


def test_retry_does_not_mutate_failed_checkpoints_after_cancel_request(tmp_path):
    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a")
    with studio.db.connect() as con:
        con.execute(
            "UPDATE frame_ops_checkpoints SET status='FAILED' WHERE job_id=? AND frame_no=1",
            (job["id"],),
        )
        con.execute(
            "UPDATE frame_ops_jobs SET status='FAILED',failed_frames=1,cancel_requested=1 WHERE id=?",
            (job["id"],),
        )
    result = retry_failed(studio, job["id"], frame_no=1)
    assert result["status"] == "CANCELLED"
    assert result["checkpoints"][0]["status"] == "FAILED"


def test_cancel_between_runner_read_and_atomic_claim_is_finalized(tmp_path, monkeypatch):
    import studio.frameops as frameops

    studio, _, _, _ = setup_batch(tmp_path)
    job = create_verify_job(studio, "batch_a", batch_size=1)
    original_get_batch = frameops._get_batch
    injected = {"done": False}

    def cancel_before_claim(studio_arg, batch_id):
        batch = original_get_batch(studio_arg, batch_id)
        if not injected["done"]:
            injected["done"] = True
            cancel_job(studio_arg, job["id"])
        return batch

    monkeypatch.setattr(frameops, "_get_batch", cancel_before_claim)
    result = run_job(studio, job["id"], batch_size=1)
    assert injected["done"]
    assert result["status"] == "CANCELLED"
    assert result["verified_frames"] == 0
    assert all(item["status"] == "PENDING" for item in result["checkpoints"])


def test_windows_lock_file_contains_exactly_one_nul_byte(tmp_path):
    if os.name != "nt":
        pytest.skip("Windows-specific msvcrt lock-file assertion")
    import studio.frameops as frameops

    studio, _, _, _ = setup_batch(tmp_path)
    with frameops._job_lock(studio, "windows-lock-byte-test"):
        pass
    lock_files = list((studio.db.path.parent / ".frameops-locks").glob("*.lock"))
    assert len(lock_files) == 1
    assert lock_files[0].read_bytes() == b"\0"
