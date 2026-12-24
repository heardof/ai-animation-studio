"""Online Asset Intelligence (Chapter 31, V2-1852..V2-1891)."""
from __future__ import annotations

import json
import uuid

from .util import log_event, now

CANDIDATE_PROVIDERS = ("poly_haven", "ambientcg", "sketchfab", "openverse", "freesound", "adobe_stock", "blenderkit", "fab", "opengameart", "itch_io")
ASSET_CLASSIFICATIONS = ("INSPIRATION_REFERENCE", "PENDING_PRODUCTION_ASSET", "APPROVED_PRODUCTION_ASSET", "RESTRICTED_OR_REJECTED")
IMPORT_STAGES = ("DISCOVERED", "LICENSE_CHECKED", "APPROVAL_GRANTED", "QUARANTINED_AND_SCANNED", "TEMP_IMPORT_VERIFIED", "PROMOTED_TO_LIBRARY", "REJECTED")
_PROHIBITED_TOKENS = ("sora", "runway", "kling", "veo", "text_to_video", "image_to_video", "video_to_video")


class OnlineAssetError(ValueError):
    """Invalid Online Asset Intelligence request or policy violation."""


def _ensure_schema(studio) -> None:
    with studio.db.connect() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS online_asset_candidates (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            provider TEXT NOT NULL,
            source_url TEXT NOT NULL,
            title TEXT NOT NULL,
            asset_kind TEXT NOT NULL,
            classification TEXT NOT NULL DEFAULT 'INSPIRATION_REFERENCE'
                CHECK(classification IN ('INSPIRATION_REFERENCE','PENDING_PRODUCTION_ASSET','APPROVED_PRODUCTION_ASSET','RESTRICTED_OR_REJECTED')),
            author TEXT NOT NULL DEFAULT '',
            license_name TEXT NOT NULL DEFAULT '',
            attribution_required INTEGER NOT NULL DEFAULT 0,
            commercial_use_allowed INTEGER NOT NULL DEFAULT 0,
            modification_allowed INTEGER NOT NULL DEFAULT 0,
            redistribution_allowed INTEGER NOT NULL DEFAULT 0,
            paid_or_quota INTEGER NOT NULL DEFAULT 0,
            estimated_cost TEXT NOT NULL DEFAULT '0',
            approval_status TEXT NOT NULL DEFAULT 'NOT_REQUIRED'
                CHECK(approval_status IN ('NOT_REQUIRED','PENDING_USER_APPROVAL','APPROVED','DENIED')),
            approved_by TEXT NOT NULL DEFAULT '',
            stage TEXT NOT NULL DEFAULT 'DISCOVERED'
                CHECK(stage IN ('DISCOVERED','LICENSE_CHECKED','APPROVAL_GRANTED','QUARANTINED_AND_SCANNED','TEMP_IMPORT_VERIFIED','PROMOTED_TO_LIBRARY','REJECTED')),
            scan_report_json TEXT NOT NULL DEFAULT '{}',
            import_report_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        """)


def _hydrate(row) -> dict:
    item = dict(row)
    for k in ("attribution_required", "commercial_use_allowed", "modification_allowed", "redistribution_allowed", "paid_or_quota"):
        item[k] = bool(item[k])
    item["scan_report"] = json.loads(item.pop("scan_report_json") or "{}")
    item["import_report"] = json.loads(item.pop("import_report_json") or "{}")
    return item


class OnlineAssetIntelligence:
    """Offline-safe governance ledger for discovering, licensing, approving, and importing online assets."""

    def __init__(self, studio):
        self.studio = studio
        _ensure_schema(studio)

    def _require_project(self, project_id: str) -> None:
        if not self.studio.db.one("SELECT id FROM projects WHERE id=?", (project_id,)):
            raise OnlineAssetError(f"Project not found: {project_id}")

    def register_candidate(
        self, project_id: str, provider: str, source_url: str, title: str, asset_kind: str, *,
        author: str = "", license_name: str = "", attribution_required: bool = False,
        commercial_use_allowed: bool = False, modification_allowed: bool = False,
        redistribution_allowed: bool = False, paid_or_quota: bool = False, estimated_cost: str = "0",
    ) -> dict:
        self._require_project(project_id)
        prov = str(provider or "").strip().lower()
        if prov not in CANDIDATE_PROVIDERS:
            raise OnlineAssetError(f"Unsupported provider: {provider}. Expected one of {CANDIDATE_PROVIDERS}")
        if not str(source_url or "").strip().startswith("https://"):
            raise OnlineAssetError("source_url must use https://")
        combined = f"{title} {asset_kind} {source_url}".lower()
        for tok in _PROHIBITED_TOKENS:
            if tok in combined:
                raise OnlineAssetError(f"AI video generation token '{tok}' is strictly prohibited.")
        cid = "oac_" + uuid.uuid4().hex[:14]
        ts = now()
        approval_status = "PENDING_USER_APPROVAL" if paid_or_quota else "NOT_REQUIRED"
        with self.studio.db.connect() as con:
            con.execute(
                """INSERT INTO online_asset_candidates
                (id,project_id,provider,source_url,title,asset_kind,classification,
                 author,license_name,attribution_required,commercial_use_allowed,
                 modification_allowed,redistribution_allowed,paid_or_quota,estimated_cost,
                 approval_status,approved_by,stage,scan_report_json,import_report_json,
                 created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    cid, project_id, prov, source_url.strip(), title.strip(), asset_kind.strip(),
                    "INSPIRATION_REFERENCE", str(author or ""), str(license_name or ""),
                    1 if attribution_required else 0, 1 if commercial_use_allowed else 0,
                    1 if modification_allowed else 0, 1 if redistribution_allowed else 0,
                    1 if paid_or_quota else 0, str(estimated_cost or "0"),
                    approval_status, "", "DISCOVERED", "{}", "{}", ts, ts,
                ),
            )
        log_event(self.studio.db, "ASSET", "discovery", "online_asset_candidate_registered",
                  "online_asset_candidate", cid, {"provider": prov, "paid_or_quota": paid_or_quota})
        return self.get_candidate(cid)

    def get_candidate(self, candidate_id: str) -> dict:
        row = self.studio.db.one("SELECT * FROM online_asset_candidates WHERE id=?", (candidate_id,))
        if not row:
            raise OnlineAssetError(f"Candidate not found: {candidate_id}")
        return _hydrate(row)

    def verify_license(self, candidate_id: str, *, require_commercial: bool = False) -> dict:
        item = self.get_candidate(candidate_id)
        if not item["license_name"] or not item["author"]:
            raise OnlineAssetError("Both license_name and author are required to verify license.")
        if require_commercial and not item["commercial_use_allowed"]:
            with self.studio.db.connect() as con:
                con.execute("UPDATE online_asset_candidates SET classification='RESTRICTED_OR_REJECTED', stage='REJECTED', updated_at=? WHERE id=?", (now(), candidate_id))
            return self.get_candidate(candidate_id)
        with self.studio.db.connect() as con:
            con.execute("UPDATE online_asset_candidates SET classification='PENDING_PRODUCTION_ASSET', stage='LICENSE_CHECKED', updated_at=? WHERE id=?", (now(), candidate_id))
        return self.get_candidate(candidate_id)

    def approve_download(self, candidate_id: str, approved_by: str) -> dict:
        item = self.get_candidate(candidate_id)
        if item["stage"] == "REJECTED":
            raise OnlineAssetError("Cannot approve a rejected/restricted asset.")
        if item["stage"] == "DISCOVERED":
            raise OnlineAssetError("Verify license before approving download.")
        if not str(approved_by or "").strip():
            raise OnlineAssetError("approved_by is required")
        with self.studio.db.connect() as con:
            con.execute("UPDATE online_asset_candidates SET approval_status='APPROVED', approved_by=?, stage='APPROVAL_GRANTED', updated_at=? WHERE id=?", (approved_by.strip(), now(), candidate_id))
        return self.get_candidate(candidate_id)

    def record_quarantine_scan(self, candidate_id: str, *, clean: bool, sha256: str, scanner: str) -> dict:
        item = self.get_candidate(candidate_id)
        if item["paid_or_quota"] and item["approval_status"] != "APPROVED":
            raise OnlineAssetError("Paid/quota asset requires explicit user approval before quarantine/import.")
        if item["stage"] not in ("LICENSE_CHECKED", "APPROVAL_GRANTED"):
            raise OnlineAssetError(f"Invalid stage transition from {item['stage']} to QUARANTINED_AND_SCANNED.")
        report = {"clean": bool(clean), "sha256": str(sha256 or ""), "scanner": str(scanner or "")}
        new_stage = "QUARANTINED_AND_SCANNED" if clean else "REJECTED"
        new_class = item["classification"] if clean else "RESTRICTED_OR_REJECTED"
        with self.studio.db.connect() as con:
            con.execute("UPDATE online_asset_candidates SET stage=?, classification=?, scan_report_json=?, updated_at=? WHERE id=?", (new_stage, new_class, json.dumps(report, sort_keys=True), now(), candidate_id))
        return self.get_candidate(candidate_id)

    def record_temp_import_verification(self, candidate_id: str, *, reopen_ok: bool, report: dict) -> dict:
        item = self.get_candidate(candidate_id)
        if item["stage"] != "QUARANTINED_AND_SCANNED":
            raise OnlineAssetError("Asset must pass quarantine & security scan before temp-project import verification.")
        if not reopen_ok:
            with self.studio.db.connect() as con:
                con.execute("UPDATE online_asset_candidates SET stage='REJECTED', classification='RESTRICTED_OR_REJECTED', import_report_json=?, updated_at=? WHERE id=?", (json.dumps(report or {}, sort_keys=True), now(), candidate_id))
            return self.get_candidate(candidate_id)
        with self.studio.db.connect() as con:
            con.execute("UPDATE online_asset_candidates SET stage='TEMP_IMPORT_VERIFIED', classification='APPROVED_PRODUCTION_ASSET', import_report_json=?, updated_at=? WHERE id=?", (json.dumps(report or {}, sort_keys=True), now(), candidate_id))
        return self.get_candidate(candidate_id)
