import json
import struct
from pathlib import Path
import pytest

from studio.core import Studio
from studio.frames import FrameBatchError, inspect_frame_files, import_frame_batch, rollback_frame_batch
from studio.opentoonz import probe_opentoonz


def fake_png(path: Path, width=64, height=64):
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x0dIHDR" + struct.pack(">II", width, height))
    return path


def test_inspect_detects_gap_and_dimensions(tmp_path):
    a = fake_png(tmp_path / "scene_0001.png", 64, 64)
    b = fake_png(tmp_path / "scene_0003.png", 128, 64)
    result = inspect_frame_files([b, a], 1, 3)
    assert result["missing_frame_numbers"] == [2]
    assert result["dimensions_consistent"] is False
    assert result["passed"] is False


def test_inspect_rejects_duplicate_frame_numbers(tmp_path):
    a = fake_png(tmp_path / "a_0001.png")
    b = fake_png(tmp_path / "b_0001.png")
    with pytest.raises(FrameBatchError, match="Duplicate"):
        inspect_frame_files([a, b])


def test_inspect_rejects_non_numbered_and_non_png(tmp_path):
    p = tmp_path / "frame.png"
    p.write_bytes(b"not png")
    with pytest.raises(FrameBatchError):
        inspect_frame_files([p])


def test_import_copies_registers_manifest_and_preserves_sources(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Test")
    shot = studio.create_shot(project["id"], "Shot 1", 1, fps=12, frame_start=1, frame_end=2)
    a = fake_png(tmp_path / "frame_0001.png")
    b = fake_png(tmp_path / "frame_0002.png")
    before = (a.read_bytes(), b.read_bytes())
    result = import_frame_batch(studio, project["id"], shot["id"], [a, b], fps=12)
    assert result["status"] == "IMPORTED"
    assert result["imported_frames"] == 2
    assert (a.read_bytes(), b.read_bytes()) == before
    rows = studio.db.rows("SELECT * FROM frames WHERE shot_id=? ORDER BY frame_no", (shot["id"],))
    assert [x["frame_no"] for x in rows] == [1, 2]
    assert all(Path(x["path"]).is_file() for x in rows)
    assert all(row["asset_id"] for row in rows)
    assets = studio.db.rows("SELECT * FROM assets WHERE shot_id=? ORDER BY path", (shot["id"],))
    assert len(assets) == 2
    assert all(asset["kind"] == "FRAME" and asset["version"] == 1 for asset in assets)
    assert all(asset["sha256"] for asset in assets)
    assert studio.db.one("SELECT COUNT(*) AS n FROM asset_versions WHERE asset_id IN (?,?)",
                         (assets[0]["id"], assets[1]["id"]))["n"] == 2
    manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
    assert manifest["fps"] == 12 and manifest["source_files_preserved"] is True
    assert all(item["asset_id"] for item in manifest["frames"])


def test_import_rejects_incomplete_by_default_and_paused_project(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Test")
    shot = studio.create_shot(project["id"], "Shot 1", 1, frame_start=1, frame_end=2)
    a = fake_png(tmp_path / "frame_0001.png")
    with pytest.raises(FrameBatchError, match="validation failed"):
        import_frame_batch(studio, project["id"], shot["id"], [a])
    studio.set_project_status(project["id"], "PAUSED")
    with pytest.raises(PermissionError):
        import_frame_batch(studio, project["id"], shot["id"], [a], allow_incomplete=True)


def test_import_rejects_duplicate_db_frame(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Test")
    shot = studio.create_shot(project["id"], "Shot 1", 1, frame_start=1, frame_end=1)
    a = fake_png(tmp_path / "frame_0001.png")
    import_frame_batch(studio, project["id"], shot["id"], [a])
    duplicate = import_frame_batch(studio, project["id"], shot["id"], [a])
    assert duplicate["status"] == "ALREADY_IMPORTED"


def test_opentoonz_probe_not_found(monkeypatch):
    monkeypatch.setattr("studio.opentoonz.find_opentoonz", lambda executable=None: None)
    result = probe_opentoonz()
    assert result["status"] == "NOT_FOUND"
    assert result["automation"] == "NOT_IMPLEMENTED"


def test_opentoonz_probe_fake_runner(tmp_path, monkeypatch):
    exe = tmp_path / "opentoonz"
    exe.write_text("placeholder")
    monkeypatch.setattr("studio.opentoonz.find_opentoonz", lambda executable=None: str(exe))
    def fake_run(*args, **kwargs):
        return type("Result", (), {"returncode": 0, "stdout": "OpenToonz 1.7", "stderr": ""})()
    result = probe_opentoonz(runner=fake_run)
    assert result["status"] == "TEST_PASSED"
    assert result["version"] == "OpenToonz 1.7"
    assert result["automation"] == "NOT_IMPLEMENTED"


def valid_png(path: Path, color=(255, 0, 0, 255)):
    from PIL import Image
    Image.new("RGBA", (48, 32), color).save(path)
    return path


def test_jpeg_and_png_dimensions_and_preview(tmp_path):
    from PIL import Image
    from studio.frames import image_dimensions, create_batch_preview
    a = valid_png(tmp_path / "shot_0001.png")
    jpg = tmp_path / "shot_0002.jpg"
    Image.new("RGB", (48, 32), (0, 255, 0)).save(jpg)
    assert image_dimensions(a) == (48, 32)
    assert image_dimensions(jpg) == (48, 32)
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Preview")
    shot = studio.create_shot(project["id"], "Shot", 1, frame_start=1, frame_end=2)
    result = import_frame_batch(studio, project["id"], shot["id"], [a, jpg])
    assert result["status"] == "IMPORTED"
    assert Path(result["preview"]["contact_sheet"]).is_file()
    assert Path(result["preview"]["animated_gif"]).is_file()


def test_batch_idempotency_and_rollback_archive(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Lifecycle")
    shot = studio.create_shot(project["id"], "Shot", 1, frame_start=1, frame_end=1)
    a = valid_png(tmp_path / "frame_0001.png")
    first = import_frame_batch(studio, project["id"], shot["id"], [a])
    again = import_frame_batch(studio, project["id"], shot["id"], [a])
    assert again["status"] == "ALREADY_IMPORTED"
    assert again["batch_id"] == first["batch_id"]
    rollback = rollback_frame_batch(studio, first["batch_id"])
    assert rollback["status"] == "ROLLED_BACK"
    assert Path(rollback["archive"]).is_dir()
    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.one("SELECT status FROM frame_batches WHERE id=?", (first["batch_id"],))["status"] == "ROLLED_BACK"
    archived_assets = studio.db.rows("SELECT * FROM assets WHERE shot_id=?", (shot["id"],))
    assert len(archived_assets) == 1
    archived_asset = archived_assets[0]
    assert archived_asset["status"] == "ARCHIVED"
    assert Path(archived_asset["path"]).is_file()
    version = studio.db.one("SELECT * FROM asset_versions WHERE asset_id=?", (archived_asset["id"],))
    assert version["version"] == 1
    assert version["sha256"] == archived_asset["sha256"]
    assert Path(version["path"]).is_file()
    assert a.is_file()


def test_rollback_preserves_current_revised_frame_asset_version(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Revised frame")
    shot = studio.create_shot(project["id"], "Shot", 1, frame_start=1, frame_end=1)
    source = valid_png(tmp_path / "frame_0001.png")
    revision = valid_png(tmp_path / "frame_0001_revision.png", color=(0, 0, 255, 255))
    imported = import_frame_batch(studio, project["id"], shot["id"], [source])
    frame = studio.db.one("SELECT asset_id FROM frames WHERE shot_id=?", (shot["id"],))
    studio.revise_asset(frame["asset_id"], revision, "manual frame correction")

    rollback_frame_batch(studio, imported["batch_id"])
    asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame["asset_id"],))
    versions = studio.db.rows(
        "SELECT * FROM asset_versions WHERE asset_id=? ORDER BY version", (frame["asset_id"],)
    )
    assert asset["status"] == "ARCHIVED"
    assert asset["version"] == 2
    assert asset["path"] == str(revision.resolve())
    assert Path(versions[0]["path"]).is_file()
    assert Path(versions[0]["path"]).parent.parent.name == "archive"
    assert versions[1]["path"] == str(revision.resolve())
    assert Path(versions[1]["path"]).is_file()


def test_batch_rollback_is_lifo_and_restores_shot_metadata(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Batch order")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=24, frame_start=1, frame_end=1)
    first_source = valid_png(tmp_path / "frame_0001.png")
    second_source = valid_png(tmp_path / "frame_0002.png", color=(0, 255, 0, 255))

    first = import_frame_batch(
        studio, project["id"], shot["id"], [first_source],
        fps=12, expected_start=1, expected_end=1,
    )
    second = import_frame_batch(
        studio, project["id"], shot["id"], [second_source],
        fps=30, expected_start=2, expected_end=2,
    )
    current = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (shot["id"],)
    )
    assert (current["fps"], current["frame_start"], current["frame_end"]) == (30, 2, 2)

    with pytest.raises(FrameBatchError, match="Rollback newer imported batch"):
        rollback_frame_batch(studio, first["batch_id"])
    current = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (shot["id"],)
    )
    assert (current["fps"], current["frame_start"], current["frame_end"]) == (30, 2, 2)

    rollback_frame_batch(studio, second["batch_id"])
    current = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (shot["id"],)
    )
    assert (current["fps"], current["frame_start"], current["frame_end"]) == (12, 1, 1)

    rollback_frame_batch(studio, first["batch_id"])
    current = studio.db.one(
        "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (shot["id"],)
    )
    assert (current["fps"], current["frame_start"], current["frame_end"]) == (24, 1, 1)
    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=?", (shot["id"],)) == []


def test_import_rechecks_shot_metadata_after_file_preparation(tmp_path, monkeypatch):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Shot changed during import")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=24, frame_start=1, frame_end=1)
    source = valid_png(tmp_path / "frame_0001.png")

    def change_shot_before_registration(manifest_path):
        with studio.db.connect() as con:
            con.execute("UPDATE shots SET fps=48 WHERE id=?", (shot["id"],))
        return {}

    monkeypatch.setattr("studio.frames.create_batch_preview", change_shot_before_registration)
    with pytest.raises(FrameBatchError, match="Shot metadata changed while preparing"):
        import_frame_batch(studio, project["id"], shot["id"], [source], fps=12)

    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.rows("SELECT * FROM frame_batches WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.rows("SELECT * FROM assets WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.one(
        "SELECT fps FROM shots WHERE id=?", (shot["id"],)
    )["fps"] == 48
    assert source.is_file()
    project_batch_dirs = list(
        (studio.root / studio.config["projects_dir"] / project["id"]).rglob("frame-batch-manifest.json")
    )
    assert project_batch_dirs == []


def test_batch_rollback_refuses_untracked_shot_metadata_edit(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Metadata guard")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=24, frame_start=1, frame_end=1)
    source = valid_png(tmp_path / "frame_0001.png")
    result = import_frame_batch(studio, project["id"], shot["id"], [source])
    with studio.db.connect() as con:
        con.execute("UPDATE shots SET fps=48 WHERE id=?", (shot["id"],))
    with pytest.raises(FrameBatchError, match="metadata changed"):
        rollback_frame_batch(studio, result["batch_id"])
    assert Path(result["manifest"]).parent.is_dir()
    assert studio.db.one(
        "SELECT status FROM frame_batches WHERE id=?", (result["batch_id"],)
    )["status"] == "IMPORTED"


def test_rollback_respects_user_control(tmp_path):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Control")
    shot = studio.create_shot(project["id"], "Shot", 1, frame_start=1, frame_end=1)
    a = valid_png(tmp_path / "frame_0001.png")
    result = import_frame_batch(studio, project["id"], shot["id"], [a])
    studio.set_project_status(project["id"], "USER_OVERRIDE")
    with pytest.raises(PermissionError):
        rollback_frame_batch(studio, result["batch_id"])


def test_import_database_failure_rolls_back_frames_and_shot_metadata(tmp_path, monkeypatch):
    from contextlib import contextmanager

    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("Atomic import")
    shot = studio.create_shot(project["id"], "Shot", 1, fps=12, frame_start=1, frame_end=1)
    source = valid_png(tmp_path / "frame_0001.png")
    original_connect = studio.db.connect

    @contextmanager
    def fail_batch_insert():
        with original_connect() as connection:
            class ConnectionProxy:
                def execute(self, sql, params=()):
                    if sql.lstrip().startswith("INSERT INTO frame_batches"):
                        raise RuntimeError("simulated batch registration failure")
                    return connection.execute(sql, params)

                def __getattr__(self, name):
                    return getattr(connection, name)

            yield ConnectionProxy()

    monkeypatch.setattr(studio.db, "connect", fail_batch_insert)
    with pytest.raises(RuntimeError, match="simulated batch registration failure"):
        import_frame_batch(studio, project["id"], shot["id"], [source], fps=24)

    monkeypatch.setattr(studio.db, "connect", original_connect)
    assert studio.db.rows("SELECT * FROM frames WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.rows("SELECT * FROM frame_batches WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.rows("SELECT * FROM assets WHERE shot_id=?", (shot["id"],)) == []
    assert studio.db.rows("SELECT * FROM asset_versions") == []
    assert studio.db.one("SELECT fps FROM shots WHERE id=?", (shot["id"],))["fps"] == 12
    assert source.is_file()
    project_frames = list((studio.root / studio.config["projects_dir"] / project["id"]).rglob("frame_000001.png"))
    assert project_frames == []
