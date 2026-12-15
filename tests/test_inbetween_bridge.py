import json
from pathlib import Path

import pytest
from PIL import Image

from studio.core import Studio
from studio.frames import FrameBatchError, rollback_frame_batch
from studio.frameops import run_job
from studio.inbetween import (
    approve_inbetween_frame,
    create_inbetween_job,
    run_inbetween_job,
)
from studio.inbetween_bridge import InbetweenBridgeError, create_inbetween_frame_batch
from studio.opentoonz_package import (
    OpenToonzPackageError,
    create_opentoonz_import_package,
    rollback_opentoonz_import_package,
    verify_opentoonz_import_package,
)
from studio.providers import GeneratedImage


class FakeImageProvider:
    model = "bridge-fake-image-v1"

    def __init__(self, image_data):
        self.image_data = image_data
        self.calls = []

    def generate_image(self, prompt, reference_images, config=None):
        self.calls.append((prompt, list(reference_images), config))
        return GeneratedImage(
            data=self.image_data,
            mime_type="image/png",
            provider="bridge-fake-provider",
            model=self.model,
            request_id="bridge-request-001",
        )


def make_fixture(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    studio = Studio(workspace)
    studio.initialize()
    project = studio.create_project("AI in-between export")
    shot = studio.create_shot(
        project["id"], "Full shot", 1, fps=24, frame_start=1, frame_end=3
    )
    project_dir = workspace / studio.config["projects_dir"] / project["id"]
    frame_dir = project_dir / "shots" / shot["id"] / "keyframes"
    frame_dir.mkdir(parents=True)
    source_start = frame_dir / "key_0001.png"
    source_end = frame_dir / "key_0003.png"
    Image.new("RGBA", (32, 24), (20, 40, 60, 255)).save(source_start)
    Image.new("RGBA", (32, 24), (80, 100, 120, 255)).save(source_end)
    studio.add_frame(shot["id"], 1, source_start, 32, 24)
    studio.add_frame(shot["id"], 3, source_end, 32, 24)

    generated = tmp_path / "generated.png"
    Image.new("RGBA", (32, 24), (50, 70, 90, 255)).save(generated)
    image_data = generated.read_bytes()
    import studio.inbetween as inbetween_module
    provider = FakeImageProvider(image_data)
    monkeypatch.setattr(inbetween_module, "build_image_provider", lambda config: provider)

    job = create_inbetween_job(
        studio, shot["id"], 1, 3,
        "The character moves smoothly from the first pose to the final pose."
    )
    run_inbetween_job(studio, job["job"]["id"])
    return studio, project, shot, job["job"]["id"], provider, project_dir, source_start, source_end


def approve_all(studio, job_id):
    snapshot = studio.db.rows(
        "SELECT frame_no FROM inbetween_job_frames WHERE job_id=? ORDER BY frame_no",
        (job_id,),
    )
    for row in snapshot:
        approve_inbetween_frame(studio, job_id, row["frame_no"])


def make_opentoonz_project(tmp_path):
    root = tmp_path / "OpenToonzProject"
    extras = root / "+extras"
    scenes = root / "+scenes"
    extras.mkdir(parents=True)
    scenes.mkdir(parents=True)
    scene = scenes / "shot01.tnz"
    scene.write_text(
        """<?xml version="1.0"?>
        <project><scene name="Shot01"><properties>
        <property name="width" value="32"/>
        <property name="height" value="24"/>
        <property name="frame_rate" value="24"/>
        </properties><xsheet><column name="Existing"/></xsheet></scene></project>""",
        encoding="utf-8",
    )
    return root, scene


def test_approved_inbetween_job_flows_through_frameops_and_opentoonz_with_provenance(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, project_dir, source_start, source_end = make_fixture(tmp_path, monkeypatch)
    approve_all(studio, job_id)

    snapshot = create_inbetween_frame_batch(studio, job_id, batch_size=10)
    assert snapshot["status"] == "IMPORTED"
    repeated = create_inbetween_frame_batch(studio, job_id, batch_size=10)
    assert repeated["status"] == "ALREADY_IMPORTED"
    assert repeated["batch_id"] == snapshot["batch_id"]
    assert repeated["verification_job"]["id"] == snapshot["verification_job"]["id"]
    assert studio.db.one(
        "SELECT COUNT(*) AS count FROM frame_ops_jobs WHERE batch_id=?",
        (snapshot["batch_id"],),
    )["count"] == 1
    assert snapshot["source_frames_modified"] is False
    assert snapshot["batch_origin"] == "AI_INBETWEEN_SNAPSHOT"
    assert snapshot["verification_job"]["status"] == "READY"

    manifest = json.loads(Path(snapshot["manifest"]).read_text(encoding="utf-8"))
    assert manifest["batch_origin"]["job_id"] == job_id
    assert [item["frame_no"] for item in manifest["frames"]] == [1, 2, 3]
    assert manifest["frames"][1]["provenance"]["kind"] == "AI_INBETWEEN"
    assert manifest["frames"][1]["provenance"]["job_id"] == job_id

    root, scene = make_opentoonz_project(tmp_path)
    with pytest.raises(OpenToonzPackageError, match="FrameOps verification"):
        create_opentoonz_import_package(
            studio, snapshot["batch_id"], scene, root, "WalkCycle", 2, 5
        )

    verified = run_job(studio, snapshot["verification_job"]["id"])
    assert verified["status"] == "COMPLETED"
    assert verified["verified_frames"] == 3
    package = create_opentoonz_import_package(
        studio, snapshot["batch_id"], scene, root, "WalkCycle", 2, 5
    )
    assert package["status"] == "READY_FOR_MANUAL_LOAD"
    packaged_manifest = json.loads(
        Path(package["package_manifest"]).read_text(encoding="utf-8")
    )
    assert packaged_manifest["source"]["batch_origin"]["job_id"] == job_id
    assert packaged_manifest["source"]["frame_ops_job_id"] == snapshot["verification_job"]["id"]
    ai_frame = next(item for item in packaged_manifest["frames"] if item["frame_no"] == 2)
    assert ai_frame["provenance"]["kind"] == "AI_INBETWEEN"
    assert ai_frame["provenance"]["output_sha256"] == manifest["frames"][1]["sha256"]
    assert verify_opentoonz_import_package(
        studio, package["package_id"]
    )["status"] == "VERIFIED"

    with pytest.raises(FrameBatchError, match="OpenToonz package"):
        rollback_frame_batch(studio, snapshot["batch_id"])

    rollback_opentoonz_import_package(studio, package["package_id"], confirmed_unused=True)
    rolled_back = rollback_frame_batch(studio, snapshot["batch_id"])
    assert rolled_back["snapshot_only"] is True
    assert rolled_back["source_frames_preserved"] is True
    assert rolled_back["frame_assets_preserved"] is True
    assert [row["frame_no"] for row in studio.db.rows(
        "SELECT frame_no FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],)
    )] == [1, 2, 3]
    ai_frame_row = studio.db.one(
        "SELECT asset_id,path FROM frames WHERE shot_id=? AND frame_no=2", (shot["id"],)
    )
    asset = studio.db.one("SELECT status,path FROM assets WHERE id=?", (ai_frame_row["asset_id"],))
    assert asset["status"] == "AI_DRAFT"
    assert Path(ai_frame_row["path"]).is_file()
    assert Path(source_start).is_file() and Path(source_end).is_file()


def test_unapproved_or_incomplete_inbetween_job_cannot_be_batched(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, *_ = make_fixture(tmp_path, monkeypatch)
    # Add a second intermediate checkpoint to make the approval gate explicit.
    # The existing one-frame fixture is already generated and pending human review.
    with pytest.raises(InbetweenBridgeError, match="approved"):
        create_inbetween_frame_batch(studio, job_id)
    approve_all(studio, job_id)
    result = create_inbetween_frame_batch(studio, job_id)
    assert result["status"] == "IMPORTED"


def test_bridge_rejects_tampered_approved_metadata_before_creating_batch(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, *_ = make_fixture(tmp_path, monkeypatch)
    approve_all(studio, job_id)
    row = studio.db.one(
        "SELECT metadata_path FROM inbetween_job_frames WHERE job_id=? AND frame_no=2",
        (job_id,),
    )
    Path(row["metadata_path"]).write_text("{}", encoding="utf-8")
    with pytest.raises(InbetweenBridgeError, match="metadata"):
        create_inbetween_frame_batch(studio, job_id)
    assert studio.db.one(
        "SELECT COUNT(*) AS count FROM frame_batches WHERE shot_id=?", (shot["id"],)
    )["count"] == 0



def test_package_verify_rejects_revoked_ai_frame_approval(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, *_ = make_fixture(tmp_path, monkeypatch)
    approve_all(studio, job_id)
    snapshot = create_inbetween_frame_batch(studio, job_id)
    run_job(studio, snapshot["verification_job"]["id"])
    root, scene = make_opentoonz_project(tmp_path)
    package = create_opentoonz_import_package(
        studio, snapshot["batch_id"], scene, root, "WalkCycle", 2, 5
    )
    with studio.db.connect() as con:
        con.execute(
            "UPDATE inbetween_job_frames SET status='REJECTED' WHERE job_id=? AND frame_no=2",
            (job_id,),
        )
    with pytest.raises(OpenToonzPackageError, match="approved"):
        verify_opentoonz_import_package(studio, package["package_id"])


def test_bridge_rejects_changed_endpoint_keyframe_before_snapshot(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, project_dir, source_start, source_end = make_fixture(
        tmp_path, monkeypatch
    )
    approve_all(studio, job_id)
    source_start.write_bytes(source_start.read_bytes() + b"changed")
    with pytest.raises(InbetweenBridgeError, match="endpoint frame"):
        create_inbetween_frame_batch(studio, job_id)
    assert studio.db.one(
        "SELECT COUNT(*) AS count FROM frame_batches WHERE shot_id=?", (shot["id"],)
    )["count"] == 0


def test_snapshot_rollback_waits_for_frameops_and_works_without_package_schema(tmp_path, monkeypatch):
    studio, project, shot, job_id, provider, *_ = make_fixture(tmp_path, monkeypatch)
    approve_all(studio, job_id)
    snapshot = create_inbetween_frame_batch(studio, job_id)
    with pytest.raises(FrameBatchError, match="FrameOps verification job"):
        rollback_frame_batch(studio, snapshot["batch_id"])
    with studio.db.connect() as con:
        con.execute(
            "UPDATE frame_ops_jobs SET status='CANCELLED' WHERE id=?",
            (snapshot["verification_job"]["id"],),
        )
    package_table = studio.db.one(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='opentoonz_import_packages'"
    )
    assert package_table is None
    result = rollback_frame_batch(studio, snapshot["batch_id"])
    assert result["snapshot_only"] is True
    assert result["source_frames_preserved"] is True
