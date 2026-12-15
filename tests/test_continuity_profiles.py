import pytest

from studio.core import Studio
from studio.reference_assets import add_reference_asset, set_reference_asset_status, revise_reference_asset
from studio.shot_references import bind_shot_reference, get_shot_references
from studio.continuity_profiles import (
    ContinuityProfileError, create_continuity_profile,
    create_continuity_profile_from_shot, add_continuity_profile_reference,
    remove_continuity_profile_reference, delete_continuity_profile,
    get_continuity_profile, list_continuity_profiles, apply_continuity_profile,
    preview_continuity_profile_application, list_continuity_profile_revisions,
    get_continuity_profile_revision, diff_continuity_profile_revisions,
    restore_continuity_profile_revision,
)
from studio.cli import build_parser


def make_studio(tmp_path):
    studio = Studio(tmp_path)
    studio.initialize()
    project = studio.create_project("continuity profile project")
    first = studio.create_shot(project["id"], "Shot A", 1, frame_start=1, frame_end=24)
    second = studio.create_shot(project["id"], "Shot B", 2, frame_start=25, frame_end=48)
    return studio, project, first, second


def make_reference(studio, project_id, tmp_path, category, name, payload):
    path = tmp_path / (name.replace(" ", "_") + ".png")
    path.write_bytes(payload)
    asset = add_reference_asset(studio, project_id, category, name, path)["asset"]
    set_reference_asset_status(studio, asset["id"], "APPROVED")
    return asset


def test_capture_shot_references_and_apply_to_another_shot(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    character = make_reference(studio, project["id"], tmp_path, "character", "Mina", b"mina")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    bind_shot_reference(studio, first["id"], character["id"], is_primary=True, weight=95)
    bind_shot_reference(studio, first["id"], style["id"], is_primary=True, weight=80)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Mina continuity")
    assert profile["reference_count"] == 2
    assert profile["approved_reference_count"] == 2
    result = apply_continuity_profile(studio, profile["id"], second["id"])
    assert result["status"] == "APPLIED"
    assert set(result["added"]) == {character["id"], style["id"]}
    refs = get_shot_references(studio, second["id"])["references"]
    assert {x["reference_asset_id"] for x in refs} == {character["id"], style["id"]}
    assert all(x["is_primary"] for x in refs)


def test_apply_preserves_existing_primary_by_default_and_can_replace_explicitly(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    old = make_reference(studio, project["id"], tmp_path, "character", "Existing", b"old")
    new = make_reference(studio, project["id"], tmp_path, "character", "Profile", b"new")
    bind_shot_reference(studio, first["id"], new["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Profile")
    bind_shot_reference(studio, second["id"], old["id"], is_primary=True)
    result = apply_continuity_profile(studio, profile["id"], second["id"])
    assert result["added"] == [new["id"]]
    assert result["primary_conflicts"][0]["kept_reference_asset_id"] == old["id"]
    refs = get_shot_references(studio, second["id"])["references"]
    assert next(x for x in refs if x["reference_asset_id"] == old["id"])["is_primary"]
    assert not next(x for x in refs if x["reference_asset_id"] == new["id"])["is_primary"]

    result = apply_continuity_profile(studio, profile["id"], second["id"], replace_primary=True)
    assert result["promoted"] == [new["id"]]
    refs = get_shot_references(studio, second["id"])["references"]
    assert next(x for x in refs if x["reference_asset_id"] == new["id"])["is_primary"]
    assert not next(x for x in refs if x["reference_asset_id"] == old["id"])["is_primary"]


def test_apply_with_replace_primary_demotes_conflicting_primary_for_new_profile_entry(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    old = make_reference(studio, project["id"], tmp_path, "character", "Old", b"old")
    new = make_reference(studio, project["id"], tmp_path, "character", "New", b"new")
    bind_shot_reference(studio, first["id"], new["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "New primary")
    bind_shot_reference(studio, second["id"], old["id"], is_primary=True)
    result = apply_continuity_profile(studio, profile["id"], second["id"], replace_primary=True)
    assert result["added"] == [new["id"]]
    refs = get_shot_references(studio, second["id"])["references"]
    assert next(x for x in refs if x["reference_asset_id"] == new["id"])["is_primary"]
    assert not next(x for x in refs if x["reference_asset_id"] == old["id"])["is_primary"]


def test_profile_rejects_unapproved_foreign_and_usage_mismatch_assets(tmp_path):
    studio, project, first, _ = make_studio(tmp_path)
    profile = create_continuity_profile(studio, project["id"], "Empty")
    draft_path = tmp_path / "draft.png"
    draft_path.write_bytes(b"draft")
    draft = add_reference_asset(studio, project["id"], "character", "Draft", draft_path)["asset"]
    with pytest.raises(PermissionError, match="APPROVED"):
        add_continuity_profile_reference(studio, profile["id"], draft["id"])
    other = studio.create_project("foreign")
    foreign = make_reference(studio, other["id"], tmp_path, "character", "Foreign", b"foreign")
    with pytest.raises(ContinuityProfileError, match="same project"):
        add_continuity_profile_reference(studio, profile["id"], foreign["id"])
    prop = make_reference(studio, project["id"], tmp_path, "prop", "Key", b"key")
    with pytest.raises(ContinuityProfileError, match="does not match"):
        add_continuity_profile_reference(studio, profile["id"], prop["id"], usage="identity")


def test_profile_enforces_one_primary_per_usage_and_duplicate_assets(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    one = make_reference(studio, project["id"], tmp_path, "character", "One", b"one")
    two = make_reference(studio, project["id"], tmp_path, "character", "Two", b"two")
    profile = create_continuity_profile(studio, project["id"], "Two primaries")
    add_continuity_profile_reference(studio, profile["id"], one["id"], is_primary=True)
    with pytest.raises(ContinuityProfileError, match="primary already set"):
        add_continuity_profile_reference(studio, profile["id"], two["id"], is_primary=True)
    with pytest.raises(ContinuityProfileError, match="already exists"):
        add_continuity_profile_reference(studio, profile["id"], one["id"])


def test_archived_profile_reference_is_visible_but_not_applied(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "scene", "Forest", b"forest")
    bind_shot_reference(studio, first["id"], asset["id"])
    profile = create_continuity_profile_from_shot(studio, first["id"], "Forest")
    set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    snapshot = get_continuity_profile(studio, profile["id"])
    assert snapshot["references"][0]["currently_usable"] is False
    result = apply_continuity_profile(studio, profile["id"], second["id"])
    assert result["unavailable"] == [asset["id"]]
    assert result["added"] == []


def test_apply_is_idempotent_and_rejects_cross_project_shots(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "character", "Mina", b"mina")
    bind_shot_reference(studio, first["id"], asset["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Mina")
    assert apply_continuity_profile(studio, profile["id"], second["id"])["added"] == [asset["id"]]
    again = apply_continuity_profile(studio, profile["id"], second["id"])
    assert again["added"] == []
    assert again["already_bound"] == [asset["id"]]
    foreign_project = studio.create_project("foreign")
    foreign_shot = studio.create_shot(foreign_project["id"], "Foreign", 1)
    with pytest.raises(ContinuityProfileError, match="same project"):
        apply_continuity_profile(studio, profile["id"], foreign_shot["id"])


def test_profile_entries_can_be_removed_and_profile_deleted_without_assets(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "prop", "Lantern", b"lantern")
    profile = create_continuity_profile(studio, project["id"], "Props")
    add_continuity_profile_reference(studio, profile["id"], asset["id"])
    assert get_continuity_profile(studio, profile["id"])["reference_count"] == 1
    remove_continuity_profile_reference(studio, profile["id"], asset["id"])
    assert get_continuity_profile(studio, profile["id"])["reference_count"] == 0
    delete_continuity_profile(studio, profile["id"])
    assert list_continuity_profiles(studio, project["id"]) == []
    assert studio.db.one("SELECT id FROM reference_assets WHERE id=?", (asset["id"],))


def test_profile_database_trigger_rejects_unapproved_direct_insert(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    path = tmp_path / "draft.png"
    path.write_bytes(b"draft")
    asset = add_reference_asset(studio, project["id"], "character", "Draft", path)["asset"]
    profile = create_continuity_profile(studio, project["id"], "Direct")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError, match="same-project approved reference"):
        with studio.db.connect() as con:
            con.execute(
                """INSERT INTO continuity_profile_references
                (id,profile_id,project_id,reference_asset_id,category,usage,created_at,updated_at)
                VALUES('manual',?,?,?,?,?,?,?)""",
                (profile["id"], project["id"], asset["id"], "character", "identity", "now", "now"),
            )


def test_continuity_profile_cli_commands_are_available():
    parser = build_parser()
    created = parser.parse_args(["continuity-profile-create", "project-1", "Main cast"])
    assert created.command == "continuity-profile-create"
    captured = parser.parse_args(["continuity-profile-from-shot", "shot-1", "Hero"])
    assert captured.command == "continuity-profile-from-shot"
    applied = parser.parse_args([
        "continuity-profile-apply", "profile-1", "shot-2", "--replace-primary"
    ])
    assert applied.command == "continuity-profile-apply"
    assert applied.replace_primary is True


def test_archived_profile_reference_cannot_be_promoted_by_direct_database_update(tmp_path):
    import sqlite3
    studio, project, first, _ = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "character", "Archived", b"archived")
    bind_shot_reference(studio, first["id"], asset["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Archived profile")
    set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    with pytest.raises(sqlite3.IntegrityError, match="same-project approved reference"):
        with studio.db.connect() as con:
            con.execute(
                "UPDATE continuity_profile_references SET is_primary=1 WHERE profile_id=? AND reference_asset_id=?",
                (profile["id"], asset["id"]),
            )


def test_preview_reports_changes_and_conflicts_without_mutating_shot(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    existing = make_reference(studio, project["id"], tmp_path, "character", "Existing", b"existing")
    profile_asset = make_reference(studio, project["id"], tmp_path, "character", "Profile", b"profile")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    bind_shot_reference(studio, first["id"], profile_asset["id"], is_primary=True)
    bind_shot_reference(studio, first["id"], style["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Preview profile")
    bind_shot_reference(studio, second["id"], existing["id"], is_primary=True)

    before = get_shot_references(studio, second["id"])["references"]
    preview = preview_continuity_profile_application(studio, profile["id"], second["id"])
    after = get_shot_references(studio, second["id"])["references"]
    assert preview["status"] == "PREVIEW"
    assert set(preview["to_add"]) == {profile_asset["id"], style["id"]}
    assert preview["to_promote"] == []
    assert preview["primary_conflicts"][0]["kept_reference_asset_id"] == existing["id"]
    assert preview["change_count"] == 2
    assert after == before

    replacement = preview_continuity_profile_application(
        studio, profile["id"], second["id"], replace_primary=True
    )
    assert replacement["primary_conflicts"] == []
    assert {x["demoted_reference_asset_id"] for x in replacement["primary_replacements"]} == {existing["id"]}
    assert {x["promoted_reference_asset_id"] for x in replacement["primary_replacements"]} == {profile_asset["id"]}
    assert set(replacement["to_add"]) == {profile_asset["id"], style["id"]}
    assert get_shot_references(studio, second["id"])["references"] == before


def test_preview_reports_archived_assets_as_unavailable_and_existing_primary_promotion(tmp_path):
    studio, project, first, second = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    bind_shot_reference(studio, first["id"], asset["id"], is_primary=True)
    profile = create_continuity_profile_from_shot(studio, first["id"], "Hero profile")
    existing_primary = make_reference(
        studio, project["id"], tmp_path, "character", "Existing hero", b"existing-hero"
    )
    bind_shot_reference(studio, second["id"], existing_primary["id"], is_primary=True)
    bind_shot_reference(studio, second["id"], asset["id"], is_primary=False)
    preview = preview_continuity_profile_application(
        studio, profile["id"], second["id"], replace_primary=True
    )
    assert preview["to_promote"] == [asset["id"]]
    assert preview["primary_replacements"] == [{
        "usage": "identity",
        "demoted_reference_asset_id": existing_primary["id"],
        "promoted_reference_asset_id": asset["id"],
    }]
    assert preview["change_count"] == 1
    set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    archived = preview_continuity_profile_application(studio, profile["id"], second["id"])
    assert archived["unavailable"] == [asset["id"]]
    assert archived["to_add"] == []
    assert archived["to_promote"] == []


def test_preview_cli_command_is_available():
    parser = build_parser()
    args = parser.parse_args([
        "continuity-profile-preview", "profile-1", "shot-2", "--replace-primary"
    ])
    assert args.command == "continuity-profile-preview"
    assert args.replace_primary is True



def test_profile_revisions_are_immutable_and_capture_each_change(tmp_path):
    studio, project, first, _ = make_studio(tmp_path)
    one = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    two = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    profile = create_continuity_profile(studio, project["id"], "Revisioned")
    initial = list_continuity_profile_revisions(studio, profile["id"])
    assert initial["revision_count"] == 1
    assert initial["revisions"][0]["reason"] == "profile_created"

    add_continuity_profile_reference(studio, profile["id"], one["id"], is_primary=True)
    add_continuity_profile_reference(studio, profile["id"], two["id"])
    history = list_continuity_profile_revisions(studio, profile["id"])
    assert [row["revision"] for row in history["revisions"]] == [1, 2, 3]
    first_snapshot = get_continuity_profile_revision(studio, profile["id"], 2)
    assert first_snapshot["integrity"] == "VERIFIED"
    assert [row["reference_asset_id"] for row in first_snapshot["snapshot"]["references"]] == [one["id"]]
    latest = get_continuity_profile_revision(studio, profile["id"], 3)
    assert len(latest["snapshot"]["references"]) == 2

    remove_continuity_profile_reference(studio, profile["id"], one["id"])
    assert list_continuity_profile_revisions(studio, profile["id"])["revision_count"] == 4
    assert len(get_continuity_profile_revision(studio, profile["id"], 3)["snapshot"]["references"]) == 2
    with pytest.raises(ContinuityProfileError, match="not found"):
        get_continuity_profile_revision(studio, profile["id"], 99)


def test_profile_revision_snapshot_is_independent_of_later_asset_status(tmp_path):
    studio, project, first, _ = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    profile = create_continuity_profile(studio, project["id"], "Status history")
    add_continuity_profile_reference(studio, profile["id"], asset["id"])
    revision = list_continuity_profile_revisions(studio, profile["id"])["revisions"][-1]["revision"]
    set_reference_asset_status(studio, asset["id"], "ARCHIVED")
    snapshot = get_continuity_profile_revision(studio, profile["id"], revision)["snapshot"]
    assert snapshot["references"][0]["status"] == "APPROVED"
    history = list_continuity_profile_revisions(studio, profile["id"])
    assert history["revision_count"] == revision + 1
    archived = get_continuity_profile_revision(
        studio, profile["id"], history["revisions"][-1]["revision"]
    )["snapshot"]["references"][0]
    assert archived["status"] == "ARCHIVED"
    assert archived["is_primary"] is False


def test_profile_revision_cli_commands_are_available():
    parser = build_parser()
    history = parser.parse_args(["continuity-profile-history", "profile-1"])
    revision = parser.parse_args(["continuity-profile-revision", "profile-1", "2"])
    assert history.command == "continuity-profile-history"
    assert revision.revision == 2


def test_profile_revision_diff_reports_added_removed_and_changed_references(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    hero = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero-v1")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink-v1")
    profile = create_continuity_profile(studio, project["id"], "Diff profile")
    add_continuity_profile_reference(studio, profile["id"], hero["id"], is_primary=True)
    add_continuity_profile_reference(studio, profile["id"], style["id"])
    before_revise = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]

    replacement = tmp_path / "hero-v2.png"
    replacement.write_bytes(b"hero-v2")
    revised = revise_reference_asset(studio, hero["id"], replacement, "Update reference")
    after_revise = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    assert after_revise == before_revise + 1

    diff = diff_continuity_profile_revisions(studio, profile["id"], 2, after_revise)
    assert diff["status"] == "DIFF"
    assert diff["integrity"] == "VERIFIED"
    assert diff["added"] == [{
        "reference_asset_id": style["id"],
        "category": "style",
        "usage": "visual_style",
        "is_primary": False,
        "weight": 100,
        "notes": "",
        "name": "Ink",
        "version": 1,
        "sha256": style["sha256"],
        "size_bytes": style["size_bytes"],
        "status": "APPROVED",
    }]
    changed = next(item for item in diff["changed"] if item["reference_asset_id"] == hero["id"])
    assert changed["changes"]["version"] == {"from": 1, "to": 2}
    assert changed["changes"]["status"] == {"from": "APPROVED", "to": "DRAFT"}
    assert changed["changes"]["sha256"]["to"] == revised["sha256"]

    remove_continuity_profile_reference(studio, profile["id"], style["id"])
    latest = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    removed = diff_continuity_profile_revisions(studio, profile["id"], after_revise, latest)
    assert [item["reference_asset_id"] for item in removed["removed"]] == [style["id"]]
    assert removed["added"] == []
    assert removed["changed"] == []


def test_profile_revision_diff_rejects_missing_or_invalid_revisions(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    profile = create_continuity_profile(studio, project["id"], "Diff validation")
    with pytest.raises(ContinuityProfileError, match="positive integer"):
        diff_continuity_profile_revisions(studio, profile["id"], True, 1)
    with pytest.raises(ContinuityProfileError, match="not found"):
        diff_continuity_profile_revisions(studio, profile["id"], 1, 99)


def test_profile_revision_diff_cli_command_is_available():
    parser = build_parser()
    args = parser.parse_args(["continuity-profile-diff", "profile-1", "2", "4"])
    assert args.command == "continuity-profile-diff"
    assert args.from_revision == 2
    assert args.to_revision == 4



def test_profile_revision_is_recorded_when_reference_asset_is_revised(tmp_path):
    studio, project, first, _ = make_studio(tmp_path)
    asset = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero-v1")
    profile = create_continuity_profile(studio, project["id"], "Asset revisions")
    add_continuity_profile_reference(studio, profile["id"], asset["id"], is_primary=True)
    before = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]

    replacement = tmp_path / "hero-v2.png"
    replacement.write_bytes(b"hero-v2-content")
    revised = revise_reference_asset(studio, asset["id"], replacement, "Update model sheet")
    assert revised["version"] == 2
    assert revised["status"] == "DRAFT"

    history = list_continuity_profile_revisions(studio, profile["id"])
    assert history["revision_count"] == before + 1
    latest = get_continuity_profile_revision(
        studio, profile["id"], history["revisions"][-1]["revision"]
    )["snapshot"]["references"][0]
    assert latest["version"] == 2
    assert latest["status"] == "DRAFT"
    assert latest["sha256"] == revised["sha256"]



def test_restore_profile_revision_creates_a_new_revision_without_rewriting_history(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    hero = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    profile = create_continuity_profile(studio, project["id"], "Restore target", "current")
    add_continuity_profile_reference(studio, profile["id"], hero["id"], is_primary=True)
    source_revision = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    add_continuity_profile_reference(studio, profile["id"], style["id"])
    remove_continuity_profile_reference(studio, profile["id"], hero["id"])
    before_count = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]

    result = restore_continuity_profile_revision(studio, profile["id"], source_revision, expected_revision=before_count)
    assert result["status"] == "RESTORED"
    assert result["source_revision"] == source_revision
    assert result["new_revision"] == before_count + 1
    restored = get_continuity_profile(studio, profile["id"])
    assert restored["name"] == "Restore target"
    assert restored["description"] == "current"
    assert [item["reference_asset_id"] for item in restored["references"]] == [hero["id"]]
    assert get_continuity_profile_revision(studio, profile["id"], source_revision)["integrity"] == "VERIFIED"
    latest = get_continuity_profile_revision(studio, profile["id"], result["new_revision"])
    assert latest["reason"] == "restored_from_revision:" + str(source_revision)


def test_restore_rejects_stale_or_unapproved_historical_assets_atomically(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    hero = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero-v1")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    profile = create_continuity_profile(studio, project["id"], "Safe restore")
    add_continuity_profile_reference(studio, profile["id"], hero["id"], is_primary=True)
    source_revision = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    add_continuity_profile_reference(studio, profile["id"], style["id"])
    before = get_continuity_profile(studio, profile["id"])
    before_count = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]

    replacement = tmp_path / "hero-new.png"
    replacement.write_bytes(b"hero-v2")
    revise_reference_asset(studio, hero["id"], replacement, "Changed historical asset")
    with pytest.raises(ContinuityProfileError, match="APPROVED|version/hash"):
        restore_continuity_profile_revision(studio, profile["id"], source_revision)

    after = get_continuity_profile(studio, profile["id"])
    assert after["name"] == before["name"]
    assert [x["reference_asset_id"] for x in after["references"]] == [
        x["reference_asset_id"] for x in before["references"]
    ]
    # Asset revision itself records one profile snapshot; the rejected restore adds none.
    assert list_continuity_profile_revisions(studio, profile["id"])["revision_count"] == before_count + 1


def test_restore_cli_command_is_available():
    args = build_parser().parse_args(["continuity-profile-restore", "profile-1", "3", "--expected-revision", "7"])
    assert args.command == "continuity-profile-restore"
    assert args.revision == 3
    assert args.expected_revision == 7



def test_profile_mutations_reject_stale_expected_revision_without_partial_change(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    hero = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    style = make_reference(studio, project["id"], tmp_path, "style", "Ink", b"ink")
    profile = create_continuity_profile(studio, project["id"], "Concurrency")
    current = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]

    add_continuity_profile_reference(
        studio, profile["id"], hero["id"], is_primary=True, expected_revision=current
    )
    after_add = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    assert after_add == current + 1

    with pytest.raises(ContinuityProfileError, match="Stale continuity profile revision"):
        add_continuity_profile_reference(
            studio, profile["id"], style["id"], expected_revision=current
        )
    assert [x["reference_asset_id"] for x in get_continuity_profile(studio, profile["id"])["references"]] == [hero["id"]]

    with pytest.raises(ContinuityProfileError, match="Stale continuity profile revision"):
        remove_continuity_profile_reference(
            studio, profile["id"], hero["id"], expected_revision=current
        )
    assert [x["reference_asset_id"] for x in get_continuity_profile(studio, profile["id"])["references"]] == [hero["id"]]

    with pytest.raises(ContinuityProfileError, match="Stale continuity profile revision"):
        restore_continuity_profile_revision(
            studio, profile["id"], 1, expected_revision=current
        )
    assert [x["reference_asset_id"] for x in get_continuity_profile(studio, profile["id"])["references"]] == [hero["id"]]

    remove_continuity_profile_reference(
        studio, profile["id"], hero["id"], expected_revision=after_add
    )
    after_remove = list_continuity_profile_revisions(studio, profile["id"])["revision_count"]
    assert get_continuity_profile(studio, profile["id"])["references"] == []
    with pytest.raises(ContinuityProfileError, match="Stale continuity profile revision"):
        restore_continuity_profile_revision(
            studio, profile["id"], 1, expected_revision=after_add
        )
    restored = restore_continuity_profile_revision(
        studio, profile["id"], 1, expected_revision=after_remove
    )
    assert restored["status"] == "RESTORED"


def test_profile_mutation_expected_revision_validation(tmp_path):
    studio, project, _, _ = make_studio(tmp_path)
    hero = make_reference(studio, project["id"], tmp_path, "character", "Hero", b"hero")
    profile = create_continuity_profile(studio, project["id"], "Revision validation")
    for invalid in (True, 0, -1, "1"):
        with pytest.raises(ContinuityProfileError, match="expected_revision"):
            add_continuity_profile_reference(
                studio, profile["id"], hero["id"], expected_revision=invalid
            )
