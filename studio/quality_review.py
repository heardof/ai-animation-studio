"""Persistent, human-controlled review queue for animation quality findings.

Automated continuity metrics create review candidates only. They never approve,
reject, rewrite or delete production frames.
"""
from __future__ import annotations

import hashlib
import json

from .continuity import audit_shot_continuity
from .util import uid, now


class QualityReviewError(ValueError):
    pass


_REVIEW_STATUSES = {"ACCEPTED", "REJECTED", "RESOLVED", "WAIVED"}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _candidate_rows(report):
    candidates = []
    for pair in report["duplicate_candidates"]:
        candidates.append(("POSSIBLE_DUPLICATE", "WARNING", pair["from_frame"],
                           pair["to_frame"], pair))
    for pair in report["abrupt_change_candidates"]:
        candidates.append(("POSSIBLE_ABRUPT_CHANGE", "WARNING", pair["from_frame"],
                           pair["to_frame"], pair))
    for spike in report.get("flicker_candidates", []):
        candidates.append(("POSSIBLE_LUMINANCE_FLICKER", "WARNING", spike["from_frame"],
                           spike["to_frame"], spike))
    for drift in report.get("color_drift_candidates", []):
        candidates.append(("POSSIBLE_COLOR_DRIFT", "WARNING", drift["from_frame"],
                           drift["to_frame"], drift))
    for spike in report.get("local_flicker_candidates", []):
        candidates.append(("POSSIBLE_LOCALIZED_FLICKER", "WARNING", spike["from_frame"],
                           spike["to_frame"], spike))
    for frame_no in report["missing_frame_numbers"]:
        candidates.append(("MISSING_FRAME", "MAJOR", frame_no, frame_no,
                           {"frame_no": frame_no}))
    for frame_no in report["dimension_mismatch_frames"]:
        detail = next(x for x in report["frame_details"] if x["frame_no"] == frame_no)
        candidates.append(("DIMENSION_MISMATCH", "MAJOR", frame_no, frame_no, detail))
    for frame_no in report["unexpected_frame_numbers"]:
        candidates.append(("FRAME_OUTSIDE_RANGE", "MAJOR", frame_no, frame_no,
                           {"frame_no": frame_no, "declared_range": report["frame_range"]}))
    return candidates


def create_quality_review(studio, shot_id: str, duplicate_distance: int = 2,
                          abrupt_threshold: float = 0.40,
                          flicker_threshold: float = 0.20,
                          color_drift_threshold: float = 0.18,
                          local_flicker_threshold: float = 0.22) -> dict:
    report = audit_shot_continuity(
        studio, shot_id, duplicate_distance, abrupt_threshold, flicker_threshold,
        color_drift_threshold, local_flicker_threshold
    )
    created = []
    with studio.db.connect() as con:
        for category, severity, start, end, evidence in _candidate_rows(report):
            identity = _json([shot_id, category, start, end, evidence])
            finding_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
            existing = con.execute(
                "SELECT id,status FROM quality_review_findings WHERE finding_key=?",
                (finding_key,),
            ).fetchone()
            if existing:
                created.append({"id": existing["id"], "status": existing["status"],
                                "created": False, "category": category,
                                "frame_start": start, "frame_end": end})
                continue
            finding_id = uid("qrf")
            timestamp = now()
            con.execute(
                """INSERT INTO quality_review_findings
                (id, finding_key, project_id, shot_id, category, severity,
                 frame_start, frame_end, evidence_json, detector, status,
                 created_at, updated_at)
                VALUES (?, ?, (SELECT project_id FROM shots WHERE id=?), ?,
                        ?, ?, ?, ?, ?, 'continuity-v3', 'OPEN', ?, ?)""",
                (finding_id, finding_key, shot_id, shot_id, category, severity,
                 start, end, _json(evidence), timestamp, timestamp),
            )
            con.execute(
                """INSERT INTO quality_review_events
                (finding_id, actor, action, details_json, created_at)
                VALUES (?, 'system', 'CREATED', ?, ?)""",
                (finding_id, _json({"detector": "continuity-v3"}), timestamp),
            )
            created.append({"id": finding_id, "status": "OPEN", "created": True,
                            "category": category, "frame_start": start, "frame_end": end})
    return {
        "shot_id": shot_id,
        "detector": "continuity-v3",
        "created_count": sum(1 for item in created if item["created"]),
        "existing_count": sum(1 for item in created if not item["created"]),
        "findings": created,
        "automated_decision": False,
        "note": "All findings require human review; no frame or asset was modified.",
    }


def list_quality_reviews(studio, shot_id: str | None = None,
                         status: str | None = None) -> list[dict]:
    if status is not None:
        status = status.upper()
        if status not in {"OPEN"} | _REVIEW_STATUSES:
            raise QualityReviewError("Unsupported review status")
    clauses, params = [], []
    if shot_id:
        clauses.append("shot_id=?")
        params.append(shot_id)
    if status:
        clauses.append("status=?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = studio.db.rows(
        "SELECT * FROM quality_review_findings" + where +
        " ORDER BY CASE status WHEN 'OPEN' THEN 0 ELSE 1 END, created_at, id",
        tuple(params),
    )
    for row in rows:
        row["evidence"] = json.loads(row.pop("evidence_json"))
    return rows


def review_quality_finding(studio, finding_id: str, decision: str,
                           reviewer: str, note: str = "") -> dict:
    decision = decision.upper()
    if decision not in _REVIEW_STATUSES:
        raise QualityReviewError("decision must be ACCEPTED, REJECTED, RESOLVED or WAIVED")
    reviewer = (reviewer or "").strip()
    if not reviewer or len(reviewer) > 128:
        raise QualityReviewError("reviewer is required and must be at most 128 characters")
    note = (note or "").strip()
    if decision in {"REJECTED", "WAIVED"} and not note:
        raise QualityReviewError("a note is required when rejecting or waiving a finding")
    if len(note) > 2000:
        raise QualityReviewError("review note must be at most 2000 characters")
    timestamp = now()
    with studio.db.connect() as con:
        row = con.execute(
            "SELECT * FROM quality_review_findings WHERE id=?", (finding_id,)
        ).fetchone()
        if not row:
            raise QualityReviewError("Quality review finding not found")
        if row["status"] != "OPEN":
            raise QualityReviewError("Only OPEN findings can be reviewed")
        changed = con.execute(
            """UPDATE quality_review_findings
               SET status=?, reviewer=?, review_note=?, reviewed_at=?, updated_at=?
               WHERE id=? AND status='OPEN'""",
            (decision, reviewer, note, timestamp, timestamp, finding_id),
        ).rowcount
        if changed != 1:
            raise QualityReviewError("Finding was reviewed concurrently; reload the review queue")
        con.execute(
            """INSERT INTO quality_review_events
               (finding_id, actor, action, details_json, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (finding_id, reviewer, decision, _json({"note": note}), timestamp),
        )
    return {"id": finding_id, "status": decision, "reviewer": reviewer,
            "review_note": note, "reviewed_at": timestamp}


def quality_review_history(studio, finding_id: str) -> list[dict]:
    if not studio.db.one("SELECT id FROM quality_review_findings WHERE id=?", (finding_id,)):
        raise QualityReviewError("Quality review finding not found")
    return studio.db.rows(
        "SELECT id,actor,action,details_json,created_at FROM quality_review_events "
        "WHERE finding_id=? ORDER BY id", (finding_id,),
    )


def create_visual_quality_review(studio, shot_id: str, threshold: float = 0.22,
                                 max_frames: int = 500, provider=None):
    """Persist read-only visual descriptor candidates for human review."""
    from .visual_descriptors import audit_shot_reference_similarity

    report = audit_shot_reference_similarity(
        studio, shot_id, threshold=threshold, max_frames=max_frames, provider=provider
    )
    created = []
    with studio.db.connect() as con:
        for candidate in report["candidates"]:
            start = end = candidate["frame_no"]
            identity = _json([shot_id, candidate["category"], start, end, candidate])
            finding_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
            existing = con.execute(
                "SELECT id,status FROM quality_review_findings WHERE finding_key=?",
                (finding_key,),
            ).fetchone()
            if existing:
                created.append({"id": existing["id"], "status": existing["status"],
                                "created": False, "category": candidate["category"],
                                "frame_start": start, "frame_end": end})
                continue
            finding_id = uid("qrf")
            timestamp = now()
            detector = "%s-v%s" % (
                candidate["descriptor_provider"], candidate["descriptor_version"]
            )
            con.execute(
                """INSERT INTO quality_review_findings
                (id,finding_key,project_id,shot_id,category,severity,frame_start,
                 frame_end,evidence_json,detector,status,created_at,updated_at)
                VALUES(?, ?, (SELECT project_id FROM shots WHERE id=?), ?, ?, 'WARNING',
                       ?, ?, ?, ?, 'OPEN', ?, ?)""",
                (finding_id, finding_key, shot_id, shot_id, candidate["category"],
                 start, end, _json(candidate), detector, timestamp, timestamp),
            )
            con.execute(
                """INSERT INTO quality_review_events
                (finding_id,actor,action,details_json,created_at)
                VALUES(?, 'system', 'CREATED', ?, ?)""",
                (finding_id, _json({"detector": detector,
                                    "reference_id": candidate["reference_id"]}), timestamp),
            )
            created.append({"id": finding_id, "status": "OPEN", "created": True,
                            "category": candidate["category"],
                            "frame_start": start, "frame_end": end})
    return {
        "shot_id": shot_id,
        "detector": "%s-v%s" % (report["provider"], report["provider_version"]),
        "created_count": sum(1 for item in created if item["created"]),
        "existing_count": sum(1 for item in created if not item["created"]),
        "findings": created,
        "reference_count": report["reference_count"],
        "frame_count": report["frame_count"],
        "automated_decision": False,
        "note": report["note"],
    }


def create_pose_quality_review(studio, shot_id: str, jump_threshold: float = 0.25,
                               jitter_threshold: float = 0.12,
                               min_confidence: float = 0.25,
                               min_common_keypoints: int = 4,
                               max_frames: int = 500):
    """Persist pose-sidecar continuity candidates for human review."""
    from .pose_audit import audit_shot_pose_continuity

    report = audit_shot_pose_continuity(
        studio, shot_id, jump_threshold=jump_threshold,
        jitter_threshold=jitter_threshold, min_confidence=min_confidence,
        min_common_keypoints=min_common_keypoints, max_frames=max_frames,
    )
    created = []
    with studio.db.connect() as con:
        for candidate in report["candidates"]:
            start = end = candidate["frame_no"]
            identity = _json([shot_id, candidate["category"], start, end, candidate])
            finding_key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
            existing = con.execute(
                "SELECT id,status FROM quality_review_findings WHERE finding_key=?",
                (finding_key,),
            ).fetchone()
            if existing:
                created.append({"id": existing["id"], "status": existing["status"],
                                "created": False, "category": candidate["category"],
                                "frame_start": start, "frame_end": end})
                continue
            finding_id = uid("qrf")
            timestamp = now()
            detector = "pose-sidecar-v1"
            con.execute(
                """INSERT INTO quality_review_findings
                (id,finding_key,project_id,shot_id,category,severity,frame_start,
                 frame_end,evidence_json,detector,status,created_at,updated_at)
                VALUES(?, ?, (SELECT project_id FROM shots WHERE id=?), ?, ?, 'WARNING',
                       ?, ?, ?, ?, 'OPEN', ?, ?)""",
                (finding_id, finding_key, shot_id, shot_id, candidate["category"],
                 start, end, _json(candidate), detector, timestamp, timestamp),
            )
            con.execute(
                """INSERT INTO quality_review_events
                (finding_id,actor,action,details_json,created_at)
                VALUES(?, 'system', 'CREATED', ?, ?)""",
                (finding_id, _json({"detector": detector,
                                    "provider": candidate["provider"],
                                    "model_version": candidate["model_version"]}), timestamp),
            )
            created.append({"id": finding_id, "status": "OPEN", "created": True,
                            "category": candidate["category"],
                            "frame_start": start, "frame_end": end})
    return {
        "shot_id": shot_id,
        "detector": "pose-sidecar-v1",
        "created_count": sum(1 for item in created if item["created"]),
        "existing_count": sum(1 for item in created if not item["created"]),
        "findings": created,
        "annotated_frame_count": report["annotated_frame_count"],
        "missing_sidecar_frames": report["missing_sidecar_frames"],
        "automated_decision": False,
        "note": report["note"],
    }
