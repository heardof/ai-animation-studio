import json
from pathlib import Path
import pytest
from studio.backup import BackupError, create_backup, restore_backup
from studio.core import Studio


def test_backup_roundtrip_and_integrity(tmp_path):
    root = tmp_path / "source"
    studio = Studio(root)
    project = studio.create_project("Backup")
    payload = root / "projects" / project["id"] / "shots" / "art.bin"
    payload.write_bytes(b"artwork")
    archive = tmp_path / "studio.zip"
    result = create_backup(studio, archive)
    assert result["verified"] and result["sha256"]
    destination = tmp_path / "restored"
    restored = restore_backup(archive, destination)
    assert restored["restored"]
    copy = Studio(destination)
    assert copy.db.one("SELECT name FROM projects WHERE id=?", (project["id"],))["name"] == "Backup"
    assert (destination / "projects" / project["id"] / "shots" / "art.bin").read_bytes() == b"artwork"


def test_restore_refuses_nonempty_target_and_cli(tmp_path):
    studio = Studio(tmp_path / "source")
    archive = tmp_path / "backup.zip"
    create_backup(studio, archive)
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("keep")
    with pytest.raises(BackupError, match="must not exist or must be empty"):
        restore_backup(archive, occupied)
    args = __import__("studio.cli", fromlist=["build_parser"]).build_parser().parse_args(
        ["--root", "workspace", "backup-restore", str(archive), str(tmp_path / "new")]
    )
    assert args.command == "backup-restore"


def test_restore_rejects_modified_archive(tmp_path):
    studio = Studio(tmp_path / "source")
    archive = tmp_path / "backup.zip"
    create_backup(studio, archive)
    with __import__("zipfile").ZipFile(archive, "a") as bundle:
        bundle.writestr("evil/../escape", b"bad")
    with pytest.raises(BackupError):
        restore_backup(archive, tmp_path / "restored")
