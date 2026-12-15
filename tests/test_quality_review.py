import pytest

from studio.core import Studio
from studio.quality_review import (
    QualityReviewError, create_quality_review, list_quality_reviews,
    review_quality_finding, quality_review_history,
)


def _studio(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("Review queue")
    shot = studio.create_shot(project["id"], "Test shot", 1, frame_start=1, frame_end=3)
    Image = pytest.importorskip("PIL.Image")
    for frame_no, color in ((1, (0, 0, 0)), (2, (0, 0, 0))):
        path = tmp_path / ("%s.png" % frame_no)
        Image.new("RGB", (32, 32), color).save(path)
        studio.add_frame(shot["id"], frame_no, path, 32, 32)
    return studio, shot


def test_review_queue_creates_deduplicated_candidates_and_keeps_frames_unchanged(tmp_path):
    studio, shot = _studio(tmp_path)
    first = create_quality_review(studio, shot["id"])
    second = create_quality_review(studio, shot["id"])
    assert first["created_count"] >= 1
    assert second["created_count"] == 0
    assert first["automated_decision"] is False
    assert studio.db.one("SELECT COUNT(*) AS n FROM frames WHERE shot_id=?",
                         (shot["id"],))["n"] == 2
    assert all(item["status"] == "OPEN" for item in list_quality_reviews(studio, shot["id"]))


def test_review_requires_reviewer_and_rejection_or_waiver_note(tmp_path):
    studio, shot = _studio(tmp_path)
    result = create_quality_review(studio, shot["id"])
    finding_id = result["findings"][0]["id"]
    with pytest.raises(QualityReviewError, match="reviewer"):
        review_quality_finding(studio, finding_id, "ACCEPTED", "")
    with pytest.raises(QualityReviewError, match="note is required"):
        review_quality_finding(studio, finding_id, "REJECTED", "animator")
    with pytest.raises(QualityReviewError, match="note is required"):
        review_quality_finding(studio, finding_id, "WAIVED", "animator")
    reviewed = review_quality_finding(studio, finding_id, "REJECTED",
                                      "animator", "Intentional held frame")
    assert reviewed["status"] == "REJECTED"
    assert len(quality_review_history(studio, finding_id)) == 2
    with pytest.raises(QualityReviewError, match="Only OPEN"):
        review_quality_finding(studio, finding_id, "ACCEPTED", "lead")


def test_review_supports_accept_resolve_and_filters(tmp_path):
    studio, shot = _studio(tmp_path)
    result = create_quality_review(studio, shot["id"])
    finding_id = result["findings"][0]["id"]
    review_quality_finding(studio, finding_id, "ACCEPTED", "lead")
    assert list_quality_reviews(studio, shot["id"], "ACCEPTED")[0]["id"] == finding_id
    open_findings = list_quality_reviews(studio, shot["id"], "OPEN")
    assert all(item["id"] != finding_id for item in open_findings)
    assert all(item["status"] == "OPEN" for item in open_findings)


def test_review_rejects_invalid_decision_and_unknown_finding(tmp_path):
    studio, shot = _studio(tmp_path)
    with pytest.raises(QualityReviewError, match="decision"):
        review_quality_finding(studio, "missing", "MAYBE", "lead")
    with pytest.raises(QualityReviewError, match="not found"):
        review_quality_finding(studio, "missing", "ACCEPTED", "lead")


def test_review_event_history_is_append_only(tmp_path):
    studio, shot = _studio(tmp_path)
    result = create_quality_review(studio, shot["id"])
    finding_id = result["findings"][0]["id"]
    event_id = quality_review_history(studio, finding_id)[0]["id"]
    with studio.db.connect() as con:
        with pytest.raises(Exception, match="append-only"):
            con.execute("UPDATE quality_review_events SET actor='tampered' WHERE id=?",
                        (event_id,))
    with studio.db.connect() as con:
        with pytest.raises(Exception, match="append-only"):
            con.execute("DELETE FROM quality_review_events WHERE id=?", (event_id,))


def test_flicker_audit_candidate_enters_human_review_queue(tmp_path):
    studio, shot = _studio(tmp_path)
    Image = pytest.importorskip("PIL.Image")
    for frame_no, color in ((1, (0, 0, 0)), (2, (255, 255, 255)), (3, (0, 0, 0))):
        path = tmp_path / ("%s.png" % frame_no)
        Image.new("RGB", (32, 32), color).save(path)
        if frame_no == 3:
            studio.add_frame(shot["id"], frame_no, path, 32, 32)
    result = create_quality_review(studio, shot["id"])
    findings = [x for x in list_quality_reviews(studio, shot["id"])
                if x["category"] == "POSSIBLE_LUMINANCE_FLICKER"]
    assert len(findings) == 1
    assert findings[0]["frame_start"] == 1
    assert findings[0]["frame_end"] == 3
    assert result["automated_decision"] is False


def test_color_and_local_flicker_findings_enter_human_review_queue(tmp_path):
    studio, shot = _studio(tmp_path)
    Image = pytest.importorskip("PIL.Image")
    ImageDraw = pytest.importorskip("PIL.ImageDraw")
    # Frame 1 and 2 form a near-equal-luminance color shift.
    one = Image.new("RGB", (32, 32), (255, 0, 0))
    two = Image.new("RGB", (32, 32), (0, 109, 0))
    # Use a third frame to make a local transient region in a stable background.
    three = Image.new("RGB", (32, 32), (80, 80, 80))
    ImageDraw.Draw(two).rectangle((0, 0, 7, 7), fill=(255, 255, 255))
    paths = {}
    for frame_no, image in ((1, one), (2, two), (3, three)):
        path = tmp_path / ("review-%s.png" % frame_no)
        image.save(path)
        paths[frame_no] = path
    with studio.db.connect() as con:
        con.execute("UPDATE frames SET path=? WHERE shot_id=? AND frame_no=1",
                    (str(paths[1]), shot["id"]))
        con.execute("UPDATE frames SET path=? WHERE shot_id=? AND frame_no=2",
                    (str(paths[2]), shot["id"]))
    studio.add_frame(shot["id"], 3, paths[3], 32, 32)
    result = create_quality_review(studio, shot["id"], abrupt_threshold=0.95)
    categories = {x["category"] for x in list_quality_reviews(studio, shot["id"])}
    assert "POSSIBLE_COLOR_DRIFT" in categories
    color_finding = next(x for x in list_quality_reviews(studio, shot["id"])
                         if x["category"] == "POSSIBLE_COLOR_DRIFT")
    assert color_finding["detector"] == "continuity-v3"
    history = quality_review_history(studio, color_finding["id"])
    assert '"detector":"continuity-v3"' in history[0]["details_json"]
    assert result["automated_decision"] is False
