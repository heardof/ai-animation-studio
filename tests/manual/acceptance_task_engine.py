"""Real-workstation acceptance for the unified Production Task Engine.

This harness is not collected by pytest. It spawns real OS processes and waits
on wall-clock lease expiry, so it stays outside the CI unit suite. Run it on a
representative workstation to record the evidence V2-1735 needs beyond CI:

    python tests/manual/acceptance_task_engine.py --work-dir <empty-dir> \
        [--workers 8] [--tasks 240] [--lease-tasks 24] [--legacy-tasks 5000]

Phases:
  1. concurrent priority claiming across worker processes
  2. lease ownership: a non-owner process cannot mutate running tasks; owners can
  3. wall-clock lease expiry, stale-worker fencing and concurrent recovery
  4. one-time upgrade migration of a large legacy ``tasks`` table

The exit status is nonzero when any check fails. The harness touches no network
service, installed software or file outside ``--work-dir``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from studio.core import Studio  # noqa: E402
from studio.task_engine import ProductionTaskEngine, TaskEngineError  # noqa: E402

PRIORITIES = ["CRITICAL", "HIGH", "NORMAL", "LOW"]
LEGACY_STATUSES = [
    "READY", "RUNNING", "WAITING_APPROVAL", "REVIEWING", "REVISION_REQUIRED",
    "COMPLETED", "BLOCKED", "FAILED", "CANCELLED", "PENDING",
]


def _locked(exc):
    text = str(exc).lower()
    return isinstance(exc, sqlite3.OperationalError) and ("locked" in text or "busy" in text)


def _retry(call, stats, attempts=600):
    """Retry SQLite lock contention only; lifecycle errors propagate unchanged."""
    for _ in range(attempts):
        try:
            return call()
        except sqlite3.OperationalError as exc:
            if not _locked(exc):
                raise
            stats["lock_waits"] += 1
            time.sleep(0.01)
    raise RuntimeError("SQLite stayed locked for the whole retry budget")


def _engine(root):
    studio = Studio(root)
    return studio, ProductionTaskEngine(studio)


def _fingerprint(studio, project_id):
    return studio.db.rows(
        """SELECT id,status,lease_owner,lease_expires_at,progress,checkpoint_json,deliverable,
                  attempt_count,cancel_requested,last_error
           FROM production_tasks WHERE project_id=? ORDER BY id""",
        (project_id,),
    )


# --- worker-process entry points -------------------------------------------------


def worker_claim(a):
    studio, engine = _engine(a.root)
    stats = {"lock_waits": 0}
    claimed = []
    while True:
        try:
            task = _retry(lambda: engine.claim_next(a.project, a.worker_id, a.lease_seconds), stats)
        except TaskEngineError as exc:
            if "claimed concurrently" not in str(exc):
                raise
            stats["claim_races"] = stats.get("claim_races", 0) + 1
            continue
        if task is None:
            break
        claimed.append(task["id"])
        if a.hold_progress >= 0:
            _retry(lambda: engine.checkpoint(task["id"], a.worker_id, a.hold_progress, {"frames_done": 2}), stats)
    return {"claimed": claimed, **stats}


def _running(engine, project_id, worker_id=None):
    """Visit every running task: the listing API returns one page, so keep paging."""
    tasks, offset = [], 0
    while True:
        page = engine.list(project_id, status="RUNNING", lease_owner=worker_id, limit=1000, offset=offset)
        tasks.extend(page)
        if len(page) < 1000:
            return tasks
        offset += len(page)


def worker_work(a):
    studio, engine = _engine(a.root)
    stats = {"lock_waits": 0}
    mine = _running(engine, a.project, a.worker_id)
    for task in mine:
        task_id = task["id"]
        _retry(lambda: engine.heartbeat(task_id, a.worker_id), stats)
        for step, progress in enumerate((25, 50, 75, 100), 1):
            _retry(lambda: engine.checkpoint(task_id, a.worker_id, progress, {"frames_done": step}), stats)
        _retry(lambda: engine.transition(task_id, "COMPLETED", actor=a.worker_id,
                                         deliverable=task_id + ".done"), stats)
    return {"completed": [t["id"] for t in mine], **stats}


def worker_rogue(a):
    studio, engine = _engine(a.root)
    before = _fingerprint(studio, a.project)
    violations, attempts = [], 0
    for task in _running(engine, a.project):
        task_id = task["id"]
        calls = {
            "heartbeat": lambda: engine.heartbeat(task_id, a.worker_id),
            "checkpoint": lambda: engine.checkpoint(task_id, a.worker_id, 99, {"rogue": True}),
            "claim": lambda: engine.claim(task_id, a.worker_id),
            "complete": lambda: engine.transition(task_id, "COMPLETED", actor=a.worker_id, deliverable="rogue"),
            "fail": lambda: engine.transition(task_id, "FAILED", actor=a.worker_id, error="rogue"),
            "cancel": lambda: engine.transition(task_id, "CANCELLED", actor=a.worker_id),
            "ack_cancel": lambda: engine.acknowledge_cancel(task_id, a.worker_id),
            "retry": lambda: engine.retry(task_id, actor=a.worker_id),
        }
        for name, call in calls.items():
            attempts += 1
            try:
                call()
            except (TaskEngineError, PermissionError):
                continue
            violations.append({"task": task_id, "call": name})
    return {"violations": violations, "attempts": attempts,
            "unchanged": before == _fingerprint(studio, a.project)}


def worker_stale(a):
    studio, engine = _engine(a.root)
    mine = _running(engine, a.project, a.worker_id)
    accepted = []
    for task in mine:
        task_id = task["id"]
        for name, call in (("heartbeat", lambda: engine.heartbeat(task_id, a.worker_id)),
                           ("checkpoint", lambda: engine.checkpoint(task_id, a.worker_id, 41, {}))):
            try:
                call()
                accepted.append({"task": task_id, "call": name})
            except TaskEngineError:
                continue
    return {"stale_tasks": len(mine), "accepted": accepted}


def worker_recover(a):
    studio, engine = _engine(a.root)
    order = list(a.task_ids)
    random.Random(a.worker_id).shuffle(order)
    recovered, contended, errors = [], 0, []
    for task_id in order:
        for _ in range(10):
            try:
                engine.resume_expired(task_id, actor=a.worker_id)
                recovered.append(task_id)
                break
            except TaskEngineError as exc:
                message = str(exc)
                if "changed concurrently" in message:
                    contended += 1
                    continue
                if "Only a leased RUNNING task" in message or "has not expired" in message:
                    break
                errors.append({"task": task_id, "error": message})
                break
    return {"recovered": recovered, "contended": contended, "errors": errors}


WORKERS = {
    "claim": worker_claim,
    "work": worker_work,
    "rogue": worker_rogue,
    "stale": worker_stale,
    "recover": worker_recover,
}


def _run_worker(a):
    try:
        result = {"ok": True, **WORKERS[a.worker](a)}
    except Exception as exc:  # reported to the parent through the result file
        result = {"ok": False, "error": type(exc).__name__ + ": " + str(exc),
                  "traceback": traceback.format_exc()[-4000:]}
    Path(a.out).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return 0 if result["ok"] else 1


# --- parent-side helpers ---------------------------------------------------------


class Checks:
    def __init__(self):
        self.items = []
        self.failed = False

    def check(self, name, condition, detail=""):
        ok = bool(condition)
        self.failed = self.failed or not ok
        self.items.append({"check": name, "ok": ok, "detail": detail})
        print(("PASS  " if ok else "FAIL  ") + name + (" — " + str(detail) if detail else ""))
        return ok


def _spawn(mode, root, project_id, worker_id, out_dir, extra=()):
    out = out_dir / (mode + "-" + worker_id + ".json")
    command = [sys.executable, str(Path(__file__).resolve()), "--worker", mode,
               "--root", str(root), "--project", project_id, "--worker-id", worker_id,
               "--out", str(out), *extra]
    log = open(out.with_suffix(".err").with_name(out.stem + ".stderr.log"), "w", encoding="utf-8")
    proc = subprocess.Popen(command, cwd=str(REPO_ROOT), stdout=log, stderr=log, shell=False)
    return proc, out, log


def _wait(spawned, timeout=900):
    results = []
    for proc, out, log in spawned:
        proc.wait(timeout=timeout)
        log.close()
        if out.exists():
            data = json.loads(out.read_text(encoding="utf-8"))
        else:
            data = {"ok": False, "error": "worker produced no result file"}
        if proc.returncode != 0:
            data["ok"] = False
            data.setdefault("error", "worker exit status " + str(proc.returncode))
        results.append(data)
    return results


def _worker_ok(checks, label, results):
    failed = [r for r in results if not r.get("ok")]
    checks.check(label + ": every worker process exited cleanly", not failed, failed[:3])
    return not failed


def _event_rows(studio, event_type, project_id):
    return studio.db.rows(
        """SELECT e.id AS event_id,e.task_id FROM production_task_events e
           JOIN production_tasks t ON t.id=e.task_id
           WHERE e.event_type=? AND t.project_id=? AND t.source_type='' ORDER BY e.id""",
        (event_type, project_id),
    )


def _tasks(studio, project_id):
    return studio.db.rows(
        "SELECT * FROM production_tasks WHERE project_id=? AND source_type='' ORDER BY id",
        (project_id,),
    )


def _legacy_digest(studio):
    rows = studio.db.rows("SELECT * FROM tasks ORDER BY id")
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode("utf-8")).hexdigest()


# --- phases ----------------------------------------------------------------------


def phase_concurrent_claim(args, checks, report, root, project_id, workers, out_dir):
    """Phase 1: W processes race claim_next over a mixed-priority queue."""
    studio = Studio(root)
    engine = ProductionTaskEngine(studio)
    order = [PRIORITIES[(i * 7 + i // 4) % 4] for i in range(args.tasks)]
    for index, priority in enumerate(order):
        engine.create(project_id, "Concurrent task %03d" % index, task_type="ACCEPTANCE", priority=priority)
    spawned = [_spawn("claim", root, project_id, "worker-%d" % i, out_dir,
                      ("--lease-seconds", "1800", "--hold-progress", "-1")) for i in range(workers)]
    started = time.perf_counter()
    results = _wait(spawned)
    elapsed = time.perf_counter() - started
    _worker_ok(checks, "claim", results)

    claims = [task_id for result in results for task_id in result.get("claimed", [])]
    tasks = _tasks(studio, project_id)
    expected = {task["id"] for task in tasks}
    checks.check("claim: every task claimed exactly once across processes",
                 len(claims) == len(expected) == args.tasks and set(claims) == expected,
                 {"claims": len(claims), "tasks": args.tasks})
    owners = {"worker-%d" % index: set(result.get("claimed", [])) for index, result in enumerate(results)}
    checks.check("claim: persisted lease owner is the process that recorded the claim",
                 all(task["lease_owner"] in owners and task["id"] in owners[task["lease_owner"]] for task in tasks))
    checks.check("claim: claimed tasks are RUNNING with attempt_count=1 and a lease",
                 all(task["status"] == "RUNNING" and task["attempt_count"] == 1 and task["lease_expires_at"]
                     for task in tasks))
    claimed_events = _event_rows(studio, "TASK_CLAIMED", project_id)
    checks.check("claim: exactly one TASK_CLAIMED audit event per task",
                 len(claimed_events) == args.tasks and len({row["task_id"] for row in claimed_events}) == args.tasks)
    rank = {priority: index for index, priority in enumerate(PRIORITIES)}
    by_id = {task["id"]: task for task in tasks}
    ranks = [rank[by_id[row["task_id"]]["priority"]] for row in claimed_events]
    checks.check("claim: serialized claim order never takes a lower priority before a higher one",
                 ranks == sorted(ranks))
    waits = sum(result.get("lock_waits", 0) for result in results)
    races = sum(result.get("claim_races", 0) for result in results)
    checks.check("claim: no lock wait exceeded the busy timeout", all("error" not in r for r in results))
    report["phase_1_concurrent_claim"] = {
        "workers": workers, "tasks": args.tasks, "elapsed_seconds": round(elapsed, 3),
        "claims_per_second": round(len(claims) / elapsed, 1) if elapsed else None,
        "sqlite_lock_waits_retried": waits, "claim_races_retried": races,
    }


def phase_lease_ownership(args, checks, report, root, project_id, workers, out_dir):
    """Phase 2: a rogue process attacks every running task; real owners then finish."""
    studio = Studio(root)
    rogue, out, log = _spawn("rogue", root, project_id, "rogue-process", out_dir)
    (rogue_result,) = _wait([(rogue, out, log)])
    _worker_ok(checks, "lease", [rogue_result])
    checks.check("lease: non-owner process cannot heartbeat/checkpoint/claim/finish/cancel/retry running tasks",
                 not rogue_result.get("violations"), rogue_result.get("violations", [])[:5])
    checks.check("lease: rejected non-owner attempts changed nothing", rogue_result.get("unchanged") is True)

    before = {row["id"]: row for row in _fingerprint(studio, project_id)}
    spawned = [_spawn("work", root, project_id, "worker-%d" % i, out_dir) for i in range(workers)]
    results = _wait(spawned)
    _worker_ok(checks, "work", results)
    tasks = _tasks(studio, project_id)
    checks.check("lease: owners completed every task with a deliverable",
                 all(task["status"] == "COMPLETED" and task["deliverable"].endswith(".done")
                     for task in tasks), {"completed": sum(t["status"] == "COMPLETED" for t in tasks)})
    checks.check("lease: owner checkpoints reached progress 100 and the lease was released",
                 all(task["progress"] == 100 and task["checkpoint_json"] and task["lease_owner"] == ""
                     and task["lease_expires_at"] == "" for task in tasks))
    checkpoint_events = _event_rows(studio, "CHECKPOINT_SAVED", project_id)
    checks.check("lease: audit holds one checkpoint event per owner checkpoint",
                 len(checkpoint_events) == sum(len(r.get("completed", [])) for r in results) * 4,
                 {"events": len(checkpoint_events)})
    attempts = {row["id"]: row["attempt_count"] for row in _fingerprint(studio, project_id)}
    checks.check("lease: completing never consumed a second attempt",
                 all(attempts[task_id] == row["attempt_count"] == 1 for task_id, row in before.items()))
    report["phase_2_lease_ownership"] = {
        "rogue_attempts": rogue_result.get("attempts"), "violations": len(rogue_result.get("violations", [])),
        "completed": sum(t["status"] == "COMPLETED" for t in tasks),
        "sqlite_lock_waits_retried": sum(r.get("lock_waits", 0) for r in results),
    }


def phase_lease_expiry(args, checks, report, root, project_id, workers, out_dir):
    """Phase 3: workers crash with 10-second leases; stale workers are fenced; recoverers race."""
    studio = Studio(root)
    engine = ProductionTaskEngine(studio)
    lease_ids = [engine.create(project_id, "Lease expiry %02d" % i, task_type="ACCEPTANCE")["id"]
                 for i in range(args.lease_tasks)]
    spawned = [_spawn("claim", root, project_id, "crashed-%d" % i, out_dir,
                      ("--lease-seconds", "10", "--hold-progress", "40")) for i in range(workers)]
    crashed = _wait(spawned)
    _worker_ok(checks, "expiry", crashed)
    held = [row for row in _tasks(studio, project_id) if row["id"] in lease_ids]
    checks.check("expiry: all short-lease tasks are RUNNING with a checkpoint at progress 40",
                 len(held) == args.lease_tasks and all(row["status"] == "RUNNING" and row["progress"] == 40
                                                      for row in held))
    latest = max(datetime.fromisoformat(row["lease_expires_at"]) for row in held)
    time.sleep(max(0.0, (latest - datetime.now(timezone.utc)).total_seconds()) + 1.5)

    spawned = [_spawn("stale", root, project_id, "crashed-%d" % i, out_dir) for i in range(workers)]
    stale = _wait(spawned)
    _worker_ok(checks, "stale", stale)
    checks.check("expiry: workers whose lease expired cannot heartbeat or checkpoint",
                 not any(result.get("accepted") for result in stale),
                 [r["accepted"] for r in stale if r.get("accepted")][:3])

    spawned = [_spawn("recover", root, project_id, "recover-%d" % i, out_dir,
                      ("--task-ids", json.dumps(lease_ids))) for i in range(workers)]
    started = time.perf_counter()
    recovered = _wait(spawned)
    elapsed = time.perf_counter() - started
    _worker_ok(checks, "recover", recovered)
    checks.check("expiry: concurrent recoverers raised no unexpected errors",
                 not any(result.get("errors") for result in recovered))
    recovered_ids = [task_id for result in recovered for task_id in result.get("recovered", [])]
    checks.check("expiry: exactly one recoverer recovered each expired task",
                 len(recovered_ids) == args.lease_tasks and set(recovered_ids) == set(lease_ids))
    tasks = {row["id"]: row for row in _tasks(studio, project_id) if row["id"] in lease_ids}
    checks.check("expiry: recovered tasks are READY, lease released, checkpoint and attempt retained",
                 all(row["status"] == "READY" and row["lease_owner"] == "" and row["progress"] == 40
                     and '"frames_done": 2' in row["checkpoint_json"] and row["attempt_count"] == 1
                     for row in tasks.values()))
    events = _event_rows(studio, "EXPIRED_LEASE_RECOVERED", project_id)
    checks.check("expiry: exactly one EXPIRED_LEASE_RECOVERED event per task",
                 len(events) == args.lease_tasks and len({row["task_id"] for row in events}) == args.lease_tasks)

    spawned = [_spawn("claim", root, project_id, "requeue-%d" % i, out_dir,
                      ("--lease-seconds", "1800", "--hold-progress", "-1")) for i in range(workers)]
    requeued = _wait(spawned)
    _worker_ok(checks, "requeue", requeued)
    tasks = {row["id"]: row for row in _tasks(studio, project_id) if row["id"] in lease_ids}
    checks.check("expiry: recovered tasks are re-claimable with a second attempt and no lost checkpoint",
                 all(row["status"] == "RUNNING" and row["attempt_count"] == 2 and row["progress"] == 40
                     and row["lease_owner"].startswith("requeue-") for row in tasks.values()))
    spawned = [_spawn("work", root, project_id, "requeue-%d" % i, out_dir) for i in range(workers)]
    _worker_ok(checks, "requeue-work", _wait(spawned))
    tasks = {row["id"]: row for row in _tasks(studio, project_id) if row["id"] in lease_ids}
    checks.check("expiry: re-claimed tasks complete on the second attempt",
                 all(row["status"] == "COMPLETED" and row["attempt_count"] == 2 for row in tasks.values()))
    report["phase_3_lease_expiry"] = {
        "workers": workers, "lease_tasks": args.lease_tasks, "lease_seconds": 10,
        "recover_seconds": round(elapsed, 3),
        "recover_contentions": sum(r.get("contended", 0) for r in recovered),
        "stale_attempts_accepted": sum(len(r.get("accepted", [])) for r in stale),
    }


def phase_legacy_migration(args, checks, report, work):
    """Phase 4: a pre-upgrade database with a large legacy tasks table is opened once."""
    legacy_root = work / "legacy-studio"
    studio = Studio(legacy_root)
    studio.initialize()
    project = studio.create_project("legacy-upgrade")
    timestamp = datetime.now(timezone.utc).isoformat()
    rows = [("legacy-%06d" % index, project["id"], "Legacy task %d" % index, "artist", "Objective %d" % index,
             LEGACY_STATUSES[index % len(LEGACY_STATUSES)], PRIORITIES[index % 4], timestamp, timestamp)
            for index in range(args.legacy_tasks)]
    with studio.db.connect() as con:
        con.executemany(
            """INSERT INTO tasks
            (id,project_id,expert_id,title,role,objective,status,priority,input_json,deliverable,created_at,updated_at)
            VALUES(?,?,NULL,?,?,?,?,?,'{}','',?,?)""", rows)
    checks.check("legacy: pre-upgrade database has no unified task tables", not studio.db.one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='production_tasks'"))
    digest = _legacy_digest(studio)

    started = time.perf_counter()
    ProductionTaskEngine(Studio(legacy_root))
    first = time.perf_counter() - started
    studio = Studio(legacy_root)
    imported = studio.db.one("SELECT COUNT(*) AS n FROM production_tasks WHERE legacy_task_id IS NOT NULL")["n"]
    events = studio.db.one(
        "SELECT COUNT(*) AS n FROM production_task_events WHERE event_type='LEGACY_TASK_IMPORTED'")["n"]
    checks.check("legacy: every legacy row imported once with one audit event",
                 imported == events == args.legacy_tasks, {"imported": imported, "events": events})
    mismatches = studio.db.one(
        """SELECT COUNT(*) AS n FROM tasks t JOIN production_tasks p ON p.legacy_task_id=t.id
           WHERE t.status<>p.status OR t.title<>p.title OR t.priority<>p.priority""")["n"]
    checks.check("legacy: status, title and priority preserved for every row", mismatches == 0, mismatches)
    checks.check("legacy: original tasks table is byte-for-byte unchanged", _legacy_digest(studio) == digest)
    checks.check("legacy: one-time migration flag recorded", bool(studio.db.one(
        "SELECT value FROM production_task_meta WHERE key='legacy_tasks_migrated'")))

    started = time.perf_counter()
    ProductionTaskEngine(Studio(legacy_root))
    second = time.perf_counter() - started
    again = studio.db.one(
        "SELECT COUNT(*) AS n FROM production_task_events WHERE event_type='LEGACY_TASK_IMPORTED'")["n"]
    checks.check("legacy: reopening never re-imports or duplicates audit events", again == args.legacy_tasks)

    ready = studio.db.one(
        "SELECT t.id AS id FROM tasks t JOIN production_tasks p ON p.legacy_task_id=t.id "
        "WHERE t.status='READY' AND p.status='READY' ORDER BY t.id LIMIT 1")["id"]
    updated = Studio(legacy_root).update_task(ready, "RUNNING", "draft-after-upgrade")
    mirrored = studio.db.one("SELECT status,deliverable FROM production_tasks WHERE legacy_task_id=?", (ready,))
    checks.check("legacy: Studio.update_task still works after upgrade and mirrors the unified table",
                 updated["status"] == "RUNNING" and updated["deliverable"] == "draft-after-upgrade"
                 and mirrored == {"status": "RUNNING", "deliverable": "draft-after-upgrade"})
    created = Studio(legacy_root).create_task(project["id"], "Created after upgrade", "writer", "objective")
    checks.check("legacy: Studio.create_task writes both tables after upgrade", bool(studio.db.one(
        "SELECT id FROM production_tasks WHERE legacy_task_id=?", (created["id"],))))
    report["phase_4_legacy_migration"] = {
        "legacy_tasks": args.legacy_tasks, "first_open_seconds": round(first, 3),
        "tasks_per_second": round(args.legacy_tasks / first, 1) if first else None,
        "reopen_seconds": round(second, 3), "reopen_speedup": round(first / second, 1) if second else None,
    }


def run(args):
    work = Path(args.work_dir or tempfile.mkdtemp(prefix="aianim-task-engine-acceptance-")).resolve()
    work.mkdir(parents=True, exist_ok=True)
    out_dir = work / "workers"
    out_dir.mkdir(parents=True, exist_ok=True)
    root = work / "studio"
    studio = Studio(root)
    studio.initialize()
    project = studio.create_project("task-engine-acceptance")
    engine = ProductionTaskEngine(studio)
    workers = max(2, min(args.workers, os.cpu_count() or 2))
    checks = Checks()
    report = {"schema_version": "1.0", "harness": "acceptance_task_engine", "work_dir": str(work),
              "platform": platform.platform(), "python": sys.version.split()[0],
              "sqlite": sqlite3.sqlite_version, "cpu_count": os.cpu_count(), "worker_processes": workers,
              "database_storage": engine.storage}
    checks.check("storage: this run only counts on a local volume with guaranteed lease locks",
                 engine.storage["multi_process_leases_guaranteed"] is True, engine.storage)

    phase_concurrent_claim(args, checks, report, root, project["id"], workers, out_dir)
    phase_lease_ownership(args, checks, report, root, project["id"], workers, out_dir)
    phase_lease_expiry(args, checks, report, root, project["id"], workers, out_dir)
    phase_legacy_migration(args, checks, report, work)

    report["checks"] = checks.items
    report["failed_checks"] = [item["check"] for item in checks.items if not item["ok"]]
    report["status"] = "FAILED" if checks.failed else "PASSED"
    (work / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "checks"}, ensure_ascii=False, indent=2))
    print("report:", work / "report.json")
    if args.cleanup:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if checks.failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--work-dir", default="")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--tasks", type=int, default=240)
    parser.add_argument("--lease-tasks", type=int, default=24)
    parser.add_argument("--legacy-tasks", type=int, default=5000)
    parser.add_argument("--cleanup", action="store_true", help="delete --work-dir contents afterwards")
    # internal worker-process arguments
    parser.add_argument("--worker", default="")
    parser.add_argument("--root", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--worker-id", default="")
    parser.add_argument("--out", default="")
    parser.add_argument("--lease-seconds", type=int, default=1800)
    parser.add_argument("--hold-progress", type=int, default=-1)
    parser.add_argument("--task-ids", default="[]")
    args = parser.parse_args()
    if args.worker:
        args.task_ids = json.loads(args.task_ids)
        return _run_worker(args)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
