import json
import sqlite3
from pathlib import Path

import pytest

from studio.core import Studio
from studio.reference_assets import (
    add_reference_asset, list_reference_assets, lock_reference_asset,
    revise_reference_asset, set_reference_asset_status,
)
from studio.cli import build_parser


def make_studio(tmp_path):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("reference library")
    return studio, project


def test_reference_asset_import_is_copied_hashed_and_searchable(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "fox.png"
    source.write_bytes(b"reference image bytes")
    result = add_reference_asset(
        studio, project["id"], "character", "Fox", source,
        "Main character", ["orange", "hero", "orange"],
        {"costume": "blue jacket", "version_note": "model sheet"},
    )
    assert result["status"] == "CREATED"
    asset = result["asset"]
    stored = Path(asset["stored_path"])
    assert stored.is_file()
    assert stored.read_bytes() == source.read_bytes()
    assert stored != source
    assert asset["sha256"]
    assert asset["status"] == "DRAFT"
    assert len(studio.db.rows(
        "SELECT * FROM reference_asset_versions WHERE asset_id=?", (asset["id"],)
    )) == 1
    found = list_reference_assets(studio, project["id"], category="character", tag="hero")
    assert len(found) == 1
    assert found[0]["metadata"]["costume"] == "blue jacket"
    assert found[0]["tags"] == ["orange", "hero"]


def test_reference_asset_duplicate_import_is_idempotent(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "same.png"
    source.write_bytes(b"same bytes")
    first = add_reference_asset(studio, project["id"], "prop", "Sword", source)
    second = add_reference_asset(studio, project["id"], "prop", "Sword copy", source)
    assert first["status"] == "CREATED"
    assert second["status"] == "DUPLICATE"
    assert second["asset"]["id"] == first["asset"]["id"]
    assert len(studio.db.rows("SELECT * FROM reference_assets")) == 1


def test_reference_asset_approval_lock_archive_lifecycle(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "style.png"
    source.write_bytes(b"style reference")
    asset = add_reference_asset(studio, project["id"], "style", "Ink style", source)["asset"]
    approved = set_reference_asset_status(studio, asset["id"], "APPROVED")
    assert approved["status"] == "APPROVED"
    lock_reference_asset(studio, asset["id"], True)
    with pytest.raises(PermissionError):
        set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    lock_reference_asset(studio, asset["id"], False)
    archived = set_reference_asset_status(studio, asset["id"], "ARCHIVED", "retired")
    assert archived["status"] == "ARCHIVED"
    assert Path(archived["stored_path"]).is_file()
    with pytest.raises(ValueError, match="immutable"):
        set_reference_asset_status(studio, asset["id"], "APPROVED")


def test_reference_asset_revision_is_append_only_and_requires_unlock(tmp_path):
    studio, project = make_studio(tmp_path)
    original = tmp_path / "background-v1.png"
    revised = tmp_path / "background-v2.png"
    original.write_bytes(b"background one")
    revised.write_bytes(b"background two")
    asset = add_reference_asset(studio, project["id"], "scene", "Forest", original)["asset"]
    lock_reference_asset(studio, asset["id"], True)
    with pytest.raises(PermissionError):
        revise_reference_asset(studio, asset["id"], revised, "new season")
    lock_reference_asset(studio, asset["id"], False)
    updated = revise_reference_asset(studio, asset["id"], revised, "new season")
    assert updated["version"] == 2
    assert updated["status"] == "DRAFT"
    assert Path(updated["stored_path"]).read_bytes() == revised.read_bytes()
    history = studio.db.rows(
        "SELECT version,sha256,change_reason FROM reference_asset_versions "
        "WHERE asset_id=? ORDER BY version", (asset["id"],)
    )
    assert [row["version"] for row in history] == [1, 2]
    assert history[1]["change_reason"] == "new season"
    assert history[0]["sha256"] != history[1]["sha256"]


def test_reference_asset_rejects_invalid_metadata_and_oversized_tags(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "ref.bin"
    source.write_bytes(b"data")
    with pytest.raises(ValueError, match="metadata"):
        add_reference_asset(studio, project["id"], "character", "A", source, metadata=[])
    with pytest.raises(ValueError, match="tag"):
        add_reference_asset(studio, project["id"], "character", "A", source, tags=["x" * 65])


def test_reference_asset_requires_valid_category_project_and_file(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "ref.bin"
    source.write_bytes(b"data")
    with pytest.raises(ValueError, match="category"):
        add_reference_asset(studio, project["id"], "background", "A", source)
    with pytest.raises(ValueError, match="Project"):
        add_reference_asset(studio, "missing", "character", "A", source)
    with pytest.raises(FileNotFoundError):
        add_reference_asset(studio, project["id"], "character", "A", tmp_path / "missing.png")


def test_reference_asset_cli_arguments_are_registered(tmp_path):
    args = build_parser().parse_args([
        "--root", str(tmp_path), "reference-asset-add", "prj_demo", "character",
        "Fox", "fox.png", "--tag", "hero", "--metadata", json.dumps({"role": "lead"}),
    ])
    assert args.command == "reference-asset-add"
    assert args.category == "character"
    assert args.tag == ["hero"]
    assert json.loads(args.metadata) == {"role": "lead"}



def test_reference_asset_version_history_is_database_append_only(tmp_path):
    studio, project = make_studio(tmp_path)
    source = tmp_path / "immutable.png"
    source.write_bytes(b"immutable reference")
    asset = add_reference_asset(studio, project["id"], "prop", "Lantern", source)["asset"]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with studio.db.connect() as con:
            con.execute(
                "UPDATE reference_asset_versions SET change_reason='tampered' "
                "WHERE asset_id=? AND version=1", (asset["id"],)
            )
    with pytest.raises(Exception, match="append-only"):
        with studio.db.connect() as con:
            con.execute(
                "DELETE FROM reference_asset_versions WHERE asset_id=? AND version=1",
                (asset["id"],)
            )
