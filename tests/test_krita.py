from pathlib import Path
import zipfile
import pytest

from studio.krita import (KritaError, create_ora_template, export_document,
                          find_krita, probe_krita)


def test_ora_template_has_three_layers_and_valid_png(tmp_path):
    result = create_ora_template(tmp_path / "starter.ora", 320, 240)
    assert result["status"] == "CREATED"
    assert result["layers"] == ["Sketch", "Ink", "Color"]
    with zipfile.ZipFile(result["path"]) as z:
        assert z.read("mimetype") == b"image/openraster"
        stack = z.read("stack.xml").decode("utf-8")
        # OpenRaster renders top-to-bottom: Sketch and Ink must precede Color.
        assert stack.index('name="Sketch"') < stack.index('name="Ink"') < stack.index('name="Color"')
        assert z.read("mergedimage.png").startswith(b"\x89PNG\r\n\x1a\n")


def test_real_krita_ora_layer_compositing(tmp_path):
    exe = find_krita()
    if not exe:
        pytest.skip("Krita executable not installed")
    Image = pytest.importorskip("PIL.Image")
    ImageDraw = pytest.importorskip("PIL.ImageDraw")
    base_ora = tmp_path / "base.ora"
    painted_ora = tmp_path / "painted.ora"
    create_ora_template(base_ora, 160, 120)

    color_png = tmp_path / "color.png"
    ink_png = tmp_path / "ink.png"
    Image.new("RGBA", (160, 120), (40, 90, 180, 255)).save(color_png)
    ink = Image.new("RGBA", (160, 120), (0, 0, 0, 0))
    ImageDraw.Draw(ink).rectangle([40, 30, 120, 90], outline=(255, 220, 60, 255), width=4)
    ink.save(ink_png)

    with zipfile.ZipFile(base_ora, "r") as zin, zipfile.ZipFile(painted_ora, "w") as zout:
        for info in zin.infolist():
            if info.filename == "data/layer000.png":
                zout.writestr(info, color_png.read_bytes())
            elif info.filename == "data/layer001.png":
                zout.writestr(info, ink_png.read_bytes())
            else:
                zout.writestr(info, zin.read(info.filename))

    result = export_document(painted_ora, tmp_path / "project", executable=exe, timeout=60)
    assert result["status"] == "EXPORTED"
    assert result["source_preserved"] is True
    with Image.open(result["output"]) as rendered:
        assert rendered.size == (160, 120)
        bg = rendered.convert("RGB").getpixel((10, 10))
        stroke = rendered.convert("RGB").getpixel((42, 32))
        assert bg[2] > bg[0]
        assert stroke[0] > 200 and stroke[1] > 180 and stroke[2] < 120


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
