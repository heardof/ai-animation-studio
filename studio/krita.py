"""Safe, workspace-scoped Krita integration primitives.

This module never edits the user's original document. Export operations first copy
source documents into a project-owned work area and write new outputs only.
"""
from __future__ import annotations

import shutil
import struct
import subprocess
import zlib
import zipfile
from pathlib import Path
from typing import Callable
import xml.etree.ElementTree as ET

from .util import decoded, sha256_file


class KritaError(RuntimeError):
    pass


def find_krita(executable: str | None = None) -> str | None:
    """Resolve a configured executable or a common PATH command."""
    if executable:
        candidate = Path(executable).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(executable)
        return str(Path(found).resolve()) if found else None
    for name in ("krita", "krita.exe", "Krita"):
        found = shutil.which(name)
        if found:
            return str(Path(found).resolve())
    return None


def probe_krita(executable: str | None = None, timeout: int = 8,
                runner: Callable = subprocess.run) -> dict:
    path = find_krita(executable)
    if not path:
        return {"status": "NOT_FOUND", "path": None, "version": None, "tested": False}
    try:
        result = decoded(runner([path, "--version"], capture_output=True, timeout=timeout))
        output = (result.stdout or result.stderr or "").strip().splitlines()
        ok = result.returncode == 0
        return {"status": "TEST_PASSED" if ok else "LAUNCHABLE", "path": path,
                "version": output[0][:300] if output else None, "tested": ok,
                "return_code": result.returncode}
    except subprocess.TimeoutExpired:
        return {"status": "INSTALLED", "path": path, "version": None, "tested": False,
                "note": "Krita version probe timed out."}
    except OSError as exc:
        return {"status": "ERROR", "path": path, "version": None, "tested": False,
                "note": str(exc)}


def _png_rgba(width: int, height: int) -> bytes:
    if not (1 <= width <= 8192 and 1 <= height <= 8192):
        raise ValueError("Canvas dimensions must be between 1 and 8192 pixels")
    row = b"\x00" + (b"\x00\x00\x00\x00" * width)
    raw = row * height
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def create_ora_template(destination: str | Path, width: int = 1920, height: int = 1080,
                        overwrite: bool = False) -> dict:
    """Create a standards-based, empty layered OpenRaster canvas for Krita import."""
    target = Path(destination).expanduser().resolve()
    if target.suffix.lower() != ".ora":
        raise ValueError("Template destination must use .ora extension")
    if target.exists() and not overwrite:
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    transparent = _png_rgba(width, height)
    root = ET.Element("image", {"version": "0.0.1", "w": str(width), "h": str(height), "name": "AI Animation Studio Canvas"})
    stack = ET.SubElement(root, "stack")
    # OpenRaster stacks are ordered top-to-bottom, so Sketch and Ink must sit
    # above Color or an opaque Color layer completely hides the line art.
    for name, src in (("Sketch", "data/layer002.png"), ("Ink", "data/layer001.png"), ("Color", "data/layer000.png")):
        ET.SubElement(stack, "layer", {"name": name, "src": src, "opacity": "1.0", "visibility": "visible", "composite-op": "svg:src-over", "x": "0", "y": "0"})
    xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("mimetype", "image/openraster", compress_type=zipfile.ZIP_STORED)
        archive.writestr("stack.xml", xml, compress_type=zipfile.ZIP_DEFLATED)
        for name in ("data/layer000.png", "data/layer001.png", "data/layer002.png", "mergedimage.png"):
            archive.writestr(name, transparent, compress_type=zipfile.ZIP_DEFLATED)
    return {"status": "CREATED", "path": str(target), "width": width, "height": height,
            "layers": ["Sketch", "Ink", "Color"], "format": "OpenRaster (.ora)",
            "sha256": sha256_file(target), "krita_import_verified": False}


def export_document(source: str | Path, project_root: str | Path,
                    executable: str | None = None, timeout: int = 120,
                    overwrite: bool = False, runner: Callable = subprocess.run) -> dict:
    """Export a .kra/.ora copy to PNG under project_root/exports, never overwrite source."""
    src = Path(source).expanduser().resolve()
    root = Path(project_root).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(src)
    if src.suffix.lower() not in {".kra", ".ora"}:
        raise ValueError("Input must be a Krita .kra or OpenRaster .ora document")
    exe = find_krita(executable)
    if not exe:
        raise KritaError("Krita executable was not found; install Krita or configure its executable path")
    exports = (root / "exports").resolve()
    work = (root / "assets" / "krita_work").resolve()
    exports.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    # The working copy is immutable by policy: never replace an existing copy.
    copy_path = work / f"{src.stem}-source-copy{src.suffix.lower()}"
    if copy_path.exists():
        raise FileExistsError(f"Safe working copy already exists: {copy_path}; archive it before retrying")
    shutil.copy2(src, copy_path)
    output = exports / f"{src.stem}.png"
    if output.exists() and not overwrite:
        copy_path.unlink(missing_ok=True)
        raise FileExistsError(output)
    command = [exe, "--nosplash", "--export", "--export-filename", str(output), str(copy_path)]
    try:
        result = decoded(runner(command, capture_output=True, timeout=timeout))
    except Exception as exc:
        raise KritaError(f"Krita export process failed: {exc}") from exc
    if result.returncode != 0:
        raise KritaError(f"Krita returned {result.returncode}: {(result.stderr or result.stdout or '')[-1500:]}")
    if not output.is_file() or output.stat().st_size == 0:
        raise KritaError("Krita process returned success but no non-empty PNG was produced")
    return {"status": "EXPORTED", "source": str(src), "working_copy": str(copy_path),
            "output": str(output), "bytes": output.stat().st_size, "sha256": sha256_file(output),
            "source_preserved": True, "command": command}
