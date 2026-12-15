import math

import pytest

from studio.core import Studio
from studio.reference_assets import add_reference_asset, set_reference_asset_status
from studio.shot_references import bind_shot_reference
from studio.visual_descriptors import (
    ColorLayoutDescriptor, VisualDescriptorError,
    audit_shot_reference_similarity,
)
from studio.quality_review import create_visual_quality_review, list_quality_reviews
from studio.cli import build_parser


Image = pytest.importorskip("PIL.Image")


def _workspace(tmp_path, reference_color=(0, 0, 0), frame_color=(255, 0, 0),
               category="character"):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("visual descriptor project")
    shot = studio.create_shot(project["id"], "Character close-up", 1,
                              frame_start=1, frame_end=1)
    reference_source = tmp_path / "reference.png"
    frame_source = tmp_path / "frame.png"
    Image.new("RGB", (48, 48), reference_color).save(reference_source)
    Image.new("RGB", (48, 48), frame_color).save(frame_source)
    asset = add_reference_asset(
        studio, project["id"], category, "Reference", reference_source
    )["asset"]
    set_reference_asset_status(studio, asset["id"], "APPROVED")
    bind_shot_reference(studio, shot["id"], asset["id"], is_primary=True)
    studio.add_frame(shot["id"], 1, frame_source, 48, 48)
    return studio, project, shot, asset, frame_source


def test_color_layout_descriptor_is_stable_and_normalized(tmp_path):
    source = tmp_path / "sample.png"
    Image.new("RGB", (40, 30), (128, 64, 32)).save(source)
    descriptor = ColorLayoutDescriptor()
    one = descriptor.describe(source)
    two = descriptor.describe(source)
    assert one == two
    assert len(one) == 72
    assert all(0.0 <= value <= 1.0 for value in one)


def test_visual_audit_detects_appearance_difference_against_approved_reference(tmp_path):
    studio, _, shot, asset, _ = _workspace(tmp_path)
    report = audit_shot_reference_similarity(studio, shot["id"], threshold=0.05)
    assert report["reference_count"] == 1
    assert report["frame_count"] == 1
    assert len(report["candidates"]) == 1
    candidate = report["candidates"][0]
    assert candidate["category"] == "POSSIBLE_CHARACTER_APPEARANCE_DRIFT"
    assert candidate["reference_id"] == asset["id"]
    assert candidate["descriptor_provider"] == "builtin-color-layout"
    assert candidate["normalized_distance"] > 0.05
    assert report["automated_decision"] is False


def test_identical_reference_and_frame_do_not_create_candidate(tmp_path):
    studio, _, shot, _, _ = _workspace(
        tmp_path, reference_color=(30, 80, 140), frame_color=(30, 80, 140)
    )
    report = audit_shot_reference_similarity(studio, shot["id"], threshold=0.01)
    assert report["candidates"] == []


def test_visual_findings_are_deduplicated_and_human_review_only(tmp_path):
    studio, _, shot, _, _ = _workspace(tmp_path)
    first = create_visual_quality_review(studio, shot["id"], threshold=0.05)
    second = create_visual_quality_review(studio, shot["id"], threshold=0.05)
    findings = [item for item in list_quality_reviews(studio, shot["id"])
                if item["category"] == "POSSIBLE_CHARACTER_APPEARANCE_DRIFT"]
    assert first["created_count"] == 1
    assert second["created_count"] == 0
    assert len(findings) == 1
    assert findings[0]["status"] == "OPEN"
    assert findings[0]["detector"] == "builtin-color-layout-v1"
    assert findings[0]["evidence"]["comparison"] == "mean_absolute_descriptor_distance"
    assert first["automated_decision"] is False


def test_visual_audit_rejects_tampered_reference_hash(tmp_path):
    studio, _, shot, asset, _ = _workspace(tmp_path)
    stored = studio.db.one(
        "SELECT stored_path FROM reference_assets WHERE id=?", (asset["id"],)
    )["stored_path"]
    with open(stored, "ab") as stream:
        stream.write(b"tamper")
    with pytest.raises(VisualDescriptorError, match="size changed"):
        audit_shot_reference_similarity(studio, shot["id"])


@pytest.mark.parametrize("threshold", [-0.1, 1.1, float("nan"), float("inf"), True])
def test_visual_threshold_validation(tmp_path, threshold):
    studio, _, shot, _, _ = _workspace(tmp_path)
    with pytest.raises(VisualDescriptorError, match="threshold"):
        audit_shot_reference_similarity(studio, shot["id"], threshold=threshold)


@pytest.mark.parametrize("max_frames", [0, 5001, True, 1.5])
def test_visual_max_frame_validation(tmp_path, max_frames):
    studio, _, shot, _, _ = _workspace(tmp_path)
    with pytest.raises(VisualDescriptorError, match="max_frames"):
        audit_shot_reference_similarity(studio, shot["id"], max_frames=max_frames)


def test_visual_audit_includes_approved_scene_environment_reference(tmp_path):
    studio, _, shot, asset, _ = _workspace(tmp_path, category="scene")
    report = audit_shot_reference_similarity(studio, shot["id"], threshold=0.05)
    assert report["reference_count"] == 1
    assert len(report["candidates"]) == 1
    candidate = report["candidates"][0]
    assert candidate["category"] == "POSSIBLE_SCENE_ENVIRONMENT_DRIFT"
    assert candidate["reference_usage"] == "environment"
    assert candidate["reference_id"] == asset["id"]


def test_archived_scene_environment_reference_is_not_used(tmp_path):
    studio, _, shot, asset, _ = _workspace(tmp_path, category="scene")
    set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    report = audit_shot_reference_similarity(studio, shot["id"])
    assert report["reference_count"] == 0
    assert report["candidates"] == []


def test_environment_audit_uses_only_primary_reference_for_its_usage(tmp_path):
    studio, _, shot, primary, _ = _workspace(tmp_path, category="scene")
    supporting_source = tmp_path / "supporting-scene.png"
    Image.new("RGB", (48, 48), (32, 64, 96)).save(supporting_source)
    supporting = add_reference_asset(
        studio, shot["project_id"], "scene", "Supporting scene", supporting_source
    )["asset"]
    set_reference_asset_status(studio, supporting["id"], "APPROVED")
    bind_shot_reference(
        studio, shot["id"], supporting["id"], usage="environment",
        is_primary=False, weight=10
    )
    report = audit_shot_reference_similarity(studio, shot["id"], threshold=0.05)
    assert report["reference_count"] == 1
    assert report["candidates"][0]["reference_id"] == primary["id"]


def test_environment_drift_is_a_deduplicated_human_review_candidate(tmp_path):
    studio, _, shot, _, _ = _workspace(tmp_path, category="scene")
    first = create_visual_quality_review(studio, shot["id"], threshold=0.05)
    second = create_visual_quality_review(studio, shot["id"], threshold=0.05)
    findings = [
        item for item in list_quality_reviews(studio, shot["id"])
        if item["category"] == "POSSIBLE_SCENE_ENVIRONMENT_DRIFT"
    ]
    assert first["created_count"] == 1
    assert second["created_count"] == 0
    assert len(findings) == 1
    assert findings[0]["status"] == "OPEN"
    assert findings[0]["evidence"]["reference_usage"] == "environment"
    assert findings[0]["detector"] == "builtin-color-layout-v1"
    assert first["automated_decision"] is False


def test_visual_review_cli_arguments_are_available():
    args = build_parser().parse_args([
        "quality-review-visual-create", "shot-123",
        "--threshold", "0.3", "--max-frames", "120"
    ])
    assert args.command == "quality-review-visual-create"
    assert args.threshold == 0.3
    assert args.max_frames == 120


def test_custom_descriptor_provider_can_be_injected(tmp_path):
    studio, _, shot, _, _ = _workspace(tmp_path)

    class FakeEmbedding:
        name = "mock-embedding"
        version = "test-1"

        def describe(self, image_path):
            return [1.0, 0.0, 0.0] if image_path.name == "frame.png" else [0.0, 0.0, 0.0]

    report = audit_shot_reference_similarity(
        studio, shot["id"], threshold=0.1, provider=FakeEmbedding()
    )
    assert report["provider"] == "mock-embedding"
    assert report["provider_version"] == "test-1"
    assert report["candidates"][0]["normalized_distance"] == pytest.approx(1.0 / 3.0)


def test_custom_descriptor_provider_rejects_non_finite_features(tmp_path):
    studio, _, shot, _, _ = _workspace(tmp_path)

    class InvalidEmbedding:
        name = "invalid-provider"
        version = "test-1"

        def describe(self, image_path):
            return [float("nan")]

    with pytest.raises(VisualDescriptorError, match="finite"):
        audit_shot_reference_similarity(
            studio, shot["id"], threshold=0.1, provider=InvalidEmbedding()
        )
