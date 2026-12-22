import json

from studio import bootstrap, environment, tools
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
    assert report["dependencies"]["installation_performed"] is False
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
    assert result["network"]["status"] == "NOT_REQUESTED"


def test_environment_check_cli_is_registered():
    args = build_parser().parse_args(["--root", "./workspace", "environment-check"])
    assert args.command == "environment-check"
    assert args.root == "./workspace"
    args = build_parser().parse_args(["environment-check", "--network-target", "example.com:443"])
    assert args.network_target == ["example.com:443"]



def test_network_probe_uses_dns_and_tcp_without_sending_payload(monkeypatch):
    calls = []
    monkeypatch.setattr(bootstrap, "_resolve_with_timeout",
                        lambda host, timeout: ("RESOLVED", ("127.0.0.1", 0)))

    class FakeSocket:
        def settimeout(self, timeout):
            calls.append(("timeout", timeout))

        def connect(self, address):
            calls.append(("connect", address))

        def close(self):
            calls.append(("close",))

    monkeypatch.setattr(bootstrap.socket, "socket", lambda *args: FakeSocket())
    result = bootstrap.detect_network(["example.test:443"], timeout=20)
    assert result["status"] == "REACHABLE"
    assert result["targets"][0]["dns_resolution"] == "RESOLVED"
    assert result["targets"][0]["connectivity"] == "REACHABLE"
    assert result["timeout_seconds"] == 5.0
    assert result["payload_sent"] is False
    assert calls[-1] == ("close",)


def test_network_probe_rejects_invalid_targets_and_limits_count(monkeypatch):
    calls = []
    monkeypatch.setattr(bootstrap, "_resolve_with_timeout",
                        lambda host, timeout: calls.append(host) or ("FAILED", None))
    result = bootstrap.detect_network(["bad target:443", "host:0", "a.test:443",
                                       "b.test:443", "c.test:443", "d.test:443",
                                       "e.test:443"], timeout=0.2)
    assert len(result["targets"]) == 5
    assert calls == ["a.test", "b.test", "c.test"]
    assert result["targets"][0]["dns_resolution"] == "INVALID_TARGET"


def test_network_probe_dns_timeout_does_not_attempt_tcp(monkeypatch):
    monkeypatch.setattr(bootstrap, "_resolve_with_timeout", lambda host, timeout: ("TIMEOUT", None))
    result = bootstrap.detect_network(["slow.test:443"], timeout=0.2)
    assert result["targets"][0]["dns_resolution"] == "TIMEOUT"
    assert result["targets"][0]["connectivity"] == "NOT_TESTED"



def test_hardware_inventory_reports_ram_gpu_vram_driver_and_backends(monkeypatch):
    import io

    monkeypatch.setattr(environment.platform, "system", lambda: "Linux")
    monkeypatch.setattr(environment.os, "sysconf", lambda key: 100 if key == "SC_PHYS_PAGES" else 4096, raising=False)
    monkeypatch.setattr("builtins.open", lambda *args, **kwargs: io.StringIO(
        "MemTotal: 400 kB\nMemAvailable: 200 kB\n"))
    monkeypatch.setattr(environment.shutil, "which",
                        lambda name: "/usr/bin/nvidia-smi" if name == "nvidia-smi" else None)

    def fake_run(command, **kwargs):
        assert "memory.total,driver_version" in command[1]
        class Result:
            returncode = 0
            stdout = "NVIDIA Test GPU, 8192, 555.42\n"
            stderr = ""
        return Result()

    monkeypatch.setattr(environment.subprocess, "run", fake_run)
    monkeypatch.setattr(environment.importlib.util, "find_spec", lambda name: None)
    result = environment.detect_environment()

    assert result["cpu_count"] == environment.os.cpu_count()
    assert result["memory"]["total_bytes"] == 409600
    assert result["memory"]["available_bytes"] == 204800
    assert result["gpu"][0]["name"] == "NVIDIA Test GPU"
    assert result["gpu"][0]["vram_bytes"] == 8192 * 1024 * 1024
    assert result["gpu"][0]["driver_version"] == "555.42"
    assert result["backends"]["cuda"] is True
    assert result["hardware_probe_status"]["backend_detection"] == "BINARY_OR_MODULE_PRESENCE_ONLY"


def test_hardware_inventory_handles_missing_gpu_tools(monkeypatch):
    monkeypatch.setattr(environment.shutil, "which", lambda name: None)
    monkeypatch.setattr(environment.importlib.util, "find_spec", lambda name: None)
    result = environment.detect_environment()
    assert result["gpu"] == []
    assert result["backends"]["cuda"] is False
    assert result["backends"]["rocm"] is False



def test_package_manager_detection_does_not_add_macos_support(monkeypatch):
    monkeypatch.setattr(bootstrap.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(bootstrap.shutil, "which", lambda name: "/usr/local/bin/brew")
    result = bootstrap.detect_package_managers()
    assert result["platform"] == "Darwin"
    assert result["available"] == []



def test_creative_tool_inventory_reuses_adapters_and_probes_ffmpeg_capabilities(monkeypatch):
    monkeypatch.setattr(tools, "probe_krita", lambda timeout: {
        "status": "TEST_PASSED", "path": "/krita", "version": "Krita 5", "tested": True})
    monkeypatch.setattr(tools, "probe_opentoonz", lambda timeout: {
        "status": "INSTALLED_PROBE_UNSUPPORTED", "path": "/opentoonz",
        "version": None, "tested": False, "automation": "NOT_IMPLEMENTED"})
    monkeypatch.setattr(tools.shutil, "which",
                        lambda name: "/bin/" + name if name in ("blender", "ffmpeg", "ffprobe") else None)

    def fake_run(command, **kwargs):
        if command[0].endswith("ffmpeg") and "-encoders" in command:
            output = " V..... libx264 H.264 encoder\n V..... prores_ks Apple ProRes\n"
        else:
            output = "tool version 1.0\n"
        return type("Result", (), {"returncode": 0, "stdout": output, "stderr": ""})()

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    result = {item["name"]: item for item in tools.detect_tools(timeout=0.5)}
    assert result["krita"]["status"] == "TEST_PASSED"
    assert result["opentoonz"]["automation"] == "NOT_IMPLEMENTED"
    assert result["blender"]["version"] == "tool version 1.0"
    assert result["ffmpeg"]["capabilities"]["status"] == "PROBED"
    assert result["ffmpeg"]["capabilities"]["encoders"]["libx264"] is True
    assert result["ffmpeg"]["capabilities"]["encoders"]["libx265"] is False
    assert result["ffprobe"]["status"] == "TEST_PASSED"


def test_ffmpeg_and_ffprobe_are_probed_with_their_documented_single_dash_version_flag(monkeypatch):
    # A real FFmpeg 9.1 workstation build exits with "Option not found" for --version.
    from types import SimpleNamespace

    monkeypatch.setattr(tools, "probe_krita", lambda timeout: {"status": "NOT_FOUND"})
    monkeypatch.setattr(tools, "probe_opentoonz", lambda timeout: {"status": "NOT_FOUND"})
    monkeypatch.setattr(tools.shutil, "which",
                        lambda name: "/bin/" + name if name in ("blender", "ffmpeg", "ffprobe") else None)
    calls = []

    def modern_builds(command, **kwargs):
        calls.append(command)
        if "-encoders" in command:
            return SimpleNamespace(returncode=0, stdout=b" V..... libx264 H.264 encoder", stderr=b"")
        expected = "--version" if command[0].endswith("blender") else "-version"
        if command[1] != expected:
            return SimpleNamespace(returncode=1, stdout=b"", stderr=b"Error splitting the argument list: Option not found")
        return SimpleNamespace(returncode=0, stdout=b"tool version 9.1", stderr=b"")

    monkeypatch.setattr(tools.subprocess, "run", modern_builds)
    result = {item["name"]: item for item in tools.detect_tools(timeout=0.5)}
    assert [command[1:] for command in calls] == [
        ["--version"], ["-version"], ["-hide_banner", "-encoders"], ["-version"]]
    assert result["blender"]["status"] == "TEST_PASSED"
    assert result["ffmpeg"]["status"] == result["ffprobe"]["status"] == "TEST_PASSED"
    assert result["ffmpeg"]["version"] == result["ffprobe"]["version"] == "tool version 9.1"
    assert result["ffmpeg"]["capabilities"] == {"status": "PROBED", "encoders": {
        codec: codec == "libx264" for codec in ("libx264", "libx265", "libvpx-vp9", "libaom-av1",
                                                 "prores_ks", "gif", "png", "ffv1")}}



def test_dependency_resolver_classifies_tiers_and_resolves_capabilities():
    from studio.dependencies import build_dependency_report

    report = build_dependency_report([
        {"name": "ffmpeg", "status": "NOT_FOUND"},
        {"name": "ffprobe", "status": "TEST_PASSED"},
        {"name": "krita", "status": "NOT_FOUND"},
        {"name": "opentoonz", "status": "INSTALLED_PROBE_UNSUPPORTED"},
        {"name": "blender", "status": "TEST_PASSED"},
    ], python_available=True, pillow_available=False)
    inventory = {item["id"]: item for item in report["inventory"]}
    assert inventory["ffmpeg"]["tier"] == "required"
    assert inventory["krita"]["tier"] == "recommended"
    assert inventory["pillow"]["tier"] == "optional"
    assert report["capabilities"]["video_rendering"]["status"] == "UNAVAILABLE"
    assert report["capabilities"]["render_validation"]["status"] == "READY"
    assert report["capabilities"]["raster_drawing"]["status"] == "DEGRADED"
    assert report["capabilities"]["2d_animation"]["status"] == "READY"
    assert report["capabilities"]["image_preview"]["status"] == "READY"
    assert report["installation_performed"] is False
    assert report["ai_video_generation"] == "PROHIBITED"



def test_install_plan_is_dry_run_and_does_not_guess_package_metadata():
    from studio.install_plan import build_install_plan

    report = {
        "host": {"system": "Windows", "package_managers": {
            "available": [{"name": "winget"}, {"name": "scoop"}]}},
        "dependencies": {"inventory": [
            {"id": "python", "tier": "required", "kind": "runtime", "available": True},
            {"id": "ffmpeg", "tier": "required", "kind": "external_tool", "available": False},
            {"id": "krita", "tier": "recommended", "kind": "external_tool", "available": False},
            {"id": "blender", "tier": "recommended", "kind": "external_tool", "available": False},
            {"id": "opentoonz", "tier": "recommended", "kind": "external_tool", "available": False},
            {"id": "pillow", "tier": "optional", "kind": "python_package", "available": False},
        ]},
    }
    plan = build_install_plan(report)
    assert plan["dry_run"] is True
    assert plan["installation_performed"] is False
    assert plan["system_configuration_changed"] is False
    assert plan["ai_video_generation"] == "PROHIBITED"
    items = {item["dependency_id"]: item for item in plan["items"]}
    assert set(items) == {"ffmpeg", "krita", "blender", "opentoonz"}
    assert items["ffmpeg"]["package_id"] == "Gyan.FFmpeg"
    assert items["ffmpeg"]["license"].startswith("GPL-3.0")
    assert items["ffmpeg"]["privilege"] == "PORTABLE_ARCHIVE"
    assert items["krita"]["package_id"] == "KDE.Krita"
    assert items["blender"]["package_id"] == "BlenderFoundation.Blender"
    assert items["opentoonz"]["package_id"] is None
    assert items["opentoonz"]["status"] == "PACKAGE_METADATA_REQUIRED"
    assert all(item["install_command"] is None for item in plan["items"])
    assert all(item["approval_required"] for item in plan["items"])
    assert plan["summary"]["ready_to_install"] == 0
    assert plan["package_manager_candidates"] == ["winget", "scoop"]


def test_install_plan_marks_unsupported_platform_and_optional_selection():
    from studio.install_plan import build_install_plan

    report = {
        "host": {"system": "Darwin", "package_managers": {
            "available": [{"name": "brew"}]}},
        "dependencies": {"inventory": [
            {"id": "ffmpeg", "tier": "required", "kind": "external_tool", "available": False},
            {"id": "pillow", "tier": "optional", "kind": "python_package", "available": False},
        ]},
    }
    plan = build_install_plan(report, include_optional=True)
    assert plan["platform_supported"] is False
    assert [item["status"] for item in plan["items"]] == [
        "UNSUPPORTED_PLATFORM", "UNSUPPORTED_PLATFORM"
    ]
    assert all(item["install_command"] is None for item in plan["items"])


def test_install_plan_cli_is_registered_and_read_only():
    args = build_parser().parse_args(["install-plan", "--include-optional"])
    assert args.command == "install-plan"
    assert args.include_optional is True
    args = build_parser().parse_args(["install-plan", "--required-only"])
    assert args.required_only is True



def test_linux_distribution_detection_reads_os_release_without_execution(tmp_path, monkeypatch):
    from studio import bootstrap

    release = tmp_path / "os-release"
    release.write_text(
        'NAME="Ubuntu"\nID=ubuntu\nID_LIKE="debian"\nVERSION_ID="24.04"\n'
        'PRETTY_NAME="Ubuntu 24.04 LTS"\nEVIL=$(touch /tmp/aianim-should-not-run)\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(bootstrap.platform, "system", lambda: "Linux")
    result = bootstrap.detect_linux_distribution(str(release))
    assert result == {
        "status": "AVAILABLE",
        "id": "ubuntu",
        "id_like": ["debian"],
        "version_id": "24.04",
        "pretty_name": "Ubuntu 24.04 LTS",
    }


def test_linux_distribution_detection_is_not_applicable_outside_linux(monkeypatch):
    from studio import bootstrap

    monkeypatch.setattr(bootstrap.platform, "system", lambda: "Windows")
    assert bootstrap.detect_linux_distribution() is None


def test_install_plan_uses_apt_candidates_only_for_debian_family():
    from studio.install_plan import build_install_plan

    report = {
        "host": {
            "system": "Linux",
            "linux_distribution": {
                "id": "ubuntu", "id_like": ["debian"],
            },
            "package_managers": {"available": [{"name": "apt"}]},
        },
        "dependencies": {"inventory": [
            {"id": "ffmpeg", "tier": "required", "kind": "external_tool", "available": False},
            {"id": "ffprobe", "tier": "required", "kind": "external_tool", "available": False},
            {"id": "krita", "tier": "recommended", "kind": "external_tool", "available": False},
            {"id": "blender", "tier": "recommended", "kind": "external_tool", "available": False},
            {"id": "opentoonz", "tier": "recommended", "kind": "external_tool", "available": False},
        ]},
    }
    plan = build_install_plan(report)
    items = {item["dependency_id"]: item for item in plan["items"]}
    assert items["ffmpeg"]["package_manager"] == "apt"
    assert items["ffmpeg"]["package_id"] == "ffmpeg"
    assert "packages.ubuntu.com" in items["ffmpeg"]["source_url"]
    assert items["ffprobe"]["package_id"] == "ffmpeg"
    assert items["krita"]["package_id"] == "krita"
    assert items["blender"]["package_id"] == "blender"
    assert items["opentoonz"]["package_id"] is None
    assert items["opentoonz"]["status"] == "PACKAGE_METADATA_REQUIRED"
    assert all(item["install_command"] is None for item in items.values())
    assert all(item["approval_required"] for item in items.values())
    assert plan["installation_performed"] is False
    assert plan["summary"]["ready_to_install"] == 0
    assert plan["summary"]["candidates_requiring_review"] == 4


def test_install_plan_does_not_apply_apt_catalog_to_fedora():
    from studio.install_plan import build_install_plan

    report = {
        "host": {
            "system": "Linux",
            "linux_distribution": {"id": "fedora", "id_like": []},
            "package_managers": {"available": [{"name": "dnf"}]},
        },
        "dependencies": {"inventory": [
            {"id": "ffmpeg", "tier": "required", "kind": "external_tool", "available": False},
        ]},
    }
    item = build_install_plan(report)["items"][0]
    assert item["package_id"] is None
    assert item["status"] == "PACKAGE_METADATA_REQUIRED"
    assert item["install_command"] is None
