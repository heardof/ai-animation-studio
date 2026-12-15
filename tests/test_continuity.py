from pathlib import Path

import pytest

from studio.continuity import ContinuityAuditError, audit_shot_continuity
from studio.core import Studio


def _studio(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("Continuity")
    shot = studio.create_shot(project["id"], "Walk cycle", 1, frame_start=1, frame_end=4)
    return studio, shot


def _image(path, color, size=(64, 64)):
    Image = pytest.importorskip("PIL.Image")
    Image.new("RGB", size, color).save(path)
    return path


def _register(studio, shot, frame_no, path, dimensions=(64, 64)):
    studio.add_frame(shot["id"], frame_no, path, *dimensions)


def test_audit_flags_identical_adjacent_frames_as_duplicate_candidates(tmp_path):
    studio, shot = _studio(tmp_path)
    first = _image(tmp_path / "1.png", (40, 80, 120))
    second = _image(tmp_path / "2.png", (40, 80, 120))
    _register(studio, shot, 1, first)
    _register(studio, shot, 2, second)

    report = audit_shot_continuity(studio, shot["id"])
    assert report["status"] == "REVIEW_REQUIRED"
    assert report["duplicate_candidates"][0]["from_frame"] == 1
    assert report["duplicate_candidates"][0]["phash_distance"] == 0
    assert report["read_only"] is True
    assert report["frame_details"][0]["width"] == 64


def test_audit_flags_large_adjacent_visual_change(tmp_path):
    studio, shot = _studio(tmp_path)
    first = _image(tmp_path / "1.png", (0, 0, 0))
    second = _image(tmp_path / "2.png", (255, 255, 255))
    _register(studio, shot, 1, first)
    _register(studio, shot, 2, second)

    report = audit_shot_continuity(studio, shot["id"], abrupt_threshold=0.3)
    assert len(report["abrupt_change_candidates"]) == 1
    assert report["abrupt_change_candidates"][0]["normalized_pixel_mae"] == 1.0


def test_audit_reports_missing_frames_and_registered_dimension_mismatch(tmp_path):
    studio, shot = _studio(tmp_path)
    frame = _image(tmp_path / "1.png", (20, 20, 20), (80, 64))
    _register(studio, shot, 1, frame, dimensions=(64, 64))

    report = audit_shot_continuity(studio, shot["id"])
    assert report["missing_frame_numbers"] == [2, 3, 4]
    assert report["dimension_mismatch_frames"] == [1]
    assert "MISSING_FRAMES" in report["flags"]
    assert "DIMENSION_MISMATCH" in report["flags"]


@pytest.mark.parametrize("distance", [-1, 17, True, 1.5])
def test_audit_rejects_invalid_duplicate_threshold(tmp_path, distance):
    studio, shot = _studio(tmp_path)
    with pytest.raises(ContinuityAuditError, match="duplicate_distance"):
        audit_shot_continuity(studio, shot["id"], duplicate_distance=distance)


@pytest.mark.parametrize("threshold", [0.0, 1.1, float("nan"), float("inf"), True])
def test_audit_rejects_invalid_abrupt_threshold(tmp_path, threshold):
    studio, shot = _studio(tmp_path)
    with pytest.raises(ContinuityAuditError, match="abrupt_threshold"):
        audit_shot_continuity(studio, shot["id"], abrupt_threshold=threshold)


def test_audit_rejects_symlink_frame_path(tmp_path):
    studio, shot = _studio(tmp_path)
    original = _image(tmp_path / "original.png", (10, 20, 30))
    link = tmp_path / "linked.png"
    try:
        link.symlink_to(original)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this runner")
    _register(studio, shot, 1, link)
    # Studio.add_frame resolves paths at registration time; restore the link path
    # in the row to exercise the audit's own no-symlink policy.
    with studio.db.connect() as con:
        con.execute("UPDATE frames SET path=? WHERE shot_id=? AND frame_no=1",
                    (str(link), shot["id"]))
    with pytest.raises(ContinuityAuditError, match="Symbolic-link"):
        audit_shot_continuity(studio, shot["id"])


def test_audit_rejects_invalid_image_payload(tmp_path):
    studio, shot = _studio(tmp_path)
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    _register(studio, shot, 1, bad)
    with pytest.raises(ContinuityAuditError, match="Cannot decode"):
        audit_shot_continuity(studio, shot["id"])


def test_audit_rejects_missing_shot_and_empty_shot(tmp_path):
    studio, shot = _studio(tmp_path)
    with pytest.raises(ContinuityAuditError, match="Shot not found"):
        audit_shot_continuity(studio, "missing")
    with pytest.raises(ContinuityAuditError, match="no registered frames"):
        audit_shot_continuity(studio, shot["id"])


def test_cli_exposes_shot_continuity_audit_command(tmp_path):
    from studio.cli import build_parser

    args = build_parser().parse_args([
        "--root", str(tmp_path), "shot-continuity-audit", "sht_example",
        "--duplicate-distance", "3", "--abrupt-threshold", "0.35",
    ])
    assert args.command == "shot-continuity-audit"
    assert args.shot_id == "sht_example"
    assert args.duplicate_distance == 3
    assert args.abrupt_threshold == 0.35


def test_audit_flags_isolated_luminance_spike_as_flicker_candidate(tmp_path):
    studio, shot = _studio(tmp_path)
    for frame_no, color in ((1, (0, 0, 0)), (2, (255, 255, 255)), (3, (0, 0, 0))):
        path = _image(tmp_path / ("%s.png" % frame_no), color)
        _register(studio, shot, frame_no, path)
    report = audit_shot_continuity(studio, shot["id"])
    assert len(report["flicker_candidates"]) == 1
    assert report["flicker_candidates"][0]["frame_no"] == 2
    assert "POSSIBLE_TEMPORAL_LUMINANCE_FLICKER" in report["flags"]


def test_audit_does_not_flag_gradual_luminance_ramp_as_flicker(tmp_path):
    studio, shot = _studio(tmp_path)
    for frame_no, value in ((1, 0), (2, 64), (3, 128), (4, 192)):
        path = _image(tmp_path / ("%s.png" % frame_no), (value, value, value))
        _register(studio, shot, frame_no, path)
    report = audit_shot_continuity(studio, shot["id"], abrupt_threshold=0.9)
    assert report["flicker_candidates"] == []


@pytest.mark.parametrize("threshold", [0.0, 0.81, float("nan"), float("inf"), True])
def test_audit_rejects_invalid_flicker_threshold(tmp_path, threshold):
    studio, shot = _studio(tmp_path)
    with pytest.raises(ContinuityAuditError, match="flicker_threshold"):
        audit_shot_continuity(studio, shot["id"], flicker_threshold=threshold)


def test_cli_exposes_flicker_threshold_for_quality_commands(tmp_path):
    from studio.cli import build_parser
    for command in ("shot-continuity-audit", "quality-review-create"):
        args = build_parser().parse_args([
            "--root", str(tmp_path), command, "sht_example",
            "--flicker-threshold", "0.25",
        ])
        assert args.flicker_threshold == 0.25


def test_audit_flags_chroma_drift_with_similar_luminance(tmp_path):
    studio, shot = _studio(tmp_path)
    first = _image(tmp_path / "1.png", (255, 0, 0))
    # Pillow grayscale luminance is close to red's for this green value.
    second = _image(tmp_path / "2.png", (0, 109, 0))
    _register(studio, shot, 1, first)
    _register(studio, shot, 2, second)
    report = audit_shot_continuity(studio, shot["id"], abrupt_threshold=0.9)
    assert len(report["color_drift_candidates"]) == 1
    assert report["color_drift_candidates"][0]["normalized_chroma_delta"] >= 0.18
    assert "POSSIBLE_COLOR_DRIFT" in report["flags"]


def test_audit_does_not_flag_neutral_gray_brightness_change_as_color_drift(tmp_path):
    studio, shot = _studio(tmp_path)
    _register(studio, shot, 1, _image(tmp_path / "1.png", (30, 30, 30)))
    _register(studio, shot, 2, _image(tmp_path / "2.png", (180, 180, 180)))
    report = audit_shot_continuity(studio, shot["id"], abrupt_threshold=0.9)
    assert report["color_drift_candidates"] == []


def test_audit_flags_localized_three_frame_luminance_spike(tmp_path):
    Image = pytest.importorskip("PIL.Image")
    ImageDraw = pytest.importorskip("PIL.ImageDraw")
    studio, shot = _studio(tmp_path)
    first = Image.new("RGB", (64, 64), (80, 80, 80))
    center = Image.new("RGB", (64, 64), (80, 80, 80))
    ImageDraw.Draw(center).rectangle((0, 0, 15, 15), fill=(255, 255, 255))
    last = Image.new("RGB", (64, 64), (80, 80, 80))
    for frame_no, image in ((1, first), (2, center), (3, last)):
        path = tmp_path / ("%s.png" % frame_no)
        image.save(path)
        _register(studio, shot, frame_no, path)
    report = audit_shot_continuity(studio, shot["id"])
    assert len(report["local_flicker_candidates"]) == 1
    assert report["local_flicker_candidates"][0]["affected_tile_count"] < 8
    assert "POSSIBLE_LOCALIZED_FLICKER" in report["flags"]


@pytest.mark.parametrize("field,threshold", [
    ("color_drift_threshold", 0.0), ("color_drift_threshold", 0.81),
    ("local_flicker_threshold", 0.0), ("local_flicker_threshold", 0.81),
    ("color_drift_threshold", float("nan")), ("local_flicker_threshold", True),
])
def test_audit_rejects_invalid_color_and_local_flicker_thresholds(tmp_path, field, threshold):
    studio, shot = _studio(tmp_path)
    with pytest.raises(ContinuityAuditError, match=field):
        audit_shot_continuity(studio, shot["id"], **{field: threshold})


def test_cli_exposes_color_and_local_flicker_thresholds(tmp_path):
    from studio.cli import build_parser
    for command in ("shot-continuity-audit", "quality-review-create"):
        args = build_parser().parse_args([
            "--root", str(tmp_path), command, "sht_example",
            "--color-drift-threshold", "0.24",
            "--local-flicker-threshold", "0.31",
        ])
        assert args.color_drift_threshold == 0.24
        assert args.local_flicker_threshold == 0.31
