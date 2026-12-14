import pytest
import sqlite3
from pathlib import Path
from studio.core import Studio
from studio.db import Database
from studio.cli import build_parser

def make_studio(tmp_path):
    s=Studio(tmp_path); s.initialize(); return s

def test_initialize_and_default_experts(tmp_path):
    s=make_studio(tmp_path)
    assert len(s.db.rows("SELECT * FROM experts")) >= 9
    assert (tmp_path/"logs/environment-report.json").exists()

def test_project_and_task_lifecycle(tmp_path):
    s=make_studio(tmp_path); p=s.create_project("demo")
    t=s.create_task(p["id"],"write story","writer","draft a short story")
    assert t["status"]=="READY"
    s.set_project_status(p["id"],"PAUSED")
    with pytest.raises(PermissionError): s.update_task(t["id"],"RUNNING")
    s.set_project_status(p["id"],"PRODUCTION")
    assert s.update_task(t["id"],"RUNNING")["status"]=="RUNNING"

def test_locked_asset_cannot_be_revised(tmp_path):
    s=make_studio(tmp_path); p=s.create_project("demo")
    original=tmp_path/"original.png"; original.write_bytes(b"original")
    revised=tmp_path/"revised.png"; revised.write_bytes(b"revised")
    a=s.register_asset(p["id"],"image",original)
    s.lock_asset(a["id"])
    with pytest.raises(PermissionError): s.revise_asset(a["id"],revised,"test")
    s.lock_asset(a["id"],False)
    assert s.revise_asset(a["id"],revised,"approved revision")["version"]==2

def test_restore_asset_version_creates_new_audited_version(tmp_path):
    s = make_studio(tmp_path)
    p = s.create_project("asset restore")
    original = tmp_path / "original.dat"
    revised = tmp_path / "revised.dat"
    original.write_bytes(b"original bytes")
    revised.write_bytes(b"revised bytes")
    asset = s.register_asset(p["id"], "image", original)
    s.revise_asset(asset["id"], revised, "approved update")

    restored = s.restore_asset_version(asset["id"], 1, "revert visual change")
    assert restored["version"] == 3
    assert restored["path"] == str(original.resolve())
    assert restored["sha256"] == s.db.one(
        "SELECT sha256 FROM asset_versions WHERE asset_id=? AND version=1",
        (asset["id"],),
    )["sha256"]
    history = s.db.rows(
        "SELECT version,change_reason FROM asset_versions WHERE asset_id=? ORDER BY version",
        (asset["id"],),
    )
    assert [row["version"] for row in history] == [1, 2, 3]
    assert history[2]["change_reason"] == "revert visual change"


def test_restore_asset_version_rejects_locked_missing_or_modified_history(tmp_path):
    s = make_studio(tmp_path)
    p = s.create_project("asset restore guards")
    original = tmp_path / "original.dat"
    revised = tmp_path / "revised.dat"
    original.write_bytes(b"original bytes")
    revised.write_bytes(b"revised bytes")
    asset = s.register_asset(p["id"], "image", original)
    s.revise_asset(asset["id"], revised, "revise")
    s.lock_asset(asset["id"])
    with pytest.raises(PermissionError):
        s.restore_asset_version(asset["id"], 1)
    s.lock_asset(asset["id"], False)
    with pytest.raises(ValueError, match="does not exist"):
        s.restore_asset_version(asset["id"], 99)
    original.write_bytes(b"changed after registration")
    with pytest.raises(ValueError, match="hash"):
        s.restore_asset_version(asset["id"], 1)


def test_database_migrates_legacy_frame_batches_with_previous_shot_metadata(tmp_path):
    database_path = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database_path) as con:
        con.execute(
            """CREATE TABLE frame_batches (
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL, shot_id TEXT NOT NULL,
            status TEXT NOT NULL, fps INTEGER NOT NULL, frame_start INTEGER NOT NULL,
            frame_end INTEGER NOT NULL, frame_count INTEGER NOT NULL, fingerprint TEXT NOT NULL,
            manifest_path TEXT NOT NULL, preview_path TEXT DEFAULT '',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            )"""
        )

    Database(database_path)
    with sqlite3.connect(database_path) as con:
        columns = {row[1] for row in con.execute("PRAGMA table_info(frame_batches)")}
    assert {"previous_fps", "previous_frame_start", "previous_frame_end"} <= columns


def test_asset_restore_cli_arguments_are_registered(tmp_path):
    args = build_parser().parse_args([
        "--root", str(tmp_path), "asset-restore", "ast_example", "2",
        "--reason", "restore approved asset",
    ])
    assert args.command == "asset-restore"
    assert args.asset_id == "ast_example"
    assert args.version == 2
    assert args.reason == "restore approved asset"


def test_frame_manifest_detects_missing_frames(tmp_path):
    s=make_studio(tmp_path); p=s.create_project("demo")
    shot=s.create_shot(p["id"],"shot 1",1,frame_start=1,frame_end=3)
    frame=tmp_path/"f1.png"; frame.write_bytes(b"frame")
    s.add_frame(shot["id"],1,frame,1920,1080)
    result=s.frame_manifest(shot["id"])
    assert result["missing_frame_numbers"]==[2,3]
    assert result["passed"] is False

def test_quality_hard_gate(tmp_path):
    s=make_studio(tmp_path); p=s.create_project("demo")
    s.add_defect(p["id"],"MAJOR","continuity","character model mismatch")
    report=s.quality_report(p["id"],{k:100 for k in s.config["quality_weights"]})
    assert report["weighted_score"]==100
    assert report["hard_gate_blocked"] is True
    assert report["release_recommended"] is False
