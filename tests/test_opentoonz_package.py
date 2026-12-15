import json
from pathlib import Path
from contextlib import contextmanager

import pytest
from PIL import Image

from studio.core import Studio
from studio.frames import FrameBatchError, import_frame_batch, rollback_frame_batch
from studio.cli import build_parser
from studio.opentoonz_package import (
    OpenToonzPackageError,
    create_opentoonz_import_package,
    list_opentoonz_import_packages,
    mark_opentoonz_package_detached,
    mark_opentoonz_package_imported,
    rollback_opentoonz_import_package,
    verify_opentoonz_import_package,
)


def make_fixture(tmp_path, frame_count=3):
    studio = Studio(tmp_path / "workspace")
    project = studio.create_project("OpenToonz bridge")
    shot = studio.create_shot(
        project["id"], "Shot 01", 1, fps=24, frame_start=1, frame_end=frame_count
    )
    source_files = []
    for number in range(1, frame_count + 1):
        image_path = tmp_path / f"source_{number:04d}.png"
        Image.new("RGBA", (64, 48), (number * 30, 20, 80, 255)).save(image_path)
        source_files.append(image_path)
    batch = import_frame_batch(
        studio, project["id"], shot["id"], source_files, fps=24
    )

    opentoonz_root = tmp_path / "OpenToonzProject"
    extras = opentoonz_root / "+extras"
    scenes = opentoonz_root / "+scenes"
    extras.mkdir(parents=True)
    scenes.mkdir(parents=True)
    scene = scenes / "shot01.tnz"
    scene.write_text(
        """<?xml version="1.0"?>
        <project><scene name="Shot01"><properties>
        <property name="width" value="64"/>
        <property name="height" value="48"/>
        <property name="frame_rate" value="24"/>
        </properties><xsheet><column name="Existing"/></xsheet></scene></project>""",
        encoding="utf-8",
    )
    source_hashes = {path.name: __import__("hashlib").sha256(path.read_bytes()).hexdigest()
                     for path in source_files}
    return studio, project, shot, batch, opentoonz_root, scene, source_files, source_hashes


def build_package(fixture, **overrides):
    studio, _, _, batch, root, scene, *_ = fixture
    args = {
        "batch_id": batch["batch_id"],
        "scene_path": scene,
        "opentoonz_project_root": root,
        "level_name": "MainCharacter",
        "column_index": 3,
        "start_row": 7,
    }
    args.update(overrides)
    return create_opentoonz_import_package(studio, **args)


def test_package_stages_verified_numbered_sequence_and_mapping_plan(tmp_path):
    fixture = make_fixture(tmp_path)
    studio, project, shot, batch, root, scene, sources, source_hashes = fixture
    scene_before = scene.read_bytes()

    result = build_package(fixture)
    package_dir = Path(result["package_dir"])
    assert result["status"] == "READY_FOR_MANUAL_LOAD"
    assert result["write_performed"] is False
    assert package_dir.parent == root / "+extras"
    assert result["frame_count"] == 3

    packaged = [package_dir / f"MainCharacter.{number:04d}.png" for number in range(1, 4)]
    assert all(path.is_file() for path in packaged)
    assert [path.name for path in packaged] == [
        "MainCharacter.0001.png", "MainCharacter.0002.png", "MainCharacter.0003.png"
    ]
    manifest = json.loads(Path(result["package_manifest"]).read_text(encoding="utf-8"))
    assert manifest["source"]["batch_id"] == batch["batch_id"]
    assert manifest["target"]["column_index"] == 3
    assert manifest["target"]["start_row"] == 7
    assert manifest["boundary"].startswith("Raster sequence staged under +extras")

    plan = json.loads(Path(result["mapping_plan"]).read_text(encoding="utf-8"))
    assert plan["write_performed"] is False
    assert [row["xsheet_row"] for row in plan["exposures"]] == [7, 8, 9]
    assert all(row["column_index"] == 3 for row in plan["exposures"])
    assert all(Path(row["file_path"]).is_file() for row in plan["exposures"])
    assert Path(result["package_dir"], "README-OpenToonz-Import.md").is_file()
    assert verify_opentoonz_import_package(studio, result["package_id"])["status"] == "VERIFIED"
    assert scene.read_bytes() == scene_before

    for source in sources:
        assert source_hashes[source.name] == __import__("hashlib").sha256(source.read_bytes()).hexdigest()
    assert all(source.is_file() for source in sources)
    packages = list_opentoonz_import_packages(studio, project["id"])
    assert len(packages) == 1
    assert packages[0]["status"] == "READY"


def test_package_requires_explicit_import_detach_and_safe_archive(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=2)
    studio = fixture[0]
    result = build_package(fixture)

    with pytest.raises(PermissionError, match="--confirm"):
        mark_opentoonz_package_imported(studio, result["package_id"], False)
    imported = mark_opentoonz_package_imported(studio, result["package_id"], True)
    assert imported["status"] == "IMPORTED"

    with pytest.raises(OpenToonzPackageError, match="READY.*DETACHED"):
        rollback_opentoonz_import_package(studio, result["package_id"], True)
    with pytest.raises(PermissionError, match="--confirm"):
        mark_opentoonz_package_detached(studio, result["package_id"], False)

    detached = mark_opentoonz_package_detached(studio, result["package_id"], True)
    assert detached["status"] == "DETACHED"
    with pytest.raises(PermissionError, match="--confirm-unused"):
        rollback_opentoonz_import_package(studio, result["package_id"], False)

    archived = rollback_opentoonz_import_package(studio, result["package_id"], True)
    archive_dir = Path(archived["archive"])
    assert archived["status"] == "ARCHIVED"
    assert archived["files_preserved"] is True
    assert archive_dir.is_dir()
    assert (archive_dir / "opentoonz-import-package.json").is_file()
    assert len(list(archive_dir.glob("MainCharacter.*.png"))) == 2
    row = studio.db.one(
        "SELECT status,package_dir,archived_path FROM opentoonz_import_packages WHERE id=?",
        (result["package_id"],),
    )
    assert row["status"] == "ARCHIVED"
    assert row["package_dir"] == str(archive_dir)
    assert row["archived_path"] == str(archive_dir)
    with pytest.raises(OpenToonzPackageError, match="archived"):
        verify_opentoonz_import_package(studio, result["package_id"])


def test_package_reference_blocks_source_batch_rollback_until_archived(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=2)
    studio = fixture[0]
    result = build_package(fixture)
    batch_id = fixture[3]["batch_id"]

    with pytest.raises(FrameBatchError, match="referenced by OpenToonz package"):
        rollback_frame_batch(studio, batch_id)

    mark_opentoonz_package_imported(studio, result["package_id"], True)
    with pytest.raises(FrameBatchError, match="referenced by OpenToonz package"):
        rollback_frame_batch(studio, batch_id)

    mark_opentoonz_package_detached(studio, result["package_id"], True)
    rollback_opentoonz_import_package(studio, result["package_id"], True)
    rolled_back = rollback_frame_batch(studio, batch_id)
    assert rolled_back["status"] == "ROLLED_BACK"


def test_package_rejects_scene_outside_selected_project_root(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=1)
    studio, _, _, batch, root, scene, *_ = fixture
    foreign_root = tmp_path / "OtherProject"
    foreign_root.mkdir()
    (foreign_root / "+extras").mkdir()
    with pytest.raises(OpenToonzPackageError, match="inside the selected OpenToonz project root"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], scene, foreign_root, "Level"
        )
    assert list((foreign_root / "+extras").iterdir()) == []


def test_package_rejects_project_pause_before_staging(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=1)
    studio, project, _, batch, root, scene, *_ = fixture
    studio.set_project_status(project["id"], "PAUSED")
    with pytest.raises(PermissionError, match="paused"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], scene, root, "Level"
        )
    assert list((root / "+extras").iterdir()) == []


def test_package_cli_registers_lifecycle_commands(tmp_path):
    args = build_parser().parse_args([
        "--root", str(tmp_path), "opentoonz-package-frames", "batch_a", "scene.tnz",
        "--project-root", "OpenToonzProject", "--level-name", "MainCharacter",
        "--column", "2", "--start-row", "5",
    ])
    assert args.command == "opentoonz-package-frames"
    assert args.batch_id == "batch_a"
    assert args.column == 2
    assert args.start_row == 5

    verify = build_parser().parse_args([
        "--root", str(tmp_path), "opentoonz-package-verify", "otz_123",
    ])
    assert verify.command == "opentoonz-package-verify"
    assert verify.package_id == "otz_123"


def test_package_mapping_plan_hash_detects_mapping_tamper(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=2)
    studio = fixture[0]
    result = build_package(fixture)
    plan_path = Path(result["mapping_plan"])
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    plan["exposures"][0]["xsheet_row"] += 1
    plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")
    with pytest.raises(OpenToonzPackageError, match="mapping plan SHA-256 mismatch"):
        verify_opentoonz_import_package(studio, result["package_id"])


def test_package_integrity_detects_frame_or_mapping_tamper(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=2)
    studio = fixture[0]
    result = build_package(fixture)
    package_dir = Path(result["package_dir"])
    (package_dir / "MainCharacter.0002.png").write_bytes(b"tampered")
    with pytest.raises(OpenToonzPackageError, match="SHA-256 mismatch"):
        verify_opentoonz_import_package(studio, result["package_id"])
    with pytest.raises(OpenToonzPackageError, match="SHA-256 mismatch"):
        rollback_opentoonz_import_package(studio, result["package_id"], True)
    assert studio.db.one(
        "SELECT status FROM opentoonz_import_packages WHERE id=?",
        (result["package_id"],),
    )["status"] == "READY"


def test_package_rejects_missing_extras_and_non_tnz_scene(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=1)
    studio, _, _, batch, root, scene, *_ = fixture
    empty_root = tmp_path / "NoExtras"
    empty_root.mkdir()
    with pytest.raises(OpenToonzPackageError, match=r"\+extras"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], scene, empty_root, "Level"
        )
    wrong_scene = tmp_path / "scene.xml"
    wrong_scene.write_text("<project/>", encoding="utf-8")
    with pytest.raises(OpenToonzPackageError, match=r"\.tnz"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], wrong_scene, root, "Level"
        )
    assert studio.db.rows("SELECT * FROM opentoonz_import_packages") == []
    assert list((root / "+extras").iterdir()) == []


def test_package_requires_contiguous_frames_and_safe_level_name(tmp_path):
    fixture = make_fixture(tmp_path, frame_count=3)
    studio, _, _, batch, root, scene, *_ = fixture
    with studio.db.connect() as con:
        con.execute("UPDATE frame_batches SET frame_count=2 WHERE id=?", (batch["batch_id"],))
    with pytest.raises(OpenToonzPackageError, match="Frame count"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], scene, root, "Level"
        )
    with studio.db.connect() as con:
        con.execute("UPDATE frame_batches SET frame_count=3 WHERE id=?", (batch["batch_id"],))
    for unsafe in ("../evil", "A/B", ".hidden", "bad:name"):
        with pytest.raises(OpenToonzPackageError, match="level_name"):
            create_opentoonz_import_package(
                studio, batch["batch_id"], scene, root, unsafe
            )
    assert list((root / "+extras").iterdir()) == []


def test_package_database_failure_removes_prepared_files(tmp_path, monkeypatch):
    fixture = make_fixture(tmp_path, frame_count=2)
    studio, _, _, batch, root, scene, *_ = fixture
    original_connect = studio.db.connect

    @contextmanager
    def fail_package_insert():
        with original_connect() as connection:
            class ConnectionProxy:
                def execute(self, sql, params=()):
                    if sql.lstrip().upper().startswith("INSERT INTO OPENTOONZ_IMPORT_PACKAGES"):
                        raise RuntimeError("simulated package registry failure")
                    return connection.execute(sql, params)

                def __getattr__(self, name):
                    return getattr(connection, name)

            yield ConnectionProxy()

    monkeypatch.setattr(studio.db, "connect", fail_package_insert)
    with pytest.raises(RuntimeError, match="simulated package registry failure"):
        create_opentoonz_import_package(
            studio, batch["batch_id"], scene, root, "CleanupLevel"
        )
    monkeypatch.setattr(studio.db, "connect", original_connect)

    assert studio.db.rows("SELECT * FROM opentoonz_import_packages") == []
    assert list((root / "+extras").iterdir()) == []
