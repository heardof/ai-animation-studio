import pytest

from studio.alternative_routes import recommend_alternative_routes


def test_opentoonz_can_route_to_available_blender_without_quality_reduction():
    report = recommend_alternative_routes("opentoonz", ["blender"])
    assert report["status"] == "ALTERNATIVE_AVAILABLE"
    route = report["recommended_routes"][0]
    assert route["route_id"] == "opentoonz_to_blender_2d"
    assert route["quality_impact"] == "WORKFLOW_CHANGE"
    assert route["user_approval_required"] is True
    assert route["automatic_switch_allowed"] is False


def test_missing_fallback_tool_is_blocked():
    report = recommend_alternative_routes("opentoonz", [])
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    assert all("FALLBACK_TOOL_NOT_AVAILABLE" in item["blockers"]
               for item in report["blocked_candidates"])


def test_blender_3d_requirements_have_no_false_2d_equivalent():
    report = recommend_alternative_routes("blender", ["opentoonz", "krita"])
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    assert all("REQUIRED_CAPABILITIES_NOT_COVERED" in item["blockers"]
               for item in report["blocked_candidates"])


def test_krita_replacement_requires_explicit_reduced_quality_policy():
    preserved = recommend_alternative_routes("krita", ["opentoonz"])
    assert preserved["status"] == "NO_SAFE_ALTERNATIVE"
    assert "QUALITY_FLOOR_NOT_MET" in preserved["blocked_candidates"][0]["blockers"]

    accepted = recommend_alternative_routes("krita", ["opentoonz"], quality_floor="allow_reduced")
    assert accepted["status"] == "ALTERNATIVE_AVAILABLE"
    assert accepted["recommended_routes"][0]["quality_impact"] == "REDUCED"
    assert accepted["recommended_routes"][0]["user_approval_required"] is True


def test_ffprobe_can_use_ffmpeg_metadata_fallback_only_when_reduced_quality_allowed():
    report = recommend_alternative_routes("ffprobe", ["ffmpeg"])
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    report = recommend_alternative_routes("ffprobe", ["ffmpeg"], quality_floor="allow_reduced")
    assert report["status"] == "ALTERNATIVE_AVAILABLE"
    assert report["recommended_routes"][0]["route_id"] == "ffprobe_to_ffmpeg_metadata"


def test_missing_ffmpeg_only_offers_deferred_delivery_not_ai_video_generation():
    report = recommend_alternative_routes(
        "ffmpeg", [], required_capabilities=["frame_sequence_export"], quality_floor="allow_deferred"
    )
    assert report["status"] == "ALTERNATIVE_AVAILABLE"
    route = report["recommended_routes"][0]
    assert route["quality_impact"] == "DEFERRED"
    assert route["fallback_tool"] is None
    assert route["automatic_switch_allowed"] is False
    assert "AI video-generation service" in route["limitations"][1]
    assert report["ai_video_generation"] == "PROHIBITED"


def test_missing_ffmpeg_does_not_claim_encoded_video_delivery():
    report = recommend_alternative_routes("ffmpeg", [], quality_floor="allow_deferred")
    assert report["status"] == "NO_SAFE_ALTERNATIVE"


def test_explicit_capability_requirements_are_never_silently_dropped():
    report = recommend_alternative_routes(
        "opentoonz", ["blender"], required_capabilities=["2d_animation", "xsheet_workflow"]
    )
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    assert report["blocked_candidates"][0]["missing_capabilities"] == ["xsheet_workflow"]


def test_tool_inventory_dicts_fail_closed_for_unknown_status():
    report = recommend_alternative_routes(
        "opentoonz", [{"id": "blender", "status": "UNKNOWN"}]
    )
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    assert report["blocked_candidates"][0]["fallback_available"] is False


def test_tool_inventory_dicts_accept_known_statuses():
    report = recommend_alternative_routes(
        "opentoonz", [{"name": "blender", "status": "TEST_PASSED"}]
    )
    assert report["status"] == "ALTERNATIVE_AVAILABLE"


def test_boolean_inventory_requires_literal_true():
    report = recommend_alternative_routes("opentoonz", {"blender": "true"})
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    report = recommend_alternative_routes("opentoonz", {"blender": True})
    assert report["status"] == "ALTERNATIVE_AVAILABLE"


def test_routes_are_deterministic_and_do_not_install_or_access_network():
    first = recommend_alternative_routes("opentoonz", ["krita", "blender"], quality_floor="allow_reduced")
    second = recommend_alternative_routes("opentoonz", ["blender", "krita"], quality_floor="allow_reduced")
    assert first == second
    assert first["installation_performed"] is False
    assert first["network_accessed"] is False
    assert first["automatic_switch_allowed"] is False


@pytest.mark.parametrize("missing", ["python", "ffmpeg", "ffprobe", "krita", "opentoonz", "blender", "pillow"])
def test_known_dependency_ids_have_explicit_catalog_entries(missing):
    report = recommend_alternative_routes(missing, [])
    assert report["missing_dependency"] == missing
    assert report["status"] == "NO_SAFE_ALTERNATIVE"


@pytest.mark.parametrize("missing", ["unknown", "", None])
def test_unknown_dependency_is_rejected(missing):
    with pytest.raises(ValueError, match="Unsupported dependency id"):
        recommend_alternative_routes(missing, [])


def test_invalid_quality_floor_is_rejected():
    with pytest.raises(ValueError, match="quality_floor"):
        recommend_alternative_routes("opentoonz", ["blender"], quality_floor="silent_switch")


def test_invalid_inventory_shape_is_rejected():
    with pytest.raises(ValueError, match="available_tools"):
        recommend_alternative_routes("opentoonz", "blender")
    with pytest.raises(ValueError, match="entries"):
        recommend_alternative_routes("opentoonz", [None])


def test_invalid_capability_shape_is_rejected():
    with pytest.raises(ValueError, match="required_capabilities"):
        recommend_alternative_routes("opentoonz", ["blender"], required_capabilities="2d_animation")


def test_cli_exposes_explicit_quality_aware_alternative_routes(monkeypatch, capsys):
    from studio import cli

    calls = []
    monkeypatch.setattr(cli, "recommend_alternative_routes", lambda *a, **k: (
        calls.append((a, k)) or {
            "status": "ALTERNATIVE_AVAILABLE",
            "automatic_switch_allowed": False,
            "installation_performed": False,
        }
    ))
    assert cli.main([
        "alternative-routes", "opentoonz", "--available-tool", "blender",
        "--quality-floor", "preserve",
    ]) == 0
    assert calls[0][0] == ("opentoonz", ["blender"])
    assert calls[0][1]["quality_floor"] == "preserve"
    assert '"automatic_switch_allowed": false' in capsys.readouterr().out


def test_cli_returns_nonzero_when_no_safe_alternative_exists(monkeypatch, capsys):
    from studio import cli

    monkeypatch.setattr(cli, "recommend_alternative_routes", lambda *a, **k: {
        "status": "NO_SAFE_ALTERNATIVE",
        "automatic_switch_allowed": False,
    })
    assert cli.main(["alternative-routes", "blender"]) == 1
    assert "NO_SAFE_ALTERNATIVE" in capsys.readouterr().out


def test_inventory_status_must_be_a_string():
    report = recommend_alternative_routes(
        "opentoonz", [{"id": "blender", "status": ["TEST_PASSED"]}]
    )
    assert report["status"] == "NO_SAFE_ALTERNATIVE"


def test_cli_auto_detects_local_tools_when_inventory_not_supplied(monkeypatch, capsys):
    from studio import cli

    detected = [{"name": "blender", "status": "TEST_PASSED"}]
    calls = []
    monkeypatch.setattr(cli, "detect_tools", lambda timeout=5: detected)
    monkeypatch.setattr(cli, "recommend_alternative_routes", lambda *a, **k: (
        calls.append((a, k)) or {"status": "ALTERNATIVE_AVAILABLE"}
    ))
    assert cli.main(["alternative-routes", "opentoonz"]) == 0
    assert calls[0][0] == ("opentoonz", detected)
    assert "ALTERNATIVE_AVAILABLE" in capsys.readouterr().out


@pytest.mark.parametrize("status", [
    "INSTALLED", "LAUNCHABLE", "INSTALLED_PROBE_UNSUPPORTED",
    "INSTALLED_PROBE_TIMEOUT", "LAUNCHABLE_VERSION_UNREPORTED",
])
def test_unverified_tool_probe_status_is_not_available(status):
    report = recommend_alternative_routes(
        "opentoonz", [{"id": "blender", "status": status}]
    )
    assert report["status"] == "NO_SAFE_ALTERNATIVE"


def test_deferred_policy_does_not_implicitly_allow_reduced_quality():
    report = recommend_alternative_routes(
        "opentoonz", ["krita"], quality_floor="allow_deferred"
    )
    assert report["status"] == "NO_SAFE_ALTERNATIVE"
    assert any("QUALITY_FLOOR_NOT_MET" in item["blockers"] for item in report["blocked_candidates"])
