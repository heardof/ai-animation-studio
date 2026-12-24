import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from studio import task_engine
from studio.core import Studio
from studio.task_engine import (
    LEGACY_MIGRATION_BATCH, ProductionTaskEngine, TaskEngineError, _filesystem_type,
    storage_advisory,
)


def _studio(tmp_path):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("task-engine")
    return studio, project


def test_engine_creates_multiple_native_tasks_without_external_source_collision(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    first = engine.create(project["id"], "Storyboard", task_type="STORYBOARD")
    second = engine.create(project["id"], "Voice", task_type="VOICE")
    assert first["id"] != second["id"]
    assert len(engine.list(project["id"])) == 2


def test_legacy_studio_task_is_imported_with_same_id_and_fields(tmp_path):
    studio, project = _studio(tmp_path)
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    engine = ProductionTaskEngine(studio)
    current = engine.get(legacy["id"], include_events=True)
    assert current["id"] == legacy["id"]
    assert current["legacy_task_id"] == legacy["id"]
    assert current["task_type"] == "LEGACY_GENERAL"
    assert current["status"] == "READY"
    assert current["events"][0]["event_type"] == "LEGACY_TASK_IMPORTED"


def test_legacy_status_update_routes_through_engine_and_remains_compatible(tmp_path):
    studio, project = _studio(tmp_path)
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    updated = studio.update_task(legacy["id"], "RUNNING", "working")
    assert updated["status"] == "RUNNING"
    engine_task = ProductionTaskEngine(studio).get(legacy["id"])
    assert engine_task["status"] == "RUNNING"
    assert engine_task["deliverable"] == "working"


def test_engine_transition_mirrors_legacy_table(tmp_path):
    studio, project = _studio(tmp_path)
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    engine = ProductionTaskEngine(studio)
    engine.transition(legacy["id"], "RUNNING", actor="worker")
    assert studio.db.one("SELECT status FROM tasks WHERE id=?", (legacy["id"],))["status"] == "RUNNING"


def test_invalid_state_transition_is_rejected(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Storyboard")
    with pytest.raises(TaskEngineError, match="Invalid task transition"):
        engine.transition(task["id"], "COMPLETED")


def test_project_pause_blocks_claim_and_legacy_running_transition(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Storyboard")
    studio.set_project_status(project["id"], "PAUSED")
    with pytest.raises(PermissionError):
        engine.claim(task["id"], "worker-a")
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    with pytest.raises(PermissionError):
        studio.update_task(legacy["id"], "RUNNING")


def test_claim_increments_attempt_and_assigns_bounded_lease(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Storyboard", max_attempts=2)
    claimed = engine.claim(task["id"], "worker-a", lease_seconds=60)
    assert claimed["status"] == "RUNNING"
    assert claimed["attempt_count"] == 1
    assert claimed["lease_owner"] == "worker-a"
    assert datetime.fromisoformat(claimed["lease_expires_at"]) > datetime.now(timezone.utc)
    with pytest.raises(TaskEngineError, match="not available"):
        engine.claim(task["id"], "worker-b")


def test_claim_rejects_invalid_worker_and_lease(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Storyboard")
    with pytest.raises(TaskEngineError, match="worker_id"):
        engine.claim(task["id"], "")
    with pytest.raises(TaskEngineError, match="lease_seconds"):
        engine.claim(task["id"], "worker", lease_seconds=1)


def test_heartbeat_requires_current_lease_owner(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Storyboard")
    engine.claim(task["id"], "worker-a", lease_seconds=30)
    with pytest.raises(TaskEngineError, match="does not own"):
        engine.heartbeat(task["id"], "worker-b")
    updated = engine.heartbeat(task["id"], "worker-a", lease_seconds=120)
    assert updated["lease_owner"] == "worker-a"


def test_checkpoint_is_json_validated_and_worker_scoped(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    saved = engine.checkpoint(task["id"], "worker-a", 45.5, {"frame": 24, "sha256": "abc"})
    assert saved["progress"] == 45.5
    assert saved["checkpoint"] == {"frame": 24, "sha256": "abc"}
    with pytest.raises(TaskEngineError, match="does not own"):
        engine.checkpoint(task["id"], "worker-b", 50, {})
    with pytest.raises(TaskEngineError, match="progress"):
        engine.checkpoint(task["id"], "worker-a", float("nan"), {})


def test_checkpoint_rejects_non_json_values(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    with pytest.raises(TaskEngineError, match="JSON-compatible"):
        engine.checkpoint(task["id"], "worker-a", 10, {"bad": object()})


def test_failed_task_can_retry_until_attempt_budget_is_exhausted(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render", max_attempts=2)
    engine.claim(task["id"], "worker-a")
    engine.transition(task["id"], "FAILED", actor="worker-a", error="render process failed")
    ready = engine.retry(task["id"])
    assert ready["status"] == "READY"
    engine.claim(task["id"], "worker-b")
    engine.transition(task["id"], "FAILED", actor="worker-b", error="failed again")
    with pytest.raises(TaskEngineError, match="retry limit"):
        engine.retry(task["id"])


def test_running_task_cancellation_is_a_request_until_worker_acknowledges(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    requested = engine.cancel(task["id"])
    assert requested["status"] == "RUNNING"
    assert requested["cancel_requested"] == 1
    with pytest.raises(TaskEngineError, match="cancellation was requested"):
        engine.checkpoint(task["id"], "worker-a", 30, {"frame": 3})
    with pytest.raises(TaskEngineError, match="owning worker"):
        engine.acknowledge_cancel(task["id"], "worker-b")
    cancelled = engine.acknowledge_cancel(task["id"], "worker-a")
    assert cancelled["status"] == "CANCELLED"


def test_pending_task_can_be_cancelled_immediately(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    assert engine.cancel(task["id"])["status"] == "CANCELLED"


def test_expired_worker_lease_recovers_task_and_preserves_checkpoint(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render", max_attempts=2)
    engine.claim(task["id"], "worker-a", lease_seconds=30)
    engine.checkpoint(task["id"], "worker-a", 55, {"frame": 55})
    expired = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    with studio.db.connect() as con:
        con.execute("UPDATE production_tasks SET lease_expires_at=? WHERE id=?", (expired, task["id"]))
    recovered = engine.resume_expired(task["id"])
    assert recovered["status"] == "READY"
    assert recovered["progress"] == 55
    assert recovered["checkpoint"] == {"frame": 55}
    assert recovered["lease_owner"] == ""


def test_unexpired_lease_cannot_be_recovered(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a", lease_seconds=300)
    with pytest.raises(TaskEngineError, match="has not expired"):
        engine.resume_expired(task["id"])


def test_expired_lease_exhausting_attempt_budget_fails_task(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render", max_attempts=1)
    engine.claim(task["id"], "worker-a", lease_seconds=30)
    expired = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    with studio.db.connect() as con:
        con.execute("UPDATE production_tasks SET lease_expires_at=? WHERE id=?", (expired, task["id"]))
    failed = engine.resume_expired(task["id"])
    assert failed["status"] == "FAILED"
    assert "lease expired" in failed["last_error"]


def test_external_job_link_is_idempotent_and_status_sync_is_audited(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    first = engine.register_external(project["id"], "FRAMEOPS", "fop-1", "Verify frames")
    second = engine.register_external(project["id"], "FRAMEOPS", "fop-1", "Verify frames")
    assert first["id"] == second["id"]
    running = engine.sync_external_status("FRAMEOPS", "fop-1", "RUNNING")
    completed = engine.sync_external_status("FRAMEOPS", "fop-1", "COMPLETED")
    assert running["status"] == "RUNNING"
    assert completed["status"] == "COMPLETED"


def test_external_status_mirrors_domain_completion_without_fake_intermediate_states(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    engine.register_external(project["id"], "FRAMEOPS", "fop-2", "Verify frames")
    completed = engine.sync_external_status("FRAMEOPS", "fop-2", "COMPLETED")
    assert completed["status"] == "COMPLETED"
    with pytest.raises(TaskEngineError, match="Terminal external task"):
        engine.sync_external_status("FRAMEOPS", "fop-2", "RUNNING")


def test_external_link_rejects_missing_project(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    with pytest.raises(sqlite3.IntegrityError):
        engine.register_external("missing-project", "FRAMEOPS", "fop-3", "Verify frames")


def test_event_history_is_append_only(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with studio.db.connect() as con:
            con.execute("UPDATE production_task_events SET actor='tampered' WHERE task_id=?", (task["id"],))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with studio.db.connect() as con:
            con.execute("DELETE FROM production_task_events WHERE task_id=?", (task["id"],))


def test_legacy_migration_is_idempotent(tmp_path):
    studio, project = _studio(tmp_path)
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    engine = ProductionTaskEngine(studio)
    before = len(engine.get(legacy["id"], include_events=True)["events"])
    engine.sync_legacy_task(legacy["id"])
    after = len(engine.get(legacy["id"], include_events=True)["events"])
    assert before == after


def test_task_listing_filters_and_limits(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    engine.create(project["id"], "Storyboard", task_type="STORYBOARD", priority="HIGH")
    engine.create(project["id"], "Voice", task_type="VOICE", priority="NORMAL")
    assert len(engine.list(project["id"], task_type="VOICE")) == 1
    with pytest.raises(TaskEngineError, match="limit"):
        engine.list(project["id"], limit=0)


def test_task_listing_is_one_page_and_must_be_paged_past_the_default_limit(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    timestamp = datetime.now(timezone.utc).isoformat()
    with studio.db.connect() as con:
        con.executemany(
            """INSERT INTO production_tasks(id,project_id,task_type,title,status,created_at,updated_at)
            VALUES(?,?,'GENERAL',?,'READY',?,?)""",
            [("bulk-%03d" % index, project["id"], "Bulk %03d" % index, timestamp, timestamp)
             for index in range(200)],
        )
    newest = engine.create(project["id"], "Newest")["id"]
    assert len(engine.list(project["id"])) == 200
    assert [task["id"] for task in engine.list(project["id"], offset=200)] == [newest]
    with pytest.raises(TaskEngineError, match="offset"):
        engine.list(project["id"], offset=-1)


def test_task_listing_filters_by_lease_owner(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    first, second, third = (engine.create(project["id"], name)["id"] for name in ("a", "b", "c"))
    engine.claim(first, "worker-a")
    engine.claim(second, "worker-b")
    engine.claim(third, "worker-b")
    owned = engine.list(project["id"], status="RUNNING", lease_owner="worker-b")
    assert [task["id"] for task in owned] == [second, third]
    assert engine.list(project["id"], lease_owner="worker-c") == []


def test_task_input_and_parent_validation(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    parent = engine.create(project["id"], "Project")
    child = engine.create(project["id"], "Shot", parent_task_id=parent["id"])
    assert child["parent_task_id"] == parent["id"]
    with pytest.raises(TaskEngineError, match="JSON object"):
        engine.create(project["id"], "Invalid", inputs=["not", "object"])
    with pytest.raises(TaskEngineError, match="Parent task"):
        engine.create(project["id"], "Orphan", parent_task_id="missing")



def test_cli_exposes_unified_task_create_list_and_show(tmp_path, capsys):
    from studio.cli import main

    studio, project = _studio(tmp_path)
    assert main([
        "--root", str(tmp_path), "production-task-create", project["id"], "Storyboard",
        "--task-type", "STORYBOARD", "--max-attempts", "4",
        "--inputs", '{"scene_id":"scn-1"}',
    ]) == 0
    created = json.loads(capsys.readouterr().out)
    task_id = created["id"]
    assert created["task_type"] == "STORYBOARD"
    assert created["input"] == {"scene_id": "scn-1"}

    assert main(["--root", str(tmp_path), "production-task-list", "--project-id", project["id"]]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [item["id"] for item in listed] == [task_id]

    assert main(["--root", str(tmp_path), "production-task-show", task_id]) == 0
    shown = json.loads(capsys.readouterr().out)
    assert shown["events"][0]["event_type"] == "TASK_CREATED"


def test_cli_claim_checkpoint_and_cancel_follow_worker_boundary(tmp_path, capsys):
    from studio.cli import main

    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    assert main(["--root", str(tmp_path), "production-task-claim", task["id"], "worker-a"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "RUNNING"
    assert main([
        "--root", str(tmp_path), "production-task-checkpoint", task["id"], "worker-a", "20",
        "--data", '{"frame":20}',
    ]) == 0
    assert json.loads(capsys.readouterr().out)["progress"] == 20
    assert main(["--root", str(tmp_path), "production-task-cancel", task["id"]]) == 0
    assert json.loads(capsys.readouterr().out)["cancel_requested"] == 1


def test_cli_parser_accepts_task_engine_commands():
    from studio.cli import build_parser

    args = build_parser().parse_args([
        "production-task-claim", "ptk_1", "worker-a", "--lease-seconds", "120"
    ])
    assert args.command == "production-task-claim"
    assert args.lease_seconds == 120

    listed = build_parser().parse_args([
        "production-task-list", "--project-id", "prj_1", "--offset", "200", "--lease-owner", "worker-b"
    ])
    assert (listed.offset, listed.lease_owner) == (200, "worker-b")



def test_generic_task_cannot_enter_running_without_claim(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    with pytest.raises(TaskEngineError, match="must be claimed"):
        engine.transition(task["id"], "RUNNING")


def test_only_current_lease_owner_can_complete_generic_task(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    with pytest.raises(TaskEngineError, match="lease owner"):
        engine.transition(task["id"], "COMPLETED", actor="worker-b")
    completed = engine.transition(task["id"], "COMPLETED", actor="worker-a")
    assert completed["status"] == "COMPLETED"


def test_expired_lease_cannot_be_completed_by_old_worker(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    expired = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    with studio.db.connect() as con:
        con.execute("UPDATE production_tasks SET lease_expires_at=? WHERE id=?", (expired, task["id"]))
    with pytest.raises(TaskEngineError, match="lease expired"):
        engine.transition(task["id"], "COMPLETED", actor="worker-a")


def test_expired_lease_with_pending_cancel_recovers_as_cancelled(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    engine.cancel(task["id"])
    expired = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    with studio.db.connect() as con:
        con.execute("UPDATE production_tasks SET lease_expires_at=? WHERE id=?", (expired, task["id"]))
    recovered = engine.resume_expired(task["id"])
    assert recovered["status"] == "CANCELLED"
    assert recovered["cancel_requested"] == 1



def test_legacy_task_api_preserves_status_and_same_status_deliverable_updates(tmp_path):
    studio, project = _studio(tmp_path)
    legacy = studio.create_task(project["id"], "Write script", "writer", "Draft scene")
    reviewing = studio.update_task(legacy["id"], "REVIEWING", "first draft")
    assert reviewing["status"] == "REVIEWING"
    same = studio.update_task(legacy["id"], "REVIEWING", "revised draft")
    assert same["deliverable"] == "revised draft"
    assert ProductionTaskEngine(studio).get(legacy["id"])["deliverable"] == "revised draft"



def test_preexisting_legacy_rows_are_imported_on_engine_startup(tmp_path):
    studio, project = _studio(tmp_path)
    task_id = "legacy-before-upgrade"
    timestamp = datetime.now(timezone.utc).isoformat()
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO tasks
            (id,project_id,expert_id,title,role,objective,status,priority,input_json,deliverable,created_at,updated_at)
            VALUES(?,?,NULL,?,?,?,?,?,'{}','',?,?)""",
            (task_id, project["id"], "Legacy render", "artist", "Existing task",
             "READY", "NORMAL", timestamp, timestamp),
        )
    engine = ProductionTaskEngine(studio)
    assert engine.get(task_id)["legacy_task_id"] == task_id


def test_large_legacy_migration_commits_in_batches_and_resumes_after_interruption(tmp_path, monkeypatch):
    studio, project = _studio(tmp_path)
    total = LEGACY_MIGRATION_BATCH * 2 + 7
    timestamp = datetime.now(timezone.utc).isoformat()
    with studio.db.connect() as con:
        con.executemany(
            """INSERT INTO tasks
            (id,project_id,expert_id,title,role,objective,status,priority,input_json,deliverable,created_at,updated_at)
            VALUES(?,?,NULL,?,?,?,?,?,'{}','',?,?)""",
            [("legacy-batch-%04d" % index, project["id"], "Legacy %d" % index, "artist", "Objective",
              "READY", "NORMAL", timestamp, timestamp) for index in range(total)],
        )
    real_sync = ProductionTaskEngine._sync_legacy_row
    synced = []

    def crashing_sync(self, con, legacy):
        real_sync(self, con, legacy)
        synced.append(legacy["id"])
        if len(synced) == LEGACY_MIGRATION_BATCH + 100:
            raise RuntimeError("simulated crash in the middle of a batch")

    monkeypatch.setattr(ProductionTaskEngine, "_sync_legacy_row", crashing_sync)
    with pytest.raises(RuntimeError, match="simulated crash"):
        ProductionTaskEngine(studio)
    committed = studio.db.one("SELECT COUNT(*) AS n FROM production_tasks")["n"]
    assert committed == LEGACY_MIGRATION_BATCH
    assert not studio.db.one("SELECT value FROM production_task_meta WHERE key='legacy_tasks_migrated'")
    monkeypatch.setattr(ProductionTaskEngine, "_sync_legacy_row", real_sync)

    engine = ProductionTaskEngine(studio)
    assert studio.db.one("SELECT COUNT(*) AS n FROM production_tasks")["n"] == total
    assert studio.db.one(
        "SELECT COUNT(*) AS n FROM production_task_events WHERE event_type='LEGACY_TASK_IMPORTED'"
    )["n"] == total
    assert studio.db.one("SELECT value FROM production_task_meta WHERE key='legacy_tasks_migrated'")

    real_connect = studio.db.connect
    opened = []

    @contextmanager
    def counting_connect():
        with real_connect() as con:
            opened.append(con)
            yield con

    monkeypatch.setattr(studio.db, "connect", counting_connect)
    migrated = engine.sync_all_legacy_tasks()
    # one connection reads the legacy rows; every batch shares one more connection
    assert len(migrated) == total and len(opened) == 2
    assert [task["id"] for task in migrated] == sorted(task["id"] for task in migrated)


def test_local_database_reports_guaranteed_leases(tmp_path):
    advisory = storage_advisory(tmp_path / "data" / "studio.sqlite3")
    assert advisory["network_filesystem"] is False
    assert advisory["multi_process_leases_guaranteed"] is True
    assert advisory["path"] == str((tmp_path / "data" / "studio.sqlite3").resolve())


def test_linux_mount_table_resolves_the_longest_mount_for_a_database_path():
    mounts = "/dev/sda2 / ext4 rw 0 0\nnas:/studio /mnt/nas nfs4 rw 0 0\n/dev/sdb1 /mnt/nas/local ext4 rw 0 0\n"
    assert _filesystem_type("/home/artist/studio.db", mounts) == "ext4"
    assert _filesystem_type("/mnt/nas/project/studio.db", mounts) == "nfs4"
    assert _filesystem_type("/mnt/nas/local/studio.db", mounts) == "ext4"
    assert _filesystem_type("studio.db", mounts) == "local"


def test_network_or_shared_database_volume_is_warned_about_once_without_blocking(tmp_path, monkeypatch):
    studio, project = _studio(tmp_path)
    monkeypatch.setattr(task_engine, "_volume_is_remote", lambda path: True)
    engine = ProductionTaskEngine(studio)
    assert engine.storage["network_filesystem"] is True
    assert engine.storage["multi_process_leases_guaranteed"] is False
    task = engine.create(project["id"], "Still works on a share")
    engine.claim(task["id"], "worker-a")
    engine.transition(task["id"], "COMPLETED", actor="worker-a")
    ProductionTaskEngine(studio)
    warnings = studio.db.rows(
        "SELECT entity_id,details_json FROM events WHERE action='network_storage_warning'")
    assert len(warnings) == 1
    assert json.loads(warnings[0]["details_json"]) == engine.storage
    assert json.loads(studio.db.one(
        "SELECT value FROM production_task_meta WHERE key='network_storage_warning'")["value"]
    ) == engine.storage


def test_remote_volume_probe_failure_is_reported_as_unknown_not_as_a_crash(tmp_path, monkeypatch):
    def broken_probe(path):
        raise OSError("volume probe unavailable")

    monkeypatch.setattr(task_engine, "_volume_is_remote", broken_probe)
    advisory = storage_advisory(tmp_path / "studio.sqlite3")
    assert advisory["filesystem"] == "unknown"
    assert advisory["network_filesystem"] is False


def test_waiting_approval_task_must_return_to_ready_before_worker_claim(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.transition(task["id"], "BLOCKED")
    engine.transition(task["id"], "READY")
    engine.claim(task["id"], "worker-a")
    engine.transition(task["id"], "WAITING_APPROVAL", actor="worker-a")
    with pytest.raises(TaskEngineError, match="must be claimed"):
        engine.transition(task["id"], "RUNNING", actor="worker-a")


def test_running_task_cannot_ignore_a_pending_cancel_request(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    engine.cancel(task["id"])
    with pytest.raises(TaskEngineError, match="must acknowledge CANCELLED"):
        engine.transition(task["id"], "COMPLETED", actor="worker-a")



def test_default_worker_lease_is_thirty_minutes(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Long render")
    claimed = engine.claim(task["id"], "worker-a")
    remaining = datetime.fromisoformat(claimed["lease_expires_at"]) - datetime.now(timezone.utc)
    assert remaining.total_seconds() >= 1798


def test_expired_worker_cannot_renew_or_checkpoint_lease(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    engine.claim(task["id"], "worker-a")
    expired = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    with studio.db.connect() as con:
        con.execute("UPDATE production_tasks SET lease_expires_at=? WHERE id=?", (expired, task["id"]))
    with pytest.raises(TaskEngineError, match="active task lease"):
        engine.heartbeat(task["id"], "worker-a")
    with pytest.raises(TaskEngineError, match="active task lease"):
        engine.checkpoint(task["id"], "worker-a", 20, {"frame": 20})



def test_frameops_job_status_is_mirrored_into_canonical_task(tmp_path):
    from studio.frameops import _ensure_schema, get_job

    studio, project = _studio(tmp_path)
    _ensure_schema(studio)
    timestamp = datetime.now(timezone.utc).isoformat()
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO frame_ops_jobs
            (id,batch_id,project_id,shot_id,status,total_frames,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            ("fop-test", "batch-test", project["id"], "shot-test", "READY", 3, timestamp, timestamp),
        )
    assert get_job(studio, "fop-test")["status"] == "READY"
    engine = ProductionTaskEngine(studio)
    linked = engine.get(engine.studio.db.one(
        "SELECT id FROM production_tasks WHERE source_type='FRAMEOPS' AND source_id='fop-test'"
    )["id"])
    assert linked["task_type"] == "FRAMEOPS"
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='RUNNING' WHERE id='fop-test'")
    get_job(studio, "fop-test")
    assert engine.get(linked["id"])["status"] == "RUNNING"
    with studio.db.connect() as con:
        con.execute("UPDATE frame_ops_jobs SET status='PAUSED' WHERE id='fop-test'")
    get_job(studio, "fop-test")
    assert engine.get(linked["id"])["status"] == "RETRY_WAIT"


def test_inbetween_job_status_is_mirrored_into_canonical_task(tmp_path):
    from studio.inbetween import _snapshot

    studio, project = _studio(tmp_path)
    shot = studio.create_shot(project["id"], "In-between adapter test", 1, frame_start=1, frame_end=3)
    timestamp = datetime.now(timezone.utc).isoformat()
    with studio.db.connect() as con:
        con.execute(
            """INSERT INTO inbetween_jobs
            (id,project_id,shot_id,start_frame,end_frame,source_start_path,source_start_sha256,
             source_end_path,source_end_sha256,output_dir,prompt,status,total_frames,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("ibj-test", project["id"], shot["id"], 1, 3, "start.png", "a"*64,
             "end.png", "b"*64, "out", "move", "READY", 1, timestamp, timestamp),
        )
        con.execute(
            """INSERT INTO inbetween_job_frames
            (job_id,frame_no,status,created_at,updated_at) VALUES(?,?,?,?,?)""",
            ("ibj-test", 2, "PENDING", timestamp, timestamp),
        )
    _snapshot(studio, "ibj-test")
    engine = ProductionTaskEngine(studio)
    task_id = studio.db.one(
        "SELECT id FROM production_tasks WHERE source_type='INBETWEEN' AND source_id='ibj-test'"
    )["id"]
    assert engine.get(task_id)["task_type"] == "INBETWEEN"
    with studio.db.connect() as con:
        con.execute("UPDATE inbetween_jobs SET status='PARTIAL' WHERE id='ibj-test'")
    _snapshot(studio, "ibj-test")
    assert engine.get(task_id)["status"] == "RETRY_WAIT"
    with studio.db.connect() as con:
        con.execute("UPDATE inbetween_jobs SET status='REVIEW_REQUIRED' WHERE id='ibj-test'")
    _snapshot(studio, "ibj-test")
    assert engine.get(task_id)["status"] == "REVIEWING"
    with studio.db.connect() as con:
        con.execute("UPDATE inbetween_jobs SET status='APPROVED' WHERE id='ibj-test'")
    _snapshot(studio, "ibj-test")
    assert engine.get(task_id)["status"] == "COMPLETED"



def test_claim_next_uses_priority_order_and_skips_exhausted_tasks(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    low = engine.create(project["id"], "Low", priority="LOW")
    high = engine.create(project["id"], "High", priority="HIGH")
    critical = engine.create(project["id"], "Critical", priority="CRITICAL", max_attempts=1)
    engine.claim(critical["id"], "first-worker")
    engine.transition(critical["id"], "FAILED", actor="first-worker")
    claimed = engine.claim_next(project["id"], "scheduler")
    assert claimed["id"] == high["id"]
    assert engine.claim_next(project["id"], "scheduler-2")["id"] == low["id"]
    assert engine.claim_next(project["id"], "scheduler-3") is None


def test_claim_next_respects_project_pause(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    engine.create(project["id"], "Queued")
    studio.set_project_status(project["id"], "PAUSED")
    with pytest.raises(PermissionError):
        engine.claim_next(project["id"], "worker")


def test_cli_claim_next_finish_and_ack_cancel(tmp_path, capsys):
    from studio.cli import main

    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    task = engine.create(project["id"], "Render")
    assert main(["--root", str(tmp_path), "production-task-claim-next", project["id"], "worker-a"]) == 0
    claimed = json.loads(capsys.readouterr().out)
    assert claimed["id"] == task["id"]
    assert main([
        "--root", str(tmp_path), "production-task-finish", task["id"], "worker-a", "COMPLETED",
        "--deliverable", "renders/shot-01.mp4",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "COMPLETED"

    second = engine.create(project["id"], "Cancelable")
    engine.claim(second["id"], "worker-b")
    engine.cancel(second["id"])
    assert main(["--root", str(tmp_path), "production-task-ack-cancel", second["id"], "worker-b"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "CANCELLED"



def test_external_domain_jobs_cannot_be_claimed_or_mutated_by_generic_scheduler(tmp_path):
    studio, project = _studio(tmp_path)
    engine = ProductionTaskEngine(studio)
    external = engine.register_external(project["id"], "FRAMEOPS", "fop-owned", "FrameOps")
    with pytest.raises(TaskEngineError, match="domain runner"):
        engine.claim(external["id"], "generic-worker")
    assert engine.claim_next(project["id"], "generic-worker") is None
    with pytest.raises(TaskEngineError, match="domain adapter"):
        engine.transition(external["id"], "RUNNING")
    with pytest.raises(TaskEngineError, match="cancelled by their domain runner"):
        engine.cancel(external["id"])
