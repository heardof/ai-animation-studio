import json

import pytest

from studio.core import Studio
from studio.cli import build_parser
from studio.pose_keypoints import (
    JSONSidecarPoseProvider, PoseKeypointError, audit_shot_pose_consistency,
    validate_pose_result,
)
from studio.quality_review import create_pose_quality_review, list_quality_reviews


def _pose(x_offset=0.0, model="mock-pose-v1"):
    return {
        "schema_version": 1, "provider": "mock", "model": model,
        "keypoints": [
            {"name": "nose", "x": 0.5 + x_offset, "y": 0.1},
            {"name": "left_shoulder", "x": 0.4 + x_offset, "y": 0.3},
            {"name": "right_shoulder", "x": 0.6 + x_offset, "y": 0.3},
            {"name": "left_hip", "x": 0.43 + x_offset, "y": 0.6},
        ],
    }


class MockPoseProvider:
    name = "mock-pose"
    version = "test-1"

    def __init__(self, offsets):
        self.offsets = iter(offsets)

    def describe(self, image_path):
        return _pose(next(self.offsets))


def _studio(tmp_path):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("pose review")
    shot = studio.create_shot(project["id"], "pose", 1, frame_start=1, frame_end=3)
    for number in range(1, 4):
        path = tmp_path / ("frame-%s.png" % number)
        path.write_bytes(("frame-%s" % number).encode("ascii"))
        studio.add_frame(shot["id"], number, path, 16, 16)
    return studio, shot


def test_pose_schema_accepts_normalized_landmarks():
    result = validate_pose_result(_pose())
    assert result["keypoints"]["nose"]["x"] == 0.5


@pytest.mark.parametrize("point", [
    {"name": "nose", "x": True, "y": 0.5},
    {"name": "nose", "x": float("nan"), "y": 0.5},
    {"name": "nose", "x": 1.1, "y": 0.5},
    {"name": "nose", "x": 0.5, "y": 0.5, "confidence": 1.1},
])
def test_pose_schema_rejects_invalid_coordinates_and_confidence(point):
    result = _pose()
    result["keypoints"] = [point, {"name": "left", "x": 0.2, "y": 0.3},
                           {"name": "right", "x": 0.8, "y": 0.3}]
    with pytest.raises(PoseKeypointError):
        validate_pose_result(result)


def test_pose_schema_rejects_duplicate_keypoints():
    result = _pose()
    result["keypoints"].append(dict(result["keypoints"][0]))
    with pytest.raises(PoseKeypointError, match="unique"):
        validate_pose_result(result)


def test_json_sidecar_provider_reads_and_validates(tmp_path):
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"frame")
    (tmp_path / "frame.png.pose.json").write_text(json.dumps(_pose()), encoding="utf-8")
    result = JSONSidecarPoseProvider().describe(frame)
    assert result["provider"] == "mock"
    assert len(result["keypoints"]) == 4


def test_pose_audit_detects_outlier_and_preserves_read_only_result(tmp_path):
    studio, shot = _studio(tmp_path)
    report = audit_shot_pose_consistency(
        studio, shot["id"], threshold=0.03,
        provider=MockPoseProvider([0.0, 0.0, 0.4]),
    )
    assert [item["frame_no"] for item in report["candidates"]] == [3]
    assert report["candidates"][0]["category"] == "POSSIBLE_POSE_DEVIATION"
    assert report["automated_decision"] is False


def test_pose_review_persists_and_deduplicates_candidates(tmp_path):
    studio, shot = _studio(tmp_path)
    provider = MockPoseProvider([0.0, 0.0, 0.4])
    first = create_pose_quality_review(studio, shot["id"], threshold=0.03, provider=provider)
    second = create_pose_quality_review(
        studio, shot["id"], threshold=0.03, provider=MockPoseProvider([0.0, 0.0, 0.4])
    )
    findings = [x for x in list_quality_reviews(studio, shot["id"])
                if x["category"] == "POSSIBLE_POSE_DEVIATION"]
    assert first["created_count"] == 1
    assert second["created_count"] == 0
    assert len(findings) == 1
    assert findings[0]["status"] == "OPEN"
    assert findings[0]["evidence"]["model"] == "mock-pose-v1"


def test_pose_audit_requires_two_frames_and_valid_threshold(tmp_path):
    studio, shot = _studio(tmp_path)
    with pytest.raises(PoseKeypointError, match="threshold"):
        audit_shot_pose_consistency(studio, shot["id"], threshold=True)
    with pytest.raises(PoseKeypointError, match="max_frames"):
        audit_shot_pose_consistency(studio, shot["id"], max_frames=1)


def test_pose_schema_rejects_boolean_schema_version():
    result = _pose()
    result["schema_version"] = True
    with pytest.raises(PoseKeypointError, match="schema_version"):
        validate_pose_result(result)


def test_pose_audit_rejects_provider_result_over_size_limit(tmp_path):
    class OversizedProvider(MockPoseProvider):
        def describe(self, image_path):
            result = _pose()
            result["unexpected"] = "x" * (1024 * 1024 + 10)
            return result

    studio, shot = _studio(tmp_path)
    with pytest.raises(PoseKeypointError, match="1 MiB"):
        audit_shot_pose_consistency(studio, shot["id"], provider=OversizedProvider([0, 0, 0]))


def test_pose_audit_rejects_provider_model_identity_changes(tmp_path):
    class ChangingProvider(MockPoseProvider):
        def __init__(self):
            self.results = iter([_pose(model="one"), _pose(model="two"), _pose(model="one")])

        def describe(self, image_path):
            return next(self.results)

    studio, shot = _studio(tmp_path)
    with pytest.raises(PoseKeypointError, match="identity changed"):
        audit_shot_pose_consistency(studio, shot["id"], provider=ChangingProvider())



def test_pose_schema_rejects_unrepresentably_large_coordinates():
    result = _pose()
    result["keypoints"][0]["x"] = 10 ** 10000
    with pytest.raises(PoseKeypointError, match="finite"):
        validate_pose_result(result)


def test_pose_schema_rejects_unrepresentably_large_confidence():
    result = _pose()
    result["keypoints"][0]["confidence"] = 10 ** 10000
    with pytest.raises(PoseKeypointError, match="confidence"):
        validate_pose_result(result)



def test_pose_review_cli_command_is_registered():
    args = build_parser().parse_args([
        "--root", ".", "quality-review-pose-create", "shot-123",
        "--threshold", "0.08", "--max-frames", "120",
    ])
    assert args.command == "quality-review-pose-create"
    assert args.shot_id == "shot-123"
    assert args.threshold == 0.08
    assert args.max_frames == 120
