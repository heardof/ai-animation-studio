import base64
import json
from pathlib import Path

import pytest

from studio.core import Studio
from studio.cli import build_parser
from studio.frameops import create_verify_job, run_job
from studio.inbetween import approve_inbetween_frame, create_inbetween_job, run_inbetween_job
from studio.inbetween_batch import InbetweenBatchError, create_inbetween_frame_batch
from studio.providers import GeneratedImage

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg=="
)


class FakeImageProvider:
    model = "bridge-test-model"

    def generate_image(self, prompt, reference_images, config=None):
        return GeneratedImage(data=PNG, mime_type="image/png", provider="fake",
                              model=self.model, request_id="bridge-test")


def make_job(tmp_path, monkeypatch, end_frame=3):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("AI frame bridge")
    shot = studio.create_shot(project["id"], "full shot", 1, fps=24,
                              frame_start=1, frame_end=end_frame)
    for number in (1, end_frame):
        source = tmp_path / f"keyframe_{number:04d}.png"
        source.write_bytes(PNG)
        studio.add_frame(shot["id"], number, source, 1, 1)
    import studio.inbetween as module
    monkeypatch.setattr(module, "build_image_provider", lambda config: FakeImageProvider())
    job = create_inbetween_job(studio, shot["id"], 1, end_frame, "Move naturally.")
    run_inbetween_job(studio, job["job"]["id"])
    for number in range(2, end_frame):
        approve_inbetween_frame(studio, job["job"]["id"], number)
    return studio, shot, job["job"]["id"]


def test_approved_inbetween_promotes_to_frameops_batch(tmp_path, monkeypatch):
    studio, shot, job_id = make_job(tmp_path, monkeypatch)
    result = create_inbetween_frame_batch(studio, job_id)
    assert result["status"] == "IMPORTED"
    assert result["imported_frames"] == 3
    repeated = create_inbetween_frame_batch(studio, job_id)
    assert repeated["status"] == "ALREADY_PROMOTED"
    assert repeated["batch_id"] == result["batch_id"]
    assert repeated["idempotent"] is True
    batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (result["batch_id"],))
    manifest = json.loads(Path(batch["manifest_path"]).read_text(encoding="utf-8"))
    assert manifest["source_inbetween_job_id"] == job_id
    assert [item["frame_no"] for item in manifest["frames"]] == [1, 2, 3]
    rows = studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],))
    assert all(Path(row["path"]).is_file() for row in rows)
    assert all("frame_batches" in row["path"] for row in rows)
    verify = create_verify_job(studio, result["batch_id"], batch_size=25)
    completed = run_job(studio, verify["id"])
    assert completed["status"] == "COMPLETED"
    assert all(item["status"] == "VERIFIED" for item in completed["checkpoints"])


def test_promotion_rejects_unapproved_intermediate(tmp_path, monkeypatch):
    studio, shot, job_id = make_job(tmp_path, monkeypatch)
    with studio.db.connect() as con:
        con.execute("UPDATE inbetween_job_frames SET status='GENERATED_REVIEW' WHERE job_id=? AND frame_no=2",
                    (job_id,))
        con.execute("UPDATE inbetween_jobs SET status='REVIEW_REQUIRED' WHERE id=?", (job_id,))
    with pytest.raises(InbetweenBatchError, match="individually approved"):
        create_inbetween_frame_batch(studio, job_id)


def test_promotion_requires_complete_shot_range(tmp_path, monkeypatch):
    studio, shot, job_id = make_job(tmp_path, monkeypatch)
    with studio.db.connect() as con:
        con.execute("UPDATE inbetween_jobs SET start_frame=2 WHERE id=?", (job_id,))
    with pytest.raises(InbetweenBatchError, match="complete Shot"):
        create_inbetween_frame_batch(studio, job_id)


def test_cli_parses_inbetween_batch_create():
    args = build_parser().parse_args(["inbetween-batch-create", "ibj_example"])
    assert args.command == "inbetween-batch-create"
    assert args.job_id == "ibj_example"
