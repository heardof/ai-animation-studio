import json

from studio import bootstrap
from studio.cli import build_parser


def test_environment_report_has_stable_contract_and_preserves_legacy_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(bootstrap, "detect_environment", lambda timeout: {
        "checked_at": "2026-01-01T00:00:00+00:00", "os": "Linux", "system": "Linux",
        "release": "test", "machine": "x86_64", "cpu_count": 4,
        "memory": {"total_bytes": 1024, "available_bytes": 512},
        "gpu": [], "backends": {"cuda": False, "rocm": False, "directml": False},
    })
    monkeypatch.setattr(bootstrap, "detect_tools", lambda timeout: [
        {"name": "ffmpeg", "status": "NOT_FOUND", "path": None, "version": None, "tested": False}
    ])
    monkeypatch.setattr(bootstrap, "detect_shell", lambda timeout: {"detected": True, "available": []})
    monkeypatch.setattr(bootstrap, "detect_package_managers", lambda timeout: {"platform": "Linux", "available": []})

    report = bootstrap.build_environment_report(tmp_path)

    assert report["schema_version"] == "1.0"
    assert report["report_type"] == "environment_bootstrap"
    assert report["root"] == str(tmp_path.resolve())
    assert report["host"]["architecture"] == "x86_64"
    assert report["hardware"]["cpu_count"] == 4
    assert report["tools"][0]["name"] == "ffmpeg"
    assert report["environment"]["system"] == "Linux"
    assert report["safety"]["installation_performed"] is False
    assert report["safety"]["ai_video_generation"] == "PROHIBITED"
    json.dumps(report)


def test_package_manager_probe_only_runs_version_commands(monkeypatch):
    calls = []
    monkeypatch.setattr(bootstrap.platform, "system", lambda: "Linux")
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: "/usr/bin/" + name if name == "apt-get" else None)

    def fake_run(command, **kwargs):
        calls.append(command)
        class Result:
            returncode = 0
            stdout = "apt 2.0"
            stderr = ""
        return Result()

    monkeypatch.setattr(bootstrap.subprocess, "run", fake_run)
    result = bootstrap.detect_package_managers()

    assert result["available"][0]["name"] == "apt"
    assert result["available"][0]["version"] == "apt 2.0"
    assert calls == [["/usr/bin/apt-get", "--version"]]
    assert not any("install" in part.lower() for call in calls for part in call)


def test_development_runtime_reports_python_git_disk_and_unprobed_network(tmp_path, monkeypatch):
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: None)
    result = bootstrap.detect_development_runtime(tmp_path)

    assert result["python"]["executable"]
    assert isinstance(result["python"]["virtual_environment"], bool)
    assert result["git"]["status"] == "NOT_FOUND"
    assert result["disk"]["free_bytes"] >= 0
    assert result["network"]["dns_resolution"] == "NOT_PROBED"
    assert result["network"]["connectivity"] == "NOT_TESTED"


def test_environment_check_cli_is_registered():
    args = build_parser().parse_args(["--root", "./workspace", "environment-check"])
    assert args.command == "environment-check"
    assert args.root == "./workspace"
