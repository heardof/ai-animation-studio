from pathlib import Path

import pytest

from studio import venv_manager


def test_venv_setup_defaults_to_read_only_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(venv_manager.sys, "executable", "/usr/bin/python-test")
    result = venv_manager.apply_venv_setup(tmp_path)
    assert result["dry_run"] is True
    assert result["apply_required"] is True
    assert result["ai_video_generation"] == "PROHIBITED"
    assert result["environment_path"] == str(tmp_path / ".venv")
    assert result["commands"][0] == [
        "/usr/bin/python-test", "-m", "venv", str(tmp_path / ".venv")
    ]
    assert result["system_python_modified"] is False
    assert not (tmp_path / ".venv").exists()


def test_venv_plan_selects_only_declared_optional_extra(tmp_path):
    base = venv_manager.build_venv_plan(tmp_path)
    images = venv_manager.build_venv_plan(tmp_path, with_images=True)
    signatures = venv_manager.build_venv_plan(tmp_path, with_signatures=True)
    both = venv_manager.build_venv_plan(tmp_path, with_images=True, with_signatures=True)
    assert base["install_target"] == "."
    assert images["install_target"] == ".[images]"
    assert signatures["install_target"] == ".[signatures]"
    assert both["install_target"] == ".[images,signatures]"
    assert "Pillow" not in str(base["commands"])


def test_apply_requires_explicit_flag(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(venv_manager.subprocess, "run",
                        lambda *args, **kwargs: calls.append((args, kwargs)))
    result = venv_manager.apply_venv_setup(tmp_path, apply=False)
    assert result["dry_run"] is True
    assert calls == []


def test_apply_creates_and_installs_inside_project_venv(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if command[1:3] == ["-m", "venv"]:
            target = Path(command[-1])
            target.mkdir()
            (target / "pyvenv.cfg").write_text("home = test\n", encoding="utf-8")
            scripts = "Scripts" if venv_manager.os.name == "nt" else "bin"
            python_name = "python.exe" if venv_manager.os.name == "nt" else "python"
            interpreter_dir = target / scripts
            interpreter_dir.mkdir()
            (interpreter_dir / python_name).write_text("test interpreter", encoding="utf-8")
        elif command[-1] == "-e":
            raise AssertionError("Unexpected malformed install command")
        return type("Result", (), {"returncode": 0, "stdout": "ok", "stderr": ""})()

    monkeypatch.setattr(venv_manager.subprocess, "run", fake_run)
    result = venv_manager.apply_venv_setup(tmp_path, with_images=True, apply=True)
    assert result["status"] == "APPLIED"
    assert result["installation_performed"] is True
    assert len(calls) == 2
    assert calls[0][0][1:3] == ["-m", "venv"]
    scripts = "Scripts" if venv_manager.os.name == "nt" else "bin"
    python_name = "python.exe" if venv_manager.os.name == "nt" else "python"
    assert calls[1][0][0] == str(tmp_path / ".venv" / scripts / python_name)
    assert calls[1][0][-1] == ".[images]"
    assert all(kwargs["shell"] is False for _, kwargs in calls)
    assert all(kwargs["cwd"] == str(tmp_path) for _, kwargs in calls)


def test_existing_venv_is_reused_without_recreation(tmp_path, monkeypatch):
    target = tmp_path / ".venv"
    target.mkdir()
    (target / "pyvenv.cfg").write_text("home = test\n", encoding="utf-8")
    scripts = "Scripts" if venv_manager.os.name == "nt" else "bin"
    python_name = "python.exe" if venv_manager.os.name == "nt" else "python"
    interpreter_dir = target / scripts
    interpreter_dir.mkdir()
    (interpreter_dir / python_name).write_text("test interpreter", encoding="utf-8")
    calls = []
    monkeypatch.setattr(venv_manager.subprocess, "run", lambda command, **kwargs:
                        calls.append(command) or type("Result", (), {
                            "returncode": 0, "stdout": "", "stderr": ""
                        })())
    result = venv_manager.apply_venv_setup(tmp_path, apply=True)
    assert result["status"] == "APPLIED"
    assert len(calls) == 1
    scripts = "Scripts" if venv_manager.os.name == "nt" else "bin"
    python_name = "python.exe" if venv_manager.os.name == "nt" else "python"
    assert calls[0][0] == str(target / scripts / python_name)


def test_refuses_unrelated_or_symlinked_venv_path(tmp_path):
    target = tmp_path / ".venv"
    target.mkdir()
    (target / "keep.txt").write_text("do not overwrite", encoding="utf-8")
    with pytest.raises(ValueError, match="not a Python virtual environment"):
        venv_manager.build_venv_plan(tmp_path)
    assert (target / "keep.txt").read_text(encoding="utf-8") == "do not overwrite"


def test_install_failure_is_reported_and_environment_is_retained(tmp_path, monkeypatch):
    def fake_run(command, **kwargs):
        if command[1:3] == ["-m", "venv"]:
            target = Path(command[-1])
            target.mkdir()
            (target / "pyvenv.cfg").write_text("home = test\n", encoding="utf-8")
            scripts = "Scripts" if venv_manager.os.name == "nt" else "bin"
            python_name = "python.exe" if venv_manager.os.name == "nt" else "python"
            interpreter_dir = target / scripts
            interpreter_dir.mkdir()
            (interpreter_dir / python_name).write_text("test interpreter", encoding="utf-8")
            return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        return type("Result", (), {"returncode": 1, "stdout": "", "stderr": "index unavailable"})()

    monkeypatch.setattr(venv_manager.subprocess, "run", fake_run)
    result = venv_manager.apply_venv_setup(tmp_path, apply=True)
    assert result["status"] == "FAILED"
    assert result["installation_performed"] is True
    assert (tmp_path / ".venv" / "pyvenv.cfg").is_file()
    assert "index unavailable" in result["command_results"][-1]["stderr_tail"]


def test_venv_setup_cli_defaults_to_dry_run_and_requires_apply_flag():
    from studio.cli import build_parser

    args = build_parser().parse_args(["--root", "./workspace", "venv-setup"])
    assert args.command == "venv-setup"
    assert args.root == "./workspace"
    assert args.apply is False
    assert args.with_images is False
    assert args.with_signatures is False
    args = build_parser().parse_args([
        "--root", "./workspace", "venv-setup", "--apply", "--with-images", "--with-signatures", "--timeout", "60"
    ])
    assert args.apply is True
    assert args.with_images is True
    assert args.with_signatures is True
    assert args.timeout == 60


def test_refuses_existing_venv_without_interpreter(tmp_path):
    target = tmp_path / ".venv"
    target.mkdir()
    (target / "pyvenv.cfg").write_text("home = test\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing its Python interpreter"):
        venv_manager.build_venv_plan(tmp_path)


def test_refuses_symlinked_venv_path(tmp_path):
    target = tmp_path / ".venv"
    other = tmp_path / "other"
    other.mkdir()
    try:
        target.symlink_to(other, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not available for this test account")
    with pytest.raises(ValueError, match="symlink"):
        venv_manager.build_venv_plan(tmp_path)


def test_does_not_run_pip_when_venv_creation_did_not_create_interpreter(tmp_path, monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        target = Path(command[-1])
        target.mkdir()
        (target / "pyvenv.cfg").write_text("home = test\\n", encoding="utf-8")
        return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    monkeypatch.setattr(venv_manager.subprocess, "run", fake_run)
    result = venv_manager.apply_venv_setup(tmp_path, apply=True)
    assert result["status"] == "FAILED"
    assert result["installation_performed"] is False
    assert len(calls) == 1
    assert calls[0][1:3] == ["-m", "venv"]


def test_venv_setup_cli_returns_nonzero_when_apply_fails(tmp_path, monkeypatch):
    from studio import cli

    monkeypatch.setattr(cli, "apply_venv_setup", lambda *args, **kwargs: {
        "status": "FAILED", "error": "simulated failure"
    })
    assert cli.main(["--root", str(tmp_path), "venv-setup", "--apply"]) == 1


def test_venv_setup_cli_returns_zero_for_dry_run(tmp_path, monkeypatch):
    from studio import cli

    monkeypatch.setattr(cli, "apply_venv_setup", lambda *args, **kwargs: {
        "status": "READY_TO_APPLY", "dry_run": True
    })
    assert cli.main(["--root", str(tmp_path), "venv-setup"]) == 0
