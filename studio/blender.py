"""Safe, workspace-scoped Blender discovery, read-only inspection, and headless frame rendering.

Original .blend files are never modified: rendering copies the source into
project_root/assets/blender_work/ and writes PNG frames under project_root/exports/blender_frames/.
No AI video-generation capability is exposed.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from .install_verification import _isolated_environment
from .util import decoded, sha256_file

JSON_SENTINEL = "AIANIM_BLENDER_JSON:"


class BlenderError(RuntimeError):
    """Raised when Blender cannot be located, inspected, or rendered safely."""


def find_blender(executable: str | None = None) -> str | None:
    """Resolve an explicit Blender executable path or a common PATH command."""
    if executable:
        candidate = Path(os.path.expandvars(str(executable))).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(str(executable).strip())
        return str(Path(found).resolve()) if found else None
    for name in ("blender", "blender.exe", "Blender"):
        found = shutil.which(name)
        if found:
            return str(Path(found).resolve())
    return None


def probe_blender(executable: str | None = None, timeout: int = 15,
                  runner: Callable = subprocess.run) -> dict:
    """Probe Blender version non-destructively without opening user scenes."""
    path = find_blender(executable)
    if not path:
        return {"status": "NOT_FOUND", "path": None, "version": None, "tested": False}
    try:
        result = decoded(runner([path, "--version"], capture_output=True, timeout=timeout))
        output = (result.stdout or result.stderr or "").strip().splitlines()
        ok = result.returncode == 0
        return {
            "status": "TEST_PASSED" if ok else "LAUNCHABLE",
            "path": path,
            "version": output[0][:300] if output else None,
            "tested": ok,
            "return_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"status": "INSTALLED", "path": path, "version": None, "tested": False,
                "note": "Blender version probe timed out."}
    except OSError as exc:
        return {"status": "ERROR", "path": path, "version": None, "tested": False,
                "note": type(exc).__name__}


def _validate_blend_source(blend_path: str | Path) -> Path:
    path = Path(blend_path).expanduser()
    if path.is_symlink():
        raise BlenderError(f"Symlink .blend input is not allowed: {path}")
    resolved = path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(resolved)
    if resolved.suffix.lower() != ".blend":
        raise BlenderError("Input must be a Blender .blend file")
    return resolved


def inspect_blend(blend_path: str | Path, executable: str | None = None,
                  timeout: int = 60, runner: Callable = subprocess.run) -> dict:
    """Read-only headless inspection of a .blend scene's metadata."""
    source = _validate_blend_source(blend_path)
    exe = find_blender(executable)
    if not exe:
        raise BlenderError("Blender executable was not found; pass --executable or add Blender to PATH")
    script = (
        "import json, bpy; "
        "s = bpy.context.scene; "
        "data = {"
        "'blender_version': bpy.app.version_string, "
        "'scene_name': s.name, "
        "'resolution_x': int(s.render.resolution_x), "
        "'resolution_y': int(s.render.resolution_y), "
        "'fps': float(s.render.fps) / float(s.render.fps_base or 1.0), "
        "'frame_start': int(s.frame_start), "
        "'frame_end': int(s.frame_end), "
        "'render_engine': str(s.render.engine), "
        "'camera': s.camera.name if s.camera else None, "
        "'objects': [o.name for o in s.objects][:500], "
        "'object_count': len(s.objects), "
        "'collections': [c.name for c in bpy.data.collections][:200], "
        "'grease_pencil_objects': [o.name for o in s.objects if 'GREASE' in str(o.type).upper()][:200]"
        "}; "
        f"print({JSON_SENTINEL!r} + json.dumps(data, ensure_ascii=False))"
    )
    command = [exe, "--background", "--disable-autoexec", str(source), "--python-expr", script]
    with tempfile.TemporaryDirectory(prefix="aianim-blender-inspect-") as directory:
        try:
            result = decoded(runner(
                command, capture_output=True, timeout=max(1, min(int(timeout), 600)),
                env=_isolated_environment(directory), cwd=directory,
            ))
        except subprocess.TimeoutExpired as exc:
            raise BlenderError("Blender scene inspection timed out") from exc
        except OSError as exc:
            raise BlenderError(f"Blender inspection failed to launch: {exc}") from exc
    if result.returncode != 0:
        raise BlenderError(f"Blender returned {result.returncode}: {(result.stderr or result.stdout or '')[-1500:]}")
    for line in (result.stdout or "").splitlines():
        if line.startswith(JSON_SENTINEL):
            payload = json.loads(line[len(JSON_SENTINEL):])
            return {
                "status": "INSPECTED_READ_ONLY",
                "blend_path": str(source),
                "sha256": sha256_file(source),
                "scene": payload,
                "source_preserved": True,
                "ai_video_generation": "PROHIBITED",
            }
    raise BlenderError("Blender exited cleanly without emitting scene metadata")


def _safe_stem(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return cleaned or "scene"


def render_blend_frames(
    blend_path: str | Path,
    project_root: str | Path,
    frame_start: int | None = None,
    frame_end: int | None = None,
    executable: str | None = None,
    timeout: int = 600,
    overwrite: bool = False,
    runner: Callable = subprocess.run,
) -> dict:
    """Safely copy a .blend file into the project work area and render PNG frames headlessly."""
    source = _validate_blend_source(blend_path)
    if (frame_start is not None) != (frame_end is not None):
        raise BlenderError("frame_start and frame_end must be provided together")
    if frame_start is not None:
        if (isinstance(frame_start, bool) or isinstance(frame_end, bool)
                or not isinstance(frame_start, int) or not isinstance(frame_end, int)
                or frame_start < 0 or frame_end < frame_start):
            raise BlenderError("Invalid frame range")
        if frame_end - frame_start + 1 > 10000:
            raise BlenderError("Render range exceeds 10,000-frame safety cap")
    exe = find_blender(executable)
    if not exe:
        raise BlenderError("Blender executable was not found; pass --executable or add Blender to PATH")

    root = Path(project_root).expanduser().resolve()
    stem = _safe_stem(source.stem)
    work_dir = (root / "assets" / "blender_work").resolve()
    out_dir = (root / "exports" / "blender_frames" / stem).resolve()
    if not work_dir.is_relative_to(root) or not out_dir.is_relative_to(root):
        raise BlenderError("Output directory escapes project storage")
    work_dir.mkdir(parents=True, exist_ok=True)
    copy_path = work_dir / f"{stem}-source-copy.blend"
    if copy_path.exists():
        raise FileExistsError(f"Safe working copy already exists: {copy_path}; archive it before retrying")
    if out_dir.exists() and any(out_dir.iterdir()) and not overwrite:
        raise FileExistsError(f"Render output directory is not empty: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, copy_path)
    source_hash = sha256_file(source)
    output_pattern = out_dir / "frame_"

    override_lines = [
        "import bpy",
        "s = bpy.context.scene",
        "s.render.image_settings.file_format = 'PNG'",
        f"s.render.filepath = {str(output_pattern)!r}",
    ]
    if frame_start is not None and frame_end is not None:
        override_lines.append(f"s.frame_start = {frame_start}")
        override_lines.append(f"s.frame_end = {frame_end}")
    override_lines.append("bpy.ops.render.render(animation=True)")
    script = "; ".join(override_lines)

    command = [exe, "--background", "--disable-autoexec", str(copy_path), "--python-expr", script]
    with tempfile.TemporaryDirectory(prefix="aianim-blender-render-") as directory:
        try:
            result = decoded(runner(
                command, capture_output=True, timeout=max(1, min(int(timeout), 7200)),
                env=_isolated_environment(directory), cwd=directory,
            ))
        except subprocess.TimeoutExpired as exc:
            raise BlenderError("Blender render timed out") from exc
        except OSError as exc:
            raise BlenderError(f"Blender render failed to launch: {exc}") from exc
    if result.returncode != 0:
        raise BlenderError(f"Blender render returned {result.returncode}: {(result.stderr or result.stdout or '')[-1500:]}")

    rendered = sorted(p for p in out_dir.glob("*.png") if p.is_file() and p.stat().st_size > 0)
    if not rendered:
        raise BlenderError("Blender returned success but produced no non-empty PNG frames")
    frames = [
        {"name": p.name, "path": str(p.resolve()), "size_bytes": p.stat().st_size, "sha256": sha256_file(p)}
        for p in rendered
    ]
    manifest = {
        "schema_version": 1,
        "status": "RENDERED",
        "source": str(source),
        "source_sha256": source_hash,
        "working_copy": str(copy_path),
        "output_dir": str(out_dir),
        "frame_count": len(frames),
        "frames": frames,
        "source_preserved": sha256_file(source) == source_hash,
        "ai_video_generation": "PROHIBITED",
        "command": command,
    }
    manifest_path = out_dir / "blender-render-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest["manifest_path"] = str(manifest_path)
    return manifest
