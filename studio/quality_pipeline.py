"""Unified three-tier Quality Pipeline (V2-1737).

Classifies every finding into TECHNICAL, VISUAL, or ARTISTIC tiers with append-only
decision/recheck history and additive legacy adapters over ``defects`` and
``quality_review_findings``.
"""
from __future__ import annotations

import json
import uuid

from .util import now

TIERS = {"TECHNICAL", "VISUAL", "ARTISTIC"}
SEVERITIES = {"INFO", "WARNING", "MAJOR", "CRITICAL"}
STATUSES = {"OPEN", "ACCEPTED", "REJECTED", "RESOLVED", "RECHECK_PASSED", "RECHECK_FAILED", "WAIVED"}
BLOCKING_STATUSES = {"OPEN", "ACCEPTED", "RECHECK_FAILED"}
BLOCKING_SEVERITIES = {"CRITICAL", "MAJOR"}


class QualityPipelineError(ValueError):
    """Invalid quality pipeline request or transition."""


def _json_obj(value, label: str) -> str:
    if value is None:
        return "{}"
    if not isinstance(value, dict):
        raise QualityPipelineError(f"{label} must be a JSON object")
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _infer_tier(category: str) -> str:
    cat = str(category or "").upper()
    if any(k in cat for k in ("STORY", "PACING", "EMOTION", "ACTING", "ART", "STYLE", "DIALOGUE", "VOICE_TONE", "PERFORMANCE")):
        return "ARTISTIC"
    if any(k in cat for k in ("FLICKER", "COLOR", "POSE", "BLUR", "BLANK", "DRIFT", "DUPLICATE", "ABRUPT", "COMPOSITION", "CONTINUITY", "CHARACTER", "VISUAL")):
        return "VISUAL"
    return "TECHNICAL"


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS quality_findings (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            shot_id TEXT,
            frame_start INTEGER,
            frame_end INTEGER,
            tier TEXT NOT NULL CHECK(tier IN ('TECHNICAL','VISUAL','ARTISTIC')),
            category TEXT NOT NULL,
            severity TEXT NOT NULL CHECK(severity IN ('INFO','WARNING','MAJOR','CRITICAL')),
            detector TEXT NOT NULL DEFAULT 'manual',
            subjective INTEGER NOT NULL DEFAULT 0,
            description TEXT NOT NULL,
            evidence_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'OPEN',
            reviewer TEXT NOT NULL DEFAULT '',
            review_note TEXT NOT NULL DEFAULT '',
            legacy_table TEXT NOT NULL DEFAULT '',
            legacy_id TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS uq_quality_findings_legacy
            ON quality_findings(legacy_table, legacy_id) WHERE legacy_table != '' AND legacy_id != '';
        CREATE INDEX IF NOT EXISTS idx_quality_findings_project_tier
            ON quality_findings(project_id, tier, status);
        CREATE TABLE IF NOT EXISTS quality_finding_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            finding_id TEXT NOT NULL REFERENCES quality_findings(id),
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS quality_finding_events_no_update
            BEFORE UPDATE ON quality_finding_events
            BEGIN SELECT RAISE(ABORT, 'quality finding events are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS quality_finding_events_no_delete
            BEFORE DELETE ON quality_finding_events
            BEGIN SELECT RAISE(ABORT, 'quality finding events are append-only'); END;
        """)


def _hydrate(row) -> dict:
    item = dict(row)
    item["evidence"] = json.loads(item.pop("evidence_json") or "{}")
    item["subjective"] = bool(item["subjective"])
    return item


class QualityPipeline:
    """Unified TECHNICAL / VISUAL / ARTISTIC finding, decision, and recheck pipeline."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def create_finding(
        self,
        project_id: str,
        tier: str,
        category: str,
        severity: str,
        description: str,
        *,
        shot_id: str | None = None,
        frame_start: int | None = None,
        frame_end: int | None = None,
        detector: str = "manual",
        evidence: dict | None = None,
        subjective: bool | None = None,
    ) -> dict:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise QualityPipelineError("Project not found")
        t = str(tier or "").strip().upper()
        if t not in TIERS:
            raise QualityPipelineError(f"Invalid tier: {tier}")
        sev = str(severity or "").strip().upper()
        if sev not in SEVERITIES:
            raise QualityPipelineError(f"Invalid severity: {severity}")
        if not isinstance(category, str) or not category.strip():
            raise QualityPipelineError("category is required")
        if not isinstance(description, str) or not description.strip():
            raise QualityPipelineError("description is required")
        is_subj = (t == "ARTISTIC") if subjective is None else bool(subjective)
        fid = "qpf_" + uuid.uuid4().hex[:14]
        ts = now()
        ev_json = _json_obj(evidence, "evidence")
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO quality_findings
                (id,project_id,shot_id,frame_start,frame_end,tier,category,severity,detector,
                 subjective,description,evidence_json,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (fid, project_id, shot_id, frame_start, frame_end, t, category.strip().upper(),
                 sev, str(detector or "manual"), 1 if is_subj else 0, description.strip(),
                 ev_json, "OPEN", ts, ts),
            )
            con.execute(
                "INSERT INTO quality_finding_events(finding_id,actor,action,details_json,created_at) VALUES(?,?,?,?,?)",
                (fid, str(detector or "manual"), "CREATED", ev_json, ts),
            )
        return self.get(fid, include_events=True)

    def get(self, finding_id: str, include_events: bool = False) -> dict:
        row = self.studio.db.one("SELECT * FROM quality_findings WHERE id=?", (finding_id,))
        if not row:
            raise QualityPipelineError(f"Finding not found: {finding_id}")
        item = _hydrate(row)
        if include_events:
            events = self.studio.db.rows(
                "SELECT id,actor,action,details_json,created_at FROM quality_finding_events "
                "WHERE finding_id=? ORDER BY id",
                (finding_id,),
            )
            for ev in events:
                ev["details"] = json.loads(ev.pop("details_json") or "{}")
            item["events"] = events
        return item

    def list(
        self,
        project_id: str | None = None,
        tier: str | None = None,
        status: str | None = None,
        shot_id: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict]:
        clauses, params = [], []
        if project_id:
            clauses.append("project_id=?")
            params.append(project_id)
        if tier:
            clauses.append("tier=?")
            params.append(tier.strip().upper())
        if status:
            clauses.append("status=?")
            params.append(status.strip().upper())
        if shot_id:
            clauses.append("shot_id=?")
            params.append(shot_id)
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.studio.db.rows(
            f"SELECT * FROM quality_findings {where} ORDER BY created_at DESC, id LIMIT ? OFFSET ?",
            (*params, max(1, min(int(limit), 1000)), max(0, int(offset))),
        )
        return [_hydrate(r) for r in rows]

    def decide(self, finding_id: str, decision: str, reviewer: str, note: str = "") -> dict:
        dec = str(decision or "").strip().upper()
        if dec not in {"ACCEPTED", "REJECTED", "RESOLVED", "WAIVED"}:
            raise QualityPipelineError(f"Invalid decision: {decision}")
        if not isinstance(reviewer, str) or not reviewer.strip():
            raise QualityPipelineError("reviewer is required")
        if dec in {"REJECTED", "WAIVED"} and not (note and note.strip()):
            raise QualityPipelineError(f"A note is required when marking a finding {dec}")
        ts = now()
        with self.studio.db.connect() as con:
            row = con.execute("SELECT status FROM quality_findings WHERE id=?", (finding_id,)).fetchone()
            if not row:
                raise QualityPipelineError(f"Finding not found: {finding_id}")
            con.execute(
                "UPDATE quality_findings SET status=?,reviewer=?,review_note=?,updated_at=? WHERE id=?",
                (dec, reviewer.strip(), (note or "").strip(), ts, finding_id),
            )
            con.execute(
                "INSERT INTO quality_finding_events(finding_id,actor,action,details_json,created_at) VALUES(?,?,?,?,?)",
                (finding_id, reviewer.strip(), dec,
                 json.dumps({"previous_status": row["status"], "note": (note or "").strip()}, ensure_ascii=False), ts),
            )
        return self.get(finding_id, include_events=True)

    def recheck(self, finding_id: str, actor: str, passed: bool, evidence: dict | None = None, note: str = "") -> dict:
        if not isinstance(actor, str) or not actor.strip():
            raise QualityPipelineError("actor is required")
        new_status = "RECHECK_PASSED" if passed else "RECHECK_FAILED"
        ts = now()
        details = {"passed": bool(passed), "note": (note or "").strip(), "evidence": evidence or {}}
        with self.studio.db.connect() as con:
            row = con.execute("SELECT status FROM quality_findings WHERE id=?", (finding_id,)).fetchone()
            if not row:
                raise QualityPipelineError(f"Finding not found: {finding_id}")
            if row["status"] not in {"RESOLVED", "RECHECK_FAILED"}:
                raise QualityPipelineError(f"Cannot recheck finding in status {row['status']}; mark RESOLVED first")
            con.execute(
                "UPDATE quality_findings SET status=?,updated_at=? WHERE id=?",
                (new_status, ts, finding_id),
            )
            con.execute(
                "INSERT INTO quality_finding_events(finding_id,actor,action,details_json,created_at) VALUES(?,?,?,?,?)",
                (finding_id, actor.strip(), new_status, json.dumps(details, ensure_ascii=False), ts),
            )
        return self.get(finding_id, include_events=True)

    def gate_summary(self, project_id: str) -> dict:
        rows = self.list(project_id=project_id, limit=1000)
        by_tier = {t: {"total": 0, "open_or_active": 0, "blocking": 0} for t in ("TECHNICAL", "VISUAL", "ARTISTIC")}
        blocking_ids = []
        for item in rows:
            bucket = by_tier[item["tier"]]
            bucket["total"] += 1
            if item["status"] in BLOCKING_STATUSES:
                bucket["open_or_active"] += 1
                if item["severity"] in BLOCKING_SEVERITIES:
                    bucket["blocking"] += 1
                    blocking_ids.append(item["id"])
        return {
            "project_id": project_id,
            "total_findings": len(rows),
            "blocking_count": len(blocking_ids),
            "blocking_finding_ids": blocking_ids,
            "hard_gate_passed": not blocking_ids,
            "by_tier": by_tier,
        }

    def sync_legacy_findings(self, project_id: str | None = None) -> dict:
        """Idempotently import legacy ``defects`` and ``quality_review_findings``."""
        imported = {"defects": 0, "quality_review_findings": 0}
        where = "WHERE project_id=?" if project_id else ""
        params = (project_id,) if project_id else ()
        with self.studio.db.connect() as con:
            for row in con.execute(f"SELECT * FROM defects {where}", params).fetchall():
                if con.execute(
                    "SELECT id FROM quality_findings WHERE legacy_table='defects' AND legacy_id=?",
                    (row["id"],),
                ).fetchone():
                    continue
                sev = row["severity"] if row["severity"] in SEVERITIES else "WARNING"
                tier = _infer_tier(row["category"])
                fid = "qpf_" + uuid.uuid4().hex[:14]
                con.execute(
                    """INSERT INTO quality_findings
                    (id,project_id,shot_id,frame_start,frame_end,tier,category,severity,detector,
                     subjective,description,evidence_json,status,legacy_table,legacy_id,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (fid, row["project_id"], row["shot_id"], row["frame_no"], row["frame_no"],
                     tier, str(row["category"]).upper(), sev, "legacy_defect",
                     1 if tier == "ARTISTIC" else 0, row["description"], "{}",
                     row["status"] if row["status"] in STATUSES else "OPEN",
                     "defects", row["id"], row["created_at"], row["created_at"]),
                )
                imported["defects"] += 1

            for row in con.execute(f"SELECT * FROM quality_review_findings {where}", params).fetchall():
                if con.execute(
                    "SELECT id FROM quality_findings WHERE legacy_table='quality_review_findings' AND legacy_id=?",
                    (row["id"],),
                ).fetchone():
                    continue
                tier = _infer_tier(row["category"])
                fid = "qpf_" + uuid.uuid4().hex[:14]
                con.execute(
                    """INSERT INTO quality_findings
                    (id,project_id,shot_id,frame_start,frame_end,tier,category,severity,detector,
                     subjective,description,evidence_json,status,reviewer,review_note,
                     legacy_table,legacy_id,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (fid, row["project_id"], row["shot_id"], row["frame_start"], row["frame_end"],
                     tier, row["category"], row["severity"], row["detector"],
                     1 if tier == "ARTISTIC" else 0, f"{row['category']} (frames {row['frame_start']}-{row['frame_end']})",
                     row["evidence_json"], row["status"], row["reviewer"], row["review_note"],
                     "quality_review_findings", row["id"], row["created_at"], row["updated_at"]),
                )
                imported["quality_review_findings"] += 1
        return {"synced": True, "imported": imported}
