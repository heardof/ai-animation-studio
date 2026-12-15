import base64
import json
from pathlib import Path

import pytest

from studio.core import Studio
from studio.inbetween import (
    InbetweenError,
    approve_inbetween_frame,
    cancel_inbetween_job,
    create_inbetween_job,
    get_inbetween_job,
    reject_inbetween_frame,
    retry_inbetween_job,
    run_inbetween_job,
)
from studio.providers import GeneratedImage, ProviderError


PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==")


class FakeImageProvider:
    model = "fake-inbetween-v1"

    def __init__(self, fail_count=0):
        self.calls = []
        self.fail_count = fail_count

    def generate_image(self, prompt, reference_images, config=None):
        self.calls.append((prompt, reference_images, config))
        if self.fail_count:
            self.fail_count -= 1
            raise ProviderError("simulated provider interruption")
        return GeneratedImage(
            data=PNG,
            mime_type="image/png",
            provider="fake-image-provider",
            model=self.model,
            request_id="fake-request-001",
        )

    def health_check(self):
        return {"provider": "fake-image-provider", "network_tested": False}


def make_studio(tmp_path):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("In-between acceptance fixture")
    shot = studio.create_shot(
        project["id"], "walk cycle", 1, fps=24, frame_start=1, frame_end=4
    )
    first = tmp_path / "keyframe_0001.png"
    last = tmp_path / "keyframe_0004.png"
    first.write_bytes(PNG)
    last.write_bytes(PNG)
    studio.add_frame(shot["id"], 1, first, 1, 1)
    studio.add_frame(shot["id"], 4, last, 1, 1)
    return studio, project, shot, first, last


def patch_provider(monkeypatch, provider):
    import studio.inbetween as module
    monkeypatch.setattr(module, "build_image_provider", lambda config: provider)


def test_inbetween_generation_checkpoints_and_manual_per_frame_review(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(
        studio, shot["id"], 1, 4, "The character walks forward with a gentle arm swing."
    )
    job_id = job["job"]["id"]

    first_run = run_inbetween_job(studio, job_id, max_frames=1)
    assert first_run["job"]["status"] == "PARTIAL"
    assert [(x["frame_no"], x["status"]) for x in first_run["frames"]] == [
        (2, "GENERATED_REVIEW"), (3, "PENDING")
    ]
    assert len(provider.calls) == 1
    assert len(provider.calls[0][1]) == 2
    assert "1/3" in provider.calls[0][0]

    second_run = run_inbetween_job(studio, job_id)
    assert second_run["job"]["status"] == "REVIEW_REQUIRED"
    assert len(provider.calls) == 2
    registered = studio.db.rows(
        "SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],)
    )
    assert [row["frame_no"] for row in registered] == [1, 4]

    generated = second_run["frames"][0]
    metadata = json.loads(Path(generated["metadata_path"]).read_text(encoding="utf-8"))
    assert metadata["model"] == "fake-inbetween-v1"
    assert metadata["review_status"] == "PENDING_HUMAN_REVIEW"
    assert metadata["output_sha256"] == generated["output_sha256"]

    approved = approve_inbetween_frame(studio, job_id, 2)
    assert approved["frames"][0]["status"] == "APPROVED"
    assert studio.db.one(
        "SELECT status FROM frames WHERE shot_id=? AND frame_no=2", (shot["id"],)
    )["status"] == "AI_DRAFT"
    assert studio.db.one(
        "SELECT COUNT(*) AS n FROM asset_versions"
    )["n"] == 1

    reviewed = reject_inbetween_frame(studio, job_id, 3, "The hand silhouette needs correction.")
    assert reviewed["job"]["status"] == "REVIEWED"
    assert reviewed["frames"][1]["status"] == "REJECTED"
    assert studio.db.one(
        "SELECT id FROM frames WHERE shot_id=? AND frame_no=3", (shot["id"],)
    ) is None


def test_provider_failure_can_be_retried_without_regenerating_completed_frames(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider(fail_count=1)
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate the motion.")
    job_id = job["job"]["id"]

    failed = run_inbetween_job(studio, job_id)
    assert failed["job"]["status"] == "PARTIAL"
    assert failed["frames"][0]["status"] == "FAILED"

    retried = retry_inbetween_job(studio, job_id, frame_no=2)
    assert retried["frames"][0]["status"] == "PENDING"
    complete = run_inbetween_job(studio, job_id)
    assert complete["job"]["status"] == "REVIEW_REQUIRED"
    assert complete["frames"][0]["status"] == "GENERATED_REVIEW"
    assert len(provider.calls) == 3


def test_paused_project_stops_before_provider_invocation(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    studio.set_project_status(project["id"], "PAUSED")

    result = run_inbetween_job(studio, job["job"]["id"])
    assert result["job"]["status"] == "PAUSED"
    assert provider.calls == []


def test_changed_source_keyframe_blocks_job_before_any_provider_call(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    first.write_bytes(PNG + b"changed")

    with pytest.raises(InbetweenError, match="changed"):
        run_inbetween_job(studio, job["job"]["id"])
    assert provider.calls == []
    assert get_inbetween_job(studio, job["job"]["id"])["job"]["status"] == "BLOCKED"


def test_cancelled_job_cannot_be_started_or_retried(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    job_id = job["job"]["id"]

    cancelled = cancel_inbetween_job(studio, job_id)
    assert cancelled["job"]["status"] == "CANCELLED"
    with pytest.raises(InbetweenError, match="CANCELLED"):
        run_inbetween_job(studio, job_id)
    with pytest.raises(InbetweenError, match="CANCELLED"):
        retry_inbetween_job(studio, job_id)
    assert provider.calls == []


def test_approval_rejects_tampered_output_hash(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    run_inbetween_job(studio, job["job"]["id"])
    row = get_inbetween_job(studio, job["job"]["id"])["frames"][0]
    Path(row["output_path"]).write_bytes(PNG + b"tampered")

    with pytest.raises(InbetweenError, match="SHA-256"):
        approve_inbetween_frame(studio, job["job"]["id"], row["frame_no"])
    assert studio.db.one(
        "SELECT id FROM frames WHERE shot_id=? AND frame_no=?",
        (shot["id"], row["frame_no"]),
    ) is None



def test_approval_rejects_output_path_outside_job_workspace(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    job_id = job["job"]["id"]
    run_inbetween_job(studio, job_id)
    outside = tmp_path / "outside.png"
    outside.write_bytes(PNG)
    import hashlib
    digest = hashlib.sha256(PNG).hexdigest()
    with studio.db.connect() as con:
        con.execute(
            """UPDATE inbetween_job_frames
               SET output_path=?,output_sha256=? WHERE job_id=? AND frame_no=2""",
            (str(outside), digest, job_id),
        )
    with pytest.raises(InbetweenError, match="escaped"):
        approve_inbetween_frame(studio, job_id, 2)
    assert studio.db.one(
        "SELECT id FROM frames WHERE shot_id=? AND frame_no=2", (shot["id"],)
    ) is None


def test_approval_rejects_tampered_metadata_sidecar(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    run_inbetween_job(studio, job["job"]["id"])
    row = get_inbetween_job(studio, job["job"]["id"])["frames"][0]
    Path(row["metadata_path"]).write_text("{}", encoding="utf-8")
    with pytest.raises(InbetweenError, match="metadata"):
        approve_inbetween_frame(studio, job["job"]["id"], row["frame_no"])
    assert studio.db.one(
        "SELECT id FROM frames WHERE shot_id=? AND frame_no=?",
        (shot["id"], row["frame_no"]),
    ) is None


def test_keyframe_changed_during_provider_call_blocks_and_discards_output(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)

    class MutatingProvider(FakeImageProvider):
        def generate_image(self, prompt, reference_images, config=None):
            self.calls.append((prompt, reference_images, config))
            first.write_bytes(PNG + b"mutated-during-request")
            return GeneratedImage(
                data=PNG,
                mime_type="image/png",
                provider="fake-image-provider",
                model=self.model,
                request_id="fake-request-race",
            )

    provider = MutatingProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    result = run_inbetween_job(studio, job["job"]["id"], max_frames=1)

    assert result["job"]["status"] == "BLOCKED"
    assert result["frames"][0]["status"] == "PENDING"
    assert provider.calls
    assert list(Path(result["job"]["output_dir"]).glob("frame_*")) == []


def test_retry_preserves_pending_cancellation_after_runner_crash(tmp_path, monkeypatch):
    studio, project, shot, first, last = make_studio(tmp_path)
    provider = FakeImageProvider()
    patch_provider(monkeypatch, provider)
    job = create_inbetween_job(studio, shot["id"], 1, 4, "Interpolate.")
    job_id = job["job"]["id"]

    with studio.db.connect() as con:
        con.execute(
            "UPDATE inbetween_jobs SET status='RUNNING',cancel_requested=1 WHERE id=?",
            (job_id,),
        )
        con.execute(
            "UPDATE inbetween_job_frames SET status='RUNNING' WHERE job_id=? AND frame_no=2",
            (job_id,),
        )

    result = retry_inbetween_job(studio, job_id, frame_no=2)
    assert result["job"]["status"] == "CANCELLED"
    assert result["job"]["cancel_requested"] == 1
    assert result["frames"][0]["status"] == "CANCELLED"
    assert provider.calls == []
