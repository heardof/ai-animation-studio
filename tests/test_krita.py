from pathlib import Path
import zipfile
import pytest

from studio.krita import (KritaError, create_ora_template, export_document,
                          find_krita, probe_krita)


def test_ora_template_has_three_layers_and_valid_png(tmp_path):
    result = create_ora_template(tmp_path / "starter.ora", 320, 240)
    assert result["status"] == "CREATED"
    with zipfile.ZipFile(result["path"]) as z:
        assert z.read("mimetype") == b"image/openraster"
        assert b'name="Sketch"' in z.read("stack.xml")
        assert z.read("mergedimage.png").startswith(b"\x89PNG\r\n\x1a\n")


def test_ora_template_refuses_overwrite(tmp_path):
    p = tmp_path / "starter.ora"
    create_ora_template(p, 10, 10)
    with pytest.raises(FileExistsError):
        create_ora_template(p, 10, 10)


def test_export_uses_copy_and_verifies_output(tmp_path, monkeypatch):
    source = tmp_path / "drawing.kra"
    source.write_bytes(b"original-document")
    project = tmp_path / "project"
    monkeypatch.setattr("studio.krita.find_krita", lambda executable=None: "/fake/krita")
    def fake_run(command, **kwargs):
        out = Path(command[command.index("--export-filename") + 1])
        out.write_bytes(b"PNG-test")
        return type("Result", (), {"returncode": 0, "stdout": "", "stderr": ""})()
    result = export_document(source, project, runner=fake_run)
    assert result["status"] == "EXPORTED"
    assert Path(result["working_copy"]).read_bytes() == b"original-document"
    assert source.read_bytes() == b"original-document"
    assert Path(result["output"]).read_bytes() == b"PNG-test"


def test_export_refuses_existing_working_copy(tmp_path, monkeypatch):
    source = tmp_path / "drawing.kra"
    source.write_bytes(b"doc")
    project = tmp_path / "project"
    work = project / "assets" / "krita_work"
    work.mkdir(parents=True)
    (work / "drawing-source-copy.kra").write_bytes(b"existing")
    monkeypatch.setattr("studio.krita.find_krita", lambda executable=None: "/fake/krita")
    with pytest.raises(FileExistsError):
        export_document(source, project, runner=lambda *a, **k: None)


def test_export_requires_krita(tmp_path, monkeypatch):
    source = tmp_path / "drawing.ora"
    source.write_bytes(b"ora")
    monkeypatch.setattr("studio.krita.find_krita", lambda executable=None: None)
    with pytest.raises(KritaError):
        export_document(source, tmp_path / "project")


def test_probe_reports_not_found(monkeypatch):
    monkeypatch.setattr("studio.krita.find_krita", lambda executable=None: None)
    assert probe_krita()["status"] == "NOT_FOUND"
