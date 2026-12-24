"""CLI end-to-end tests for Chapter 29-31 subcommands."""
from __future__ import annotations

import json

from studio.cli import main
from studio.core import Studio
from studio.creative_direction import REQUIRED_BIBLES
from studio.tool_skills import ToolCapabilityCatalog


def test_ch29_31_new_cli_commands_end_to_end(tmp_path, capsys):
    root = str(tmp_path / "studio")
    studio = Studio(tmp_path / "studio")
    proj = studio.create_project("CLI Ch29-31 Demo")

    # Ch 29: seed + promote ffmpeg to L3
    assert main(["--root", root, "tool-catalog-seed"]) == 0
    capsys.readouterr()
    ffmpeg_id = next(
        m["id"] for m in ToolCapabilityCatalog(studio).list_manifests() if m["tool_id"] == "ffmpeg"
    )
    assert main([
        "--root", root, "tool-catalog-promote", ffmpeg_id, "L3",
        "--benchmark-ref", "bench/ffmpeg_smoke",
        "--evidence-json", json.dumps({"render_or_integration_test": "sha256:verified"}),
        "--actor", "ci-test",
    ]) == 0
    promoted = json.loads(capsys.readouterr().out)
    assert promoted["skill_level"] == "L3"

    # Ch 30: brief -> 3 directions -> 7 bibles -> select -> gate passes
    assert main(["--root", root, "creative-brief-create", proj["id"], "Morning Film"]) == 0
    brief = json.loads(capsys.readouterr().out)
    dir_ids = []
    for i in range(3):
        assert main([
            "--root", root, "creative-direction-add", brief["id"],
            f"Dir {i}", f"Angle {i}", f"Motif {i}", f"Tone {i}", "2D+Blender",
        ]) == 0
        dir_ids.append(json.loads(capsys.readouterr().out)["id"])
    for b in REQUIRED_BIBLES:
        assert main([
            "--root", root, "creative-bible-update", brief["id"], b,
            json.dumps({"summary": f"{b} ok"}),
        ]) == 0
        capsys.readouterr()
    assert main(["--root", root, "creative-direction-select", brief["id"], dir_ids[0]]) == 0
    capsys.readouterr()
    assert main(["--root", root, "creative-gate-check", brief["id"]]) == 0
    gate = json.loads(capsys.readouterr().out)
    assert gate["passed"] is True

    # Ch 31: register -> verify license -> approve -> scan -> temp import
    url = "https:" + "//github.com/heardof/ai-animation-studio"
    assert main([
        "--root", root, "online-asset-register", proj["id"], "poly_haven", url,
        "Office Lobby HDRI", "hdri", "--author", "StudioX", "--license", "CC0",
        "--commercial", "--paid",
    ]) == 0
    cand = json.loads(capsys.readouterr().out)
    assert main(["--root", root, "online-asset-verify-license", cand["id"], "--require-commercial"]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "LICENSE_CHECKED"
    assert main(["--root", root, "online-asset-approve", cand["id"], "--approved-by", "director"]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "APPROVAL_GRANTED"
    assert main([
        "--root", root, "online-asset-scan", cand["id"],
        "--clean", "--sha256", "deadbeef", "--scanner", "local-scan",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["stage"] == "QUARANTINED_AND_SCANNED"
    assert main([
        "--root", root, "online-asset-temp-import", cand["id"],
        "--reopen-ok", "--report-json", json.dumps({"reopen": "ok"}),
    ]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["stage"] == "TEMP_IMPORT_VERIFIED"
    assert verified["classification"] == "APPROVED_PRODUCTION_ASSET"
