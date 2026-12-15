"""Verified portable Studio backup and atomic restore."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

class BackupError(ValueError):
    pass

MAX_FILES = 100_000
MAX_BYTES = 20 * 1024 * 1024 * 1024


def _hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def create_backup(studio, output_path: str | Path) -> dict:
    root = studio.root.resolve()
    output = Path(output_path).expanduser().resolve()
    if output == root or root in output.parents:
        raise BackupError("Backup output must be outside the Studio root")
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix="studio-backup-"))
    snapshot = temporary / "studio.sqlite3"
    try:
        source = sqlite3.connect(str(root / studio.config["database"]))
        target = sqlite3.connect(str(snapshot))
        try:
            source.backup(target)
            target.commit()
        finally:
            target.close()
            source.close()
        db_check = sqlite3.connect(str(snapshot))
        try:
            if db_check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("Database snapshot failed integrity check")
        finally:
            db_check.close()
        entries = [(root / "config.json", "config.json")]
        db_rel = PurePosixPath(studio.config["database"]).as_posix()
        entries.append((snapshot, db_rel))
        projects = root / studio.config["projects_dir"]
        if projects.exists():
            for path in sorted(projects.rglob("*")):
                if path.is_symlink():
                    raise BackupError(f"Refusing symlink in backup tree: {path}")
                if path.is_file():
                    entries.append((path, path.relative_to(root).as_posix()))
        if len(entries) > MAX_FILES or sum(p.stat().st_size for p, _ in entries) > MAX_BYTES:
            raise BackupError("Studio backup exceeds file-count or size limit")
        manifest = {"schema_version": 1, "files": [
            {"path": name, "size_bytes": path.stat().st_size, "sha256": _hash(path)}
            for path, name in entries
        ]}
        partial = output.with_name(output.name + ".partial")
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                for path, name in entries:
                    archive.write(path, name)
                archive.writestr("backup-manifest.json", json.dumps(manifest, sort_keys=True, indent=2))
            with zipfile.ZipFile(partial) as archive:
                bad = archive.testzip()
                if bad:
                    raise BackupError(f"Backup CRC failure: {bad}")
            os.replace(partial, output)
        finally:
            partial.unlink(missing_ok=True)
        return {"verified": True, "file_count": len(entries), "size_bytes": output.stat().st_size,
                "sha256": _hash(output), "output": str(output)}
    finally:
        shutil.rmtree(temporary, ignore_errors=True)


def restore_backup(archive_path: str | Path, destination: str | Path) -> dict:
    archive_path = Path(archive_path).expanduser().resolve()
    destination = Path(destination).expanduser().resolve()
    if destination.exists() and any(destination.iterdir()):
        raise BackupError("Restore destination must not exist or must be empty")
    destination.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="studio-restore-", dir=destination.parent))
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > MAX_FILES + 1 or sum(i.file_size for i in infos) > MAX_BYTES:
                raise BackupError("Backup exceeds restore limits")
            names = set()
            for info in infos:
                member = PurePosixPath(info.filename)
                if member.is_absolute() or ".." in member.parts or "\\" in info.filename or info.is_dir():
                    raise BackupError(f"Unsafe archive member: {info.filename}")
                if info.filename in names:
                    raise BackupError(f"Duplicate archive member: {info.filename}")
                names.add(info.filename)
            if "backup-manifest.json" not in names:
                raise BackupError("Backup manifest is missing")
            manifest = json.loads(archive.read("backup-manifest.json"))
            if manifest.get("schema_version") != 1:
                raise BackupError("Unsupported backup manifest version")
            expected = {item["path"]: item for item in manifest["files"]}
            if set(expected) != names - {"backup-manifest.json"}:
                raise BackupError("Backup manifest file list does not match archive")
            for name, item in expected.items():
                payload = archive.read(name)
                if len(payload) != item["size_bytes"] or hashlib.sha256(payload).hexdigest() != item["sha256"]:
                    raise BackupError(f"Backup hash verification failed: {name}")
                target = staging.joinpath(*PurePosixPath(name).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
        config = json.loads((staging / "config.json").read_text(encoding="utf-8"))
        db_path = staging / config.get("database", "data/studio.sqlite3")
        if not db_path.is_file():
            raise BackupError("Backup database is missing")
        db = sqlite3.connect(str(db_path))
        try:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise BackupError("Restored database integrity check failed")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise BackupError("Restored database foreign key check failed")
        finally:
            db.close()
        if destination.exists():
            destination.rmdir()
        os.replace(staging, destination)
        return {"restored": True, "destination": str(destination), "file_count": len(expected)}
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
