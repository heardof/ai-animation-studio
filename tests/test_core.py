import pytest
from pathlib import Path
from studio.core import Studio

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
