"""Unified Production Task Engine with additive legacy compatibility.

The engine owns generic task lifecycle, leases, retries, cancellation,
checkpoints and audit history. Domain-specific frame/checkpoint tables remain
authoritative for their detailed work until their adapters are migrated.
"""
from __future__ import annotations

import json
import math
import uuid
from datetime import datetime, timedelta, timezone

from .util import now, log_event

TASK_STATUSES = {
    "PENDING", "READY", "QUEUED", "RUNNING", "WAITING_APPROVAL",
    "REVIEWING", "REVISION_REQUIRED", "RETRY_WAIT", "BLOCKED",
    "COMPLETED", "FAILED", "CANCELLED",
}
TERMINAL_STATUSES = {"COMPLETED", "CANCELLED"}
TRANSITIONS = {
    "PENDING": {"READY", "QUEUED", "BLOCKED", "CANCELLED"},
    "READY": {"QUEUED", "RUNNING", "BLOCKED", "CANCELLED"},
    "QUEUED": {"RUNNING", "BLOCKED", "CANCELLED"},
    "RUNNING": {"WAITING_APPROVAL", "REVIEWING", "REVISION_REQUIRED",
                "RETRY_WAIT", "COMPLETED", "FAILED", "BLOCKED", "CANCELLED"},
    "WAITING_APPROVAL": {"READY", "RUNNING", "REVISION_REQUIRED", "BLOCKED", "CANCELLED"},
    "REVIEWING": {"COMPLETED", "REVISION_REQUIRED", "BLOCKED", "CANCELLED"},
    "REVISION_REQUIRED": {"READY", "QUEUED", "CANCELLED", "BLOCKED"},
    "RETRY_WAIT": {"READY", "QUEUED", "FAILED", "CANCELLED"},
    "BLOCKED": {"READY", "CANCELLED"},
    "FAILED": {"READY", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


class TaskEngineError(ValueError):
    """Invalid task request or lifecycle transition."""


def _timestamp():
    return datetime.now(timezone.utc).isoformat()


def _json_object(value, label):
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise TaskEngineError(label + " must be a JSON object")
    try:
        json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise TaskEngineError(label + " must contain JSON-compatible values") from exc
    return value


def _ensure_schema(studio):
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS production_tasks (
          id TEXT PRIMARY KEY,
          project_id TEXT NOT NULL REFERENCES projects(id),
          task_type TEXT NOT NULL DEFAULT 'GENERAL',
          title TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT '',
          objective TEXT NOT NULL DEFAULT '',
          status TEXT NOT NULL,
          priority TEXT NOT NULL DEFAULT 'NORMAL',
          input_json TEXT NOT NULL DEFAULT '{}',
          deliverable TEXT NOT NULL DEFAULT '',
          attempt_count INTEGER NOT NULL DEFAULT 0,
          max_attempts INTEGER NOT NULL DEFAULT 3,
          progress REAL NOT NULL DEFAULT 0,
          checkpoint_json TEXT NOT NULL DEFAULT '{}',
          cancel_requested INTEGER NOT NULL DEFAULT 0,
          lease_owner TEXT NOT NULL DEFAULT '',
          lease_expires_at TEXT NOT NULL DEFAULT '',
          last_error TEXT NOT NULL DEFAULT '',
          parent_task_id TEXT REFERENCES production_tasks(id),
          legacy_task_id TEXT UNIQUE,
          source_type TEXT NOT NULL DEFAULT '',
          source_id TEXT NOT NULL DEFAULT '',
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          started_at TEXT NOT NULL DEFAULT '',
          completed_at TEXT NOT NULL DEFAULT ''
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_production_tasks_external_source
          ON production_tasks(source_type,source_id)
          WHERE source_type!='' AND source_id!='';
        CREATE INDEX IF NOT EXISTS idx_production_tasks_queue
          ON production_tasks(project_id,status,priority,created_at);
        CREATE INDEX IF NOT EXISTS idx_production_tasks_lease
          ON production_tasks(status,lease_expires_at);
        CREATE TABLE IF NOT EXISTS production_task_meta (
          key TEXT PRIMARY KEY,
          value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS production_task_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          task_id TEXT NOT NULL REFERENCES production_tasks(id),
          event_type TEXT NOT NULL,
          from_status TEXT NOT NULL DEFAULT '',
          to_status TEXT NOT NULL DEFAULT '',
          actor TEXT NOT NULL DEFAULT 'system',
          details_json TEXT NOT NULL DEFAULT '{}',
          created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_production_task_events_task
          ON production_task_events(task_id,id);
        CREATE TRIGGER IF NOT EXISTS production_task_events_no_update
          BEFORE UPDATE ON production_task_events
          BEGIN SELECT RAISE(ABORT, 'production task event history is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS production_task_events_no_delete
          BEFORE DELETE ON production_task_events
          BEGIN SELECT RAISE(ABORT, 'production task event history is append-only'); END;
        """)


def _event(con, task_id, event_type, from_status="", to_status="", actor="system", details=None):
    con.execute(
        """INSERT INTO production_task_events
        (task_id,event_type,from_status,to_status,actor,details_json,created_at)
        VALUES(?,?,?,?,?,?,?)""",
        (task_id, event_type, from_status, to_status, actor,
         json.dumps(details or {}, ensure_ascii=False, sort_keys=True), _timestamp()),
    )


class ProductionTaskEngine:
    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)
        # One-time, idempotent import; the legacy Studio API syncs new/updated
        # rows explicitly, avoiding a full-table scan on every job snapshot.
        migrated = self.studio.db.one(
            "SELECT value FROM production_task_meta WHERE key='legacy_tasks_migrated'"
        )
        if not migrated:
            self.sync_all_legacy_tasks()
            with self.studio.db.connect() as con:
                con.execute(
                    "INSERT OR IGNORE INTO production_task_meta(key,value) VALUES('legacy_tasks_migrated',?)",
                    (_timestamp(),),
                )

    def sync_legacy_task(self, legacy_task_id):
        """Import or refresh one row from the original Studio.tasks API."""
        legacy = self.studio.db.one("SELECT * FROM tasks WHERE id=?", (legacy_task_id,))
        if not legacy:
            raise TaskEngineError("Legacy task not found")
        timestamp = legacy["updated_at"] or _timestamp()
        with self.studio.db.connect() as con:
            current = con.execute(
                "SELECT * FROM production_tasks WHERE legacy_task_id=?", (legacy_task_id,)
            ).fetchone()
            if current is None:
                con.execute(
                    """INSERT INTO production_tasks
                    (id,project_id,task_type,title,role,objective,status,priority,input_json,
                     deliverable,legacy_task_id,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (legacy["id"], legacy["project_id"], "LEGACY_GENERAL",
                     legacy["title"], legacy["role"], legacy["objective"], legacy["status"],
                     legacy["priority"], legacy["input_json"], legacy["deliverable"],
                     legacy["id"], legacy["created_at"], timestamp),
                )
                _event(con, legacy["id"], "LEGACY_TASK_IMPORTED", "", legacy["status"],
                       "migration", {"legacy_task_id": legacy["id"]})
            elif timestamp > current["updated_at"]:
                previous = current["status"]
                con.execute(
                    """UPDATE production_tasks
                    SET title=?,role=?,objective=?,status=?,priority=?,input_json=?,deliverable=?,updated_at=?
                    WHERE legacy_task_id=?""",
                    (legacy["title"], legacy["role"], legacy["objective"], legacy["status"],
                     legacy["priority"], legacy["input_json"], legacy["deliverable"],
                     timestamp, legacy_task_id),
                )
                if previous != legacy["status"]:
                    _event(con, legacy["id"], "LEGACY_STATUS_SYNCED", previous,
                           legacy["status"], "legacy_adapter", {})
        return self.get(legacy_task_id)

    def sync_all_legacy_tasks(self, project_id=None):
        sql = "SELECT id FROM tasks"
        params = ()
        if project_id is not None:
            sql += " WHERE project_id=?"
            params = (project_id,)
        sql += " ORDER BY created_at,id"
        return [self.sync_legacy_task(row["id"]) for row in self.studio.db.rows(sql, params)]

    def create(self, project_id, title, task_type="GENERAL", role="", objective="",
               priority="NORMAL", inputs=None, max_attempts=3, parent_task_id=None):
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise TaskEngineError("Project not found")
        if not isinstance(title, str) or not title.strip():
            raise TaskEngineError("title is required")
        if not isinstance(task_type, str) or not task_type.strip():
            raise TaskEngineError("task_type is required")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 20:
            raise TaskEngineError("max_attempts must be between 1 and 20")
        if parent_task_id and not self.studio.db.one(
            "SELECT id FROM production_tasks WHERE id=? AND project_id=?",
            (parent_task_id, project_id),
        ):
            raise TaskEngineError("Parent task must exist in the same project")
        payload = _json_object(inputs, "inputs")
        task_id = "ptk_" + uuid.uuid4().hex[:16]
        timestamp = _timestamp()
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO production_tasks
                (id,project_id,task_type,title,role,objective,status,priority,input_json,
                 max_attempts,parent_task_id,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (task_id, project_id, task_type.strip().upper(), title.strip(),
                 role or "", objective or "", "READY", priority or "NORMAL",
                 json.dumps(payload, ensure_ascii=False, sort_keys=True),
                 max_attempts, parent_task_id, timestamp, timestamp),
            )
            _event(con, task_id, "TASK_CREATED", "", "READY", "user",
                   {"task_type": task_type.strip().upper(), "max_attempts": max_attempts})
        log_event(self.studio.db, "TASK_ENGINE", "user", "production_task_created",
                  "production_task", task_id, {"task_type": task_type.strip().upper()})
        return self.get(task_id)

    def get(self, task_id, include_events=False):
        row = self.studio.db.one("SELECT * FROM production_tasks WHERE id=?", (task_id,))
        if not row:
            row = self.studio.db.one(
                "SELECT * FROM production_tasks WHERE legacy_task_id=?", (task_id,)
            )
        if not row:
            raise TaskEngineError("Production task not found: " + str(task_id))
        row["input"] = json.loads(row.pop("input_json") or "{}")
        row["checkpoint"] = json.loads(row.pop("checkpoint_json") or "{}")
        if include_events:
            row["events"] = self.studio.db.rows(
                "SELECT * FROM production_task_events WHERE task_id=? ORDER BY id",
                (row["id"],),
            )
            for event in row["events"]:
                event["details"] = json.loads(event.pop("details_json") or "{}")
        return row

    def list(self, project_id=None, status=None, task_type=None, limit=200):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise TaskEngineError("limit must be between 1 and 1000")
        clauses, params = [], []
        if project_id is not None:
            clauses.append("project_id=?"); params.append(project_id)
        if status is not None:
            if status not in TASK_STATUSES:
                raise TaskEngineError("Invalid task status")
            clauses.append("status=?"); params.append(status)
        if task_type is not None:
            clauses.append("task_type=?"); params.append(task_type.upper())
        sql = "SELECT id FROM production_tasks"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY CASE priority WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1 WHEN 'NORMAL' THEN 2 ELSE 3 END,created_at,id LIMIT ?"
        params.append(limit)
        return [self.get(row["id"]) for row in self.studio.db.rows(sql, tuple(params))]

    def transition(self, task_id, status, actor="system", deliverable=None, error=None):
        if status not in TASK_STATUSES:
            raise TaskEngineError("Invalid task status")
        current = self.get(task_id)
        if current["source_type"]:
            raise TaskEngineError("Specialized external job state is owned by its domain adapter")
        old_status = current["status"]
        if status == old_status:
            project = self.studio.db.one("SELECT status FROM projects WHERE id=?", (current["project_id"],))
            if status in {"RUNNING", "COMPLETED"} and project and project["status"] in {
                "PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"
            }:
                raise PermissionError("Project is paused/under user control; resume or release control first")
            if status == "RUNNING" and not current["legacy_task_id"] and not current["source_type"]:
                if actor != current["lease_owner"] or current["cancel_requested"]:
                    raise TaskEngineError("Only the active lease owner may update a running task")
                if current["lease_expires_at"] and datetime.fromisoformat(current["lease_expires_at"]) <= datetime.now(timezone.utc):
                    raise TaskEngineError("Worker lease expired; recover the task before updating it")
            if deliverable is not None:
                timestamp = _timestamp()
                with self.studio.db.connect() as con:
                    con.execute("UPDATE production_tasks SET deliverable=?,updated_at=? WHERE id=?",
                                (str(deliverable), timestamp, current["id"]))
                    if current["legacy_task_id"]:
                        con.execute("UPDATE tasks SET deliverable=?,updated_at=? WHERE id=?",
                                    (str(deliverable), timestamp, current["legacy_task_id"]))
                    _event(con, current["id"], "DELIVERABLE_UPDATED", old_status, old_status,
                           actor, {"deliverable": str(deliverable)})
            return self.get(current["id"])
        legacy_compat = bool(current["legacy_task_id"])
        if status == "RUNNING" and not legacy_compat and not current["source_type"]:
            raise TaskEngineError("Generic production tasks must be claimed with a worker lease before RUNNING")
        if old_status == "RUNNING" and not current["legacy_task_id"] and not current["source_type"]:
            if actor != current["lease_owner"]:
                raise TaskEngineError("Only the current lease owner may finish or transition a running task")
            if status != "CANCELLED" and current["lease_expires_at"]:
                expires = datetime.fromisoformat(current["lease_expires_at"])
                if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
                    raise TaskEngineError("Worker lease expired; recover the task before changing its state")
        if status not in TRANSITIONS.get(old_status, set()) and not legacy_compat:
            raise TaskEngineError("Invalid task transition: {} -> {}".format(old_status, status))
        project = self.studio.db.one("SELECT status FROM projects WHERE id=?", (current["project_id"],))
        if status in {"RUNNING", "COMPLETED"} and project and project["status"] in {
            "PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"
        }:
            raise PermissionError("Project is paused/under user control; resume or release control first")
        timestamp = _timestamp()
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM production_tasks WHERE id=?", (current["id"],)).fetchone()
            if not row or row["status"] != old_status:
                raise TaskEngineError("Task changed concurrently; reload and retry")
            if row["cancel_requested"] and status != "CANCELLED":
                raise TaskEngineError("Cancellation was requested; worker must acknowledge CANCELLED at a safe boundary")
            fields = ["status=?", "updated_at=?"]
            values = [status, timestamp]
            if deliverable is not None:
                fields.append("deliverable=?"); values.append(str(deliverable))
            if error is not None:
                fields.append("last_error=?"); values.append(str(error)[:4000])
            if status == "RUNNING" and not row["started_at"]:
                fields.append("started_at=?"); values.append(timestamp)
            if status == "COMPLETED":
                fields.append("completed_at=?"); values.append(timestamp)
            if status in {"READY", "QUEUED", "FAILED", "CANCELLED", "COMPLETED"}:
                fields.extend(["lease_owner=''", "lease_expires_at=''"])
            values.append(current["id"])
            con.execute("UPDATE production_tasks SET " + ",".join(fields) + " WHERE id=?", tuple(values))
            if row["legacy_task_id"]:
                con.execute(
                    "UPDATE tasks SET status=?,deliverable=COALESCE(?,deliverable),updated_at=? WHERE id=?",
                    (status, deliverable, timestamp, row["legacy_task_id"]),
                )
            _event(con, current["id"], "STATUS_CHANGED", old_status, status, actor,
                   {"error": str(error)[:1000] if error else ""})
        log_event(self.studio.db, "TASK_ENGINE", actor, "production_task_status_changed",
                  "production_task", current["id"], {"from": old_status, "to": status})
        return self.get(current["id"])

    def claim(self, task_id, worker_id, lease_seconds=1800):
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise TaskEngineError("worker_id is required")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 86400:
            raise TaskEngineError("lease_seconds must be between 10 and 86400")
        current = self.get(task_id)
        if current["source_type"]:
            raise TaskEngineError("Specialized external jobs are claimed by their domain runner")
        project = self.studio.db.one("SELECT status FROM projects WHERE id=?", (current["project_id"],))
        if project and project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}:
            raise PermissionError("Project is paused/under user control")
        now_dt = datetime.now(timezone.utc)
        expires = (now_dt + timedelta(seconds=lease_seconds)).isoformat()
        timestamp = now_dt.isoformat()
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM production_tasks WHERE id=?", (current["id"],)).fetchone()
            if not row or row["status"] not in {"READY", "QUEUED"}:
                raise TaskEngineError("Task is not available to claim")
            if row["attempt_count"] >= row["max_attempts"]:
                raise TaskEngineError("Task retry limit reached; explicit policy change is required")
            result = con.execute(
                """UPDATE production_tasks SET status='RUNNING',attempt_count=attempt_count+1,
                lease_owner=?,lease_expires_at=?,cancel_requested=0,
                started_at=CASE WHEN started_at='' THEN ? ELSE started_at END,updated_at=?
                WHERE id=? AND status IN ('READY','QUEUED')""",
                (worker_id.strip(), expires, timestamp, timestamp, current["id"]),
            )
            if result.rowcount != 1:
                raise TaskEngineError("Task was claimed concurrently")
            if row["legacy_task_id"]:
                con.execute("UPDATE tasks SET status='RUNNING',updated_at=? WHERE id=?",
                            (timestamp, row["legacy_task_id"]))
            _event(con, current["id"], "TASK_CLAIMED", row["status"], "RUNNING",
                   worker_id.strip(), {"lease_expires_at": expires, "attempt": row["attempt_count"] + 1})
        return self.get(current["id"])

    def claim_next(self, project_id, worker_id, lease_seconds=1800):
        """Atomically claim the highest-priority eligible task in one project."""
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise TaskEngineError("worker_id is required")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 86400:
            raise TaskEngineError("lease_seconds must be between 10 and 86400")
        project = self.studio.db.one("SELECT status FROM projects WHERE id=?", (project_id,))
        if not project:
            raise TaskEngineError("Project not found")
        if project["status"] in {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}:
            raise PermissionError("Project is paused/under user control")
        now_dt = datetime.now(timezone.utc)
        timestamp = now_dt.isoformat()
        expires = (now_dt + timedelta(seconds=lease_seconds)).isoformat()
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute(
                """SELECT * FROM production_tasks
                WHERE project_id=? AND source_type='' AND status IN ('READY','QUEUED')
                  AND attempt_count < max_attempts
                ORDER BY CASE priority WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1
                         WHEN 'NORMAL' THEN 2 ELSE 3 END,created_at,id
                LIMIT 1""",
                (project_id,),
            ).fetchone()
            if row is None:
                return None
            result = con.execute(
                """UPDATE production_tasks SET status='RUNNING',
                attempt_count=attempt_count+1,lease_owner=?,lease_expires_at=?,
                cancel_requested=0,
                started_at=CASE WHEN started_at='' THEN ? ELSE started_at END,
                updated_at=? WHERE id=? AND status IN ('READY','QUEUED')
                AND attempt_count < max_attempts""",
                (worker_id.strip(), expires, timestamp, timestamp, row["id"]),
            )
            if result.rowcount != 1:
                raise TaskEngineError("Task was claimed concurrently; retry claim_next")
            _event(con, row["id"], "TASK_CLAIMED", row["status"], "RUNNING",
                   worker_id.strip(), {"lease_expires_at": expires,
                                       "attempt": row["attempt_count"] + 1,
                                       "claim_mode": "priority_queue"})
        return self.get(row["id"])

    def heartbeat(self, task_id, worker_id, lease_seconds=1800):
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 86400:
            raise TaskEngineError("lease_seconds must be between 10 and 86400")
        current = self.get(task_id)
        now_dt = datetime.now(timezone.utc)
        timestamp = now_dt.isoformat()
        expires = (now_dt + timedelta(seconds=lease_seconds)).isoformat()
        with self.studio.db.connect() as con:
            result = con.execute(
                """UPDATE production_tasks SET lease_expires_at=?,updated_at=?
                WHERE id=? AND status='RUNNING' AND lease_owner=? AND cancel_requested=0
                  AND lease_expires_at>?""",
                (expires, timestamp, current["id"], worker_id, timestamp),
            )
            if result.rowcount != 1:
                raise TaskEngineError("Worker does not own an active task lease")
            _event(con, current["id"], "LEASE_HEARTBEAT", "RUNNING", "RUNNING",
                   worker_id, {"lease_expires_at": expires})
        return self.get(current["id"])

    def checkpoint(self, task_id, worker_id, progress, data=None):
        if isinstance(progress, bool) or not isinstance(progress, (int, float)) or not math.isfinite(float(progress)) or not 0 <= progress <= 100:
            raise TaskEngineError("progress must be between 0 and 100")
        payload = _json_object(data, "checkpoint")
        current = self.get(task_id)
        timestamp = _timestamp()
        encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            result = con.execute(
                """UPDATE production_tasks SET progress=?,checkpoint_json=?,updated_at=?
                WHERE id=? AND status='RUNNING' AND lease_owner=? AND cancel_requested=0
                  AND lease_expires_at>?""",
                (float(progress), encoded, timestamp, current["id"], worker_id, timestamp),
            )
            if result.rowcount != 1:
                raise TaskEngineError("Worker does not own an active task lease or cancellation was requested")
            _event(con, current["id"], "CHECKPOINT_SAVED", "RUNNING", "RUNNING",
                   worker_id, {"progress": float(progress), "checkpoint": payload})
        return self.get(current["id"])

    def retry(self, task_id, actor="user"):
        current = self.get(task_id)
        if current["source_type"]:
            raise TaskEngineError("Specialized external jobs are retried by their domain runner")
        if current["status"] not in {"FAILED", "RETRY_WAIT", "BLOCKED"}:
            raise TaskEngineError("Only failed, retry-waiting or unblocked tasks can be retried")
        if current["attempt_count"] >= current["max_attempts"]:
            raise TaskEngineError("Task retry limit reached; explicit policy change is required")
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute(
                """UPDATE production_tasks SET status='READY',cancel_requested=0,
                lease_owner='',lease_expires_at='',last_error='',updated_at=? WHERE id=?""",
                (_timestamp(), current["id"]),
            )
            if current["legacy_task_id"]:
                con.execute("UPDATE tasks SET status='READY',updated_at=? WHERE id=?",
                            (_timestamp(), current["legacy_task_id"]))
            _event(con, current["id"], "TASK_RETRY_QUEUED", current["status"], "READY", actor,
                   {"attempt_count": current["attempt_count"], "max_attempts": current["max_attempts"]})
        return self.get(current["id"])

    def cancel(self, task_id, actor="user"):
        current = self.get(task_id)
        if current["source_type"]:
            raise TaskEngineError("Specialized external jobs are cancelled by their domain runner")
        if current["status"] in TERMINAL_STATUSES:
            return current
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if current["status"] == "RUNNING":
                con.execute(
                    "UPDATE production_tasks SET cancel_requested=1,updated_at=? WHERE id=? AND status='RUNNING'",
                    (_timestamp(), current["id"]),
                )
                _event(con, current["id"], "CANCEL_REQUESTED", "RUNNING", "RUNNING", actor, {})
            else:
                con.execute(
                    "UPDATE production_tasks SET status='CANCELLED',cancel_requested=1,updated_at=? WHERE id=?",
                    (_timestamp(), current["id"]),
                )
                if current["legacy_task_id"]:
                    con.execute("UPDATE tasks SET status='CANCELLED',updated_at=? WHERE id=?",
                                (_timestamp(), current["legacy_task_id"]))
                _event(con, current["id"], "TASK_CANCELLED", current["status"], "CANCELLED", actor, {})
        return self.get(current["id"])

    def acknowledge_cancel(self, task_id, worker_id):
        current = self.get(task_id)
        if current["status"] != "RUNNING" or not current["cancel_requested"] or current["lease_owner"] != worker_id:
            raise TaskEngineError("Only the owning worker can acknowledge a cancellation request")
        return self.transition(task_id, "CANCELLED", actor=worker_id)

    def resume_expired(self, task_id, actor="user"):
        current = self.get(task_id)
        if current["status"] != "RUNNING" or not current["lease_expires_at"]:
            raise TaskEngineError("Only a leased RUNNING task can be recovered")
        expires = datetime.fromisoformat(current["lease_expires_at"])
        if expires.tzinfo is None:
            raise TaskEngineError("Task lease timestamp is missing timezone information")
        if expires > datetime.now(timezone.utc):
            raise TaskEngineError("Task lease has not expired")
        if current["cancel_requested"]:
            with self.studio.db.connect() as con:
                con.execute(
                    """UPDATE production_tasks SET status='CANCELLED',lease_owner='',
                    lease_expires_at='',updated_at=? WHERE id=? AND status='RUNNING'
                    AND lease_expires_at=?""",
                    (_timestamp(), current["id"], current["lease_expires_at"]),
                )
                if con.execute("SELECT changes()").fetchone()[0] != 1:
                    raise TaskEngineError("Task lease changed concurrently; reload and retry")
                _event(con, current["id"], "EXPIRED_LEASE_CANCELLED", "RUNNING", "CANCELLED",
                       actor, {"cancel_requested": True})
            return self.get(current["id"])
        if current["attempt_count"] >= current["max_attempts"]:
            with self.studio.db.connect() as con:
                con.execute(
                    """UPDATE production_tasks SET status='FAILED',lease_owner='',
                    lease_expires_at='',last_error=?,updated_at=?
                    WHERE id=? AND status='RUNNING' AND lease_expires_at=?""",
                    ("Worker lease expired after retry limit", _timestamp(),
                     current["id"], current["lease_expires_at"]),
                )
                if con.execute("SELECT changes()").fetchone()[0] != 1:
                    raise TaskEngineError("Task lease changed concurrently; reload and retry")
                _event(con, current["id"], "EXPIRED_LEASE_FAILED", "RUNNING", "FAILED",
                       actor, {"attempt_count": current["attempt_count"]})
            return self.get(current["id"])
        with self.studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            result = con.execute(
                """UPDATE production_tasks SET status='READY',lease_owner='',lease_expires_at='',
                cancel_requested=0,last_error='Worker lease expired; resumable checkpoint retained',
                updated_at=? WHERE id=? AND status='RUNNING' AND lease_expires_at=?""",
                (_timestamp(), current["id"], current["lease_expires_at"]),
            )
            if result.rowcount != 1:
                raise TaskEngineError("Task lease changed concurrently")
            _event(con, current["id"], "EXPIRED_LEASE_RECOVERED", "RUNNING", "READY", actor,
                   {"progress": current["progress"], "checkpoint_retained": True})
        return self.get(current["id"])

    def register_external(self, project_id, source_type, source_id, title, status="READY",
                          task_type="EXTERNAL", priority="NORMAL", metadata=None):
        """Link a specialized legacy job without replacing its domain checkpoint tables."""
        if not isinstance(source_type, str) or not source_type.strip() or not isinstance(source_id, str) or not source_id.strip():
            raise TaskEngineError("source_type and source_id are required")
        if status not in TASK_STATUSES:
            raise TaskEngineError("Invalid external task status")
        payload = _json_object(metadata, "metadata")
        timestamp = _timestamp()
        with self.studio.db.connect() as con:
            existing = con.execute(
                "SELECT id FROM production_tasks WHERE source_type=? AND source_id=?",
                (source_type.strip().upper(), source_id),
            ).fetchone()
            if existing:
                return self.get(existing["id"])
            task_id = "ptk_" + uuid.uuid4().hex[:16]
            con.execute(
                """INSERT INTO production_tasks
                (id,project_id,task_type,title,status,priority,input_json,source_type,source_id,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (task_id, project_id, task_type.upper(), title, status, priority,
                 json.dumps(payload, ensure_ascii=False, sort_keys=True),
                 source_type.strip().upper(), source_id, timestamp, timestamp),
            )
            _event(con, task_id, "EXTERNAL_TASK_LINKED", "", status, "migration",
                   {"source_type": source_type.upper(), "source_id": source_id})
        return self.get(task_id)

    def sync_external_status(self, source_type, source_id, status, actor="legacy_adapter", metadata=None):
        if status not in TASK_STATUSES:
            raise TaskEngineError("Invalid external task status")
        row = self.studio.db.one(
            "SELECT id,status FROM production_tasks WHERE source_type=? AND source_id=?",
            (source_type.upper(), source_id),
        )
        if not row:
            raise TaskEngineError("External task link not found")
        if row["status"] == status:
            return self.get(row["id"])
        if row["status"] in TERMINAL_STATUSES:
            raise TaskEngineError("Terminal external task cannot be reopened")
        with self.studio.db.connect() as con:
            con.execute(
                "UPDATE production_tasks SET status=?,updated_at=? WHERE id=?",
                (status, _timestamp(), row["id"]),
            )
            _event(con, row["id"], "EXTERNAL_STATUS_SYNCED", row["status"], status,
                   actor, _json_object(metadata, "metadata"))
        return self.get(row["id"])
