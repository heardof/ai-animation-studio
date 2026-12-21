import json
import subprocess
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio import install_verification as verification
from studio.install_verification import (
    verify_installed_tool,
    verify_installation_result,
)


def _executable(tmp_path, monkeypatch, name):
    path = tmp_path / (name + (".exe" if __import__("os").name == "nt" else ""))
    path.write_text("test stub", encoding="utf-8")
    monkeypatch.setattr(verification.shutil, "which", lambda candidate: str(path))
    return path


def _result(code=0, stdout="", stderr=""):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


def test_ffmpeg_version_and_deterministic_null_render_smoke(tmp_path, monkeypatch):
    executable = _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []

    def runner(command, **kwargs):
        calls.append((command, kwargs))
        assert kwargs["shell"] is False
        assert Path(kwargs["env"]["HOME"]).is_relative_to(Path(kwargs["cwd"]))
        assert Path(kwargs["env"]["APPDATA"]).is_dir()
        assert Path(kwargs["env"]["BLENDER_USER_CONFIG"]).is_dir()
        if len(calls) == 1:
            assert command == [str(executable), "-version"]
            return _result(stdout="ffmpeg version 7.1")
        assert command[1:5] == ["-hide_banner", "-loglevel", "error", "-f"]
        assert command[-2:] == ["null", "-"]
        return _result()

    report = verify_installed_tool("ffmpeg", expected_version="7.1", runner=runner)
    assert report["status"] == "VERIFIED"
    assert report["verified"] is True
    assert report["version_matches"] is True
    assert report["smoke_test"]["kind"] == "DETERMINISTIC_NULL_RENDER"
    assert report["smoke_test"]["writes_output_file"] is False
    assert len(calls) == 2
    assert report["network_accessed"] is False
    assert report["installation_performed"] is False


def test_ffprobe_smoke_uses_and_removes_temporary_wav(tmp_path, monkeypatch):
    executable = _executable(tmp_path, monkeypatch, "ffprobe")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        assert kwargs["shell"] is False
        assert Path(kwargs["env"]["HOME"]).is_relative_to(Path(kwargs["cwd"]))
        if len(calls) == 1:
            return _result(stdout="ffprobe version 7.1")
        sample = Path(command[-1])
        assert sample.exists()
        with wave.open(str(sample), "rb") as source:
            assert source.getnchannels() == 1
            assert source.getframerate() == 8000
            assert source.getnframes() == 800
        return _result(stdout=json.dumps({"format": {"format_name": "wav"}}))

    report = verify_installed_tool("ffprobe", runner=runner)
    assert report["status"] == "VERIFIED"
    assert report["smoke_test"]["kind"] == "TEMPORARY_WAV_PROBE"
    assert report["smoke_test"]["temporary_fixture_removed"] is True
    assert not Path(calls[1][-1]).exists()


def test_blender_runs_fixed_headless_factory_startup_smoke(tmp_path, monkeypatch):
    executable = _executable(tmp_path, monkeypatch, "blender")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        assert Path(kwargs["env"]["HOME"]).is_relative_to(Path(kwargs["cwd"]))
        if len(calls) == 1:
            return _result(stdout="Blender 4.3.0")
        assert command[1:4] == ["--background", "--factory-startup", "--python-expr"]
        assert command[-1] == "import bpy; assert bpy.app.version; print('AIANIM_SMOKE_OK')"
        return _result(stdout="AIANIM_SMOKE_OK")

    report = verify_installed_tool("blender", expected_version="4.3", runner=runner)
    assert report["status"] == "VERIFIED"
    assert report["smoke_test"]["kind"] == "HEADLESS_FACTORY_STARTUP"


@pytest.mark.parametrize("tool_id", ["krita", "opentoonz"])
def test_gui_tools_report_version_only_without_claiming_full_smoke(tmp_path, monkeypatch, tool_id):
    executable = _executable(tmp_path, monkeypatch, tool_id)
    report = verify_installed_tool(
        tool_id, runner=lambda command, **kwargs: _result(stdout=tool_id + " version 1.0")
    )
    assert report["status"] == "PARTIAL_VERSION_ONLY"
    assert report["verified"] is False
    assert report["smoke_test"]["status"] == "NOT_AVAILABLE"
    assert report["executable"] == str(executable.resolve())


def test_missing_tool_is_not_found_and_does_not_run(tmp_path, monkeypatch):
    monkeypatch.setattr(verification.shutil, "which", lambda _: None)
    calls = []
    report = verify_installed_tool("ffmpeg", runner=lambda *a, **k: calls.append(a))
    assert report["status"] == "NOT_FOUND"
    assert calls == []


def test_expected_version_mismatch_is_not_verified(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []

    def runner(command, **kwargs):
        calls.append(command)
        return _result(stdout="ffmpeg version 6.0") if len(calls) == 1 else _result()

    report = verify_installed_tool("ffmpeg", expected_version="7.0", runner=runner)
    assert report["status"] == "VERSION_MISMATCH"
    assert report["version_matches"] is False
    assert report["verified"] is False


def test_version_probe_nonzero_fails_closed(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []
    report = verify_installed_tool(
        "ffmpeg", runner=lambda command, **kwargs: calls.append(command) or _result(1, stderr="probe failed")
    )
    assert report["status"] == "VERSION_PROBE_FAILED"
    assert report["smoke_test"]["status"] == "NOT_RUN"
    assert len(calls) == 1


def test_version_probe_timeout_is_reported(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")

    def runner(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    report = verify_installed_tool("ffmpeg", runner=runner)
    assert report["status"] == "VERSION_PROBE_TIMEOUT"


def test_smoke_test_failure_is_not_verified(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []
    report = verify_installed_tool(
        "ffmpeg",
        runner=lambda command, **kwargs: calls.append(command) or (
            _result(stdout="ffmpeg version 7.1") if len(calls) == 1 else _result(1, stderr="encoder unavailable")
        ),
    )
    assert report["status"] == "SMOKE_TEST_FAILED"
    assert report["verified"] is False
    assert report["smoke_test"]["status"] == "FAILED"


def test_output_secrets_are_redacted(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []
    report = verify_installed_tool(
        "ffmpeg",
        runner=lambda command, **kwargs: calls.append(command) or (
            _result(stdout='ffmpeg version 7.1 token="secret-value"') if len(calls) == 1 else
            _result(stderr="password=hunter2")
        ),
    )
    assert "secret-value" not in report["version"]
    assert "secret-value" not in report["version_probe"]["stdout_tail"]
    assert "hunter2" not in report["smoke_test"]["stderr_tail"]


def test_timeout_must_be_finite_and_within_bounds():
    with pytest.raises(ValueError):
        verify_installed_tool("ffmpeg", timeout_seconds=0)
    with pytest.raises(ValueError):
        verify_installed_tool("ffmpeg", timeout_seconds=1801)
    with pytest.raises(ValueError):
        verify_installed_tool("ffmpeg", timeout_seconds=float("inf"))


def test_unknown_tool_is_rejected():
    with pytest.raises(ValueError, match="Unsupported tool id"):
        verify_installed_tool("unknown")


@pytest.mark.parametrize("execution_result", [
    {"status": "FAILED", "installation_performed": False},
    {"status": "SUCCEEDED", "installation_performed": False},
    {"status": "DRY_RUN", "installation_performed": False},
])
def test_post_install_verification_requires_successful_install(execution_result):
    report = verify_installation_result(
        {"dependency_id": "ffmpeg"}, execution_result,
        runner=lambda *a, **k: pytest.fail("must not run verification"),
    )
    assert report["status"] == "NOT_RUN_INSTALLATION_NOT_SUCCEEDED"
    assert report["verified"] is False


def test_post_install_verification_runs_only_after_success(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "ffmpeg")
    calls = []
    report = verify_installation_result(
        {"dependency_id": "ffmpeg"},
        {"status": "SUCCEEDED", "installation_performed": True, "dependency_id": "ffmpeg"},
        runner=lambda command, **kwargs: calls.append(command) or (
            _result(stdout="ffmpeg version 7.1") if len(calls) == 1 else _result()
        ),
    )
    assert report["status"] == "VERIFIED"
    assert len(calls) == 2


def test_cli_verify_installation_is_registered_and_read_only():
    from studio.cli import build_parser

    args = build_parser().parse_args([
        "verify-installation", "ffmpeg", "--expected-version", "7.1", "--timeout", "60"
    ])
    assert args.command == "verify-installation"
    assert args.dependency_id == "ffmpeg"
    assert args.expected_version == "7.1"
    assert args.timeout == 60


def test_cli_runs_read_only_installation_verification(monkeypatch, capsys):
    from studio import cli

    calls = []
    monkeypatch.setattr(cli, "verify_installed_tool", lambda *a, **k: (
        calls.append((a, k)) or {"status": "VERIFIED", "verified": True, "read_only": True}
    ))
    assert cli.main(["verify-installation", "ffmpeg", "--expected-version", "7.1"]) == 0
    assert calls[0][0] == ("ffmpeg",)
    assert calls[0][1]["expected_version"] == "7.1"
    assert '"verified": true' in capsys.readouterr().out


def test_cli_returns_nonzero_when_tool_verification_is_partial(monkeypatch, capsys):
    from studio import cli

    monkeypatch.setattr(cli, "verify_installed_tool", lambda *a, **k: (
        {"status": "PARTIAL_VERSION_ONLY", "verified": False, "read_only": True}
    ))
    assert cli.main(["verify-installation", "krita"]) == 1
    assert "PARTIAL_VERSION_ONLY" in capsys.readouterr().out


def test_authorization_bearer_tokens_are_redacted():
    from studio.install_verification import _redact

    redacted = _redact("authorization: Bearer bearer-secret")
    assert "bearer-secret" not in redacted
    assert "[REDACTED]" in redacted


def test_post_install_verification_rejects_different_dependency_result():
    report = verify_installation_result(
        {"dependency_id": "ffmpeg"},
        {"status": "SUCCEEDED", "installation_performed": True, "dependency_id": "blender"},
        runner=lambda *a, **k: pytest.fail("must not run verification"),
    )
    assert report["status"] == "NOT_RUN_DEPENDENCY_MISMATCH"


def test_version_only_probe_uses_and_cleans_temporary_user_profile(tmp_path, monkeypatch):
    _executable(tmp_path, monkeypatch, "krita")
    captured = {}

    def runner(command, **kwargs):
        captured["cwd"] = Path(kwargs["cwd"])
        captured["home"] = Path(kwargs["env"]["HOME"])
        captured["appdata"] = Path(kwargs["env"]["APPDATA"])
        assert captured["home"].is_relative_to(captured["cwd"])
        assert captured["appdata"].is_relative_to(captured["cwd"])
        return _result(stdout="Krita version 5.2")

    report = verify_installed_tool("krita", runner=runner)
    assert report["status"] == "PARTIAL_VERSION_ONLY"
    assert not captured["cwd"].exists()
    assert not captured["home"].exists()
