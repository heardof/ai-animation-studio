import hashlib
import json

import pytest

Image = pytest.importorskip("PIL.Image")

from studio.core import Studio
from studio.pose_audit import PoseAuditError, audit_shot_pose_continuity
from studio.quality_review import create_pose_quality_review, list_quality_reviews
from studio.cli import build_parser


def _sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _points(x):
    return {
        "nose": {"x": x, "y": 0.15, "confidence": 0.95},
        "left_shoulder": {"x": x - 0.05, "y": 0.30, "confidence": 0.9},
        "right_shoulder": {"x": x + 0.05, "y": 0.30, "confidence": 0.9},
        "hip": {"x": x, "y": 0.60, "confidence": 0.9},
    }


def _write_sidecar(image_path, x, model_version="pose-v1", provider="mock-pose"):
    payload = {
        "schema_version": 1,
        "provider": provider,
        "model_version": model_version,
        "frame_sha256": _sha256(image_path),
        "keypoints": _points(x),
    }
    sidecar = image_path.with_name(image_path.name + ".pose.json")
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    return sidecar


def _workspace(tmp_path, positions=(0.2, 0.8, 0.8), missing=()):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("pose continuity project")
    shot = studio.create_shot(project["id"], "Pose test", 1, frame_start=1, frame_end=3)
    frame_paths = []
    for number, x in enumerate(positions, 1):
        path = tmp_path / ("frame_%d.png" % number)
        Image.new("RGB", (32, 32), (number * 30, 80, 120)).save(path)
        studio.add_frame(shot["id"], number, path, 32, 32)
        frame_paths.append(path)
        if number not in missing:
            _write_sidecar(path, x)
    return studio, project, shot, frame_paths


def test_pose_audit_detects_adjacent_keypoint_discontinuity(tmp_path):
    studio, _, shot, _ = _workspace(tmp_path)
    report = audit_shot_pose_continuity(
        studio, shot["id"], jump_threshold=0.2, min_common_keypoints=4
    )
    jumps = [item for item in report["candidates"]
             if item["category"] == "POSSIBLE_POSE_DISCONTINUITY"]
    assert len(jumps) == 1
    assert jumps[0]["from_frame"] == 1
    assert jumps[0]["to_frame"] == 2
    assert jumps[0]["common_keypoints"] == 4
    assert jumps[0]["normalized_mean_displacement"] > 0.2
    assert report["automated_decision"] is False


def test_pose_audit_detects_three_frame_pose_jitter(tmp_path):
    studio, _, shot, _ = _workspace(tmp_path, positions=(0.2, 0.8, 0.2))
    report = audit_shot_pose_continuity(
        studio, shot["id"], jump_threshold=1.0, jitter_threshold=0.1
    )
    jitter = [item for item in report["candidates"]
              if item["category"] == "POSSIBLE_POSE_JITTER"]
    assert len(jitter) == 1
    assert jitter[0]["frame_no"] == 2
    assert jitter[0]["from_frame"] == 1
    assert jitter[0]["to_frame"] == 3


def test_pose_audit_reports_missing_sidecars_and_skips_gapped_pairs(tmp_path):
    studio, _, shot, _ = _workspace(tmp_path, positions=(0.2, 0.8, 0.8), missing=(2,))
    report = audit_shot_pose_continuity(studio, shot["id"], jump_threshold=0.1)
    assert report["annotated_frame_count"] == 2
    assert report["missing_sidecar_frames"] == [2]
    assert report["candidates"] == []


def test_pose_audit_without_sidecars_returns_actionable_note(tmp_path):
    studio, _, shot, _ = _workspace(tmp_path, missing=(1, 2, 3))
    report = audit_shot_pose_continuity(studio, shot["id"])
    assert report["provider"] == "none"
    assert report["annotated_frame_count"] == 0
    assert report["missing_sidecar_frames"] == [1, 2, 3]
    assert "pose.json" in report["note"]


def test_pose_audit_rejects_sidecar_when_frame_hash_changes(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    with frames[0].open("ab") as stream:
        stream.write(b"changed")
    with pytest.raises(PoseAuditError, match="frame_sha256 does not match"):
        audit_shot_pose_continuity(studio, shot["id"])


def test_pose_audit_requires_consistent_provider_and_model_version(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    _write_sidecar(frames[1], 0.8, model_version="pose-v2")
    with pytest.raises(PoseAuditError, match="consistent"):
        audit_shot_pose_continuity(studio, shot["id"])


def test_pose_audit_rejects_invalid_keypoint_coordinates(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    sidecar = frames[0].with_name(frames[0].name + ".pose.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["keypoints"]["nose"]["x"] = float("nan")
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PoseAuditError, match="finite"):
        audit_shot_pose_continuity(studio, shot["id"])


@pytest.mark.parametrize("options,field", [
    ({"jump_threshold": -0.1}, "jump_threshold"),
    ({"jitter_threshold": float("nan")}, "jitter_threshold"),
    ({"min_confidence": 1.1}, "min_confidence"),
    ({"min_common_keypoints": 0}, "min_common_keypoints"),
    ({"max_frames": 0}, "max_frames"),
    ({"max_frames": True}, "max_frames"),
])
def test_pose_audit_validates_thresholds_and_limits(tmp_path, options, field):
    studio, _, shot, _ = _workspace(tmp_path)
    with pytest.raises(PoseAuditError, match=field):
        audit_shot_pose_continuity(studio, shot["id"], **options)


def test_pose_findings_are_persisted_and_deduplicated(tmp_path):
    studio, _, shot, _ = _workspace(tmp_path)
    first = create_pose_quality_review(
        studio, shot["id"], jump_threshold=0.2, jitter_threshold=1.0
    )
    second = create_pose_quality_review(
        studio, shot["id"], jump_threshold=0.2, jitter_threshold=1.0
    )
    findings = [item for item in list_quality_reviews(studio, shot["id"])
                if item["category"] == "POSSIBLE_POSE_DISCONTINUITY"]
    assert first["created_count"] == 1
    assert second["created_count"] == 0
    assert len(findings) == 1
    assert findings[0]["status"] == "OPEN"
    assert findings[0]["detector"] == "pose-sidecar-v1"
    assert findings[0]["evidence"]["provider"] == "mock-pose"
    assert first["automated_decision"] is False


def test_pose_audit_cli_commands_are_available():
    audit = build_parser().parse_args([
        "pose-continuity-audit", "shot-1", "--jump-threshold", "0.3",
        "--min-common-keypoints", "5"
    ])
    assert audit.command == "pose-continuity-audit"
    assert audit.jump_threshold == 0.3
    assert audit.min_common_keypoints == 5

    review = build_parser().parse_args([
        "quality-review-pose-create", "shot-1", "--jitter-threshold", "0.2"
    ])
    assert review.command == "quality-review-pose-create"
    assert review.jitter_threshold == 0.2


def test_pose_audit_requires_integer_schema_version(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    sidecar = frames[0].with_name(frames[0].name + ".pose.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["schema_version"] = 1.0
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PoseAuditError, match="integer 1"):
        audit_shot_pose_continuity(studio, shot["id"])



def test_pose_audit_rejects_unrepresentably_large_coordinate(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    sidecar = frames[0].with_name(frames[0].name + ".pose.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["keypoints"]["nose"]["x"] = 10 ** 10000
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PoseAuditError, match="finite"):
        audit_shot_pose_continuity(studio, shot["id"])


def test_pose_audit_rejects_oversized_sidecar(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    sidecar = frames[0].with_name(frames[0].name + ".pose.json")
    sidecar.write_text(" " * (1024 * 1024 + 1), encoding="utf-8")
    with pytest.raises(PoseAuditError, match="1 MiB"):
        audit_shot_pose_continuity(studio, shot["id"])



def test_pose_audit_rejects_unknown_sidecar_fields(tmp_path):
    studio, _, shot, frames = _workspace(tmp_path)
    sidecar = frames[0].with_name(frames[0].name + ".pose.json")
    payload = json.loads(sidecar.read_text(encoding="utf-8"))
    payload["untrusted_extra"] = "not part of schema"
    sidecar.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(PoseAuditError, match="unsupported fields"):
        audit_shot_pose_continuity(studio, shot["id"])
