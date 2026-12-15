"""Safe OpenToonz raster-sequence staging packages.

This bridge stages numbered raster frames inside an existing OpenToonz project's
+extras folder and emits a reviewed Xsheet mapping plan. It does not edit .tnz
XML or claim that a level has been exposed until the user confirms the GUI step.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import uuid
from pathlib import Path

from .frames import image_dimensions
from .opentoonz_scene import inspect_scene, create_mapping_plan
from .util import log_event, now, sha256_file


class OpenToonzPackageError(ValueError):
    pass


SUPPORTED_OPENTOONZ_RASTER_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"
}
BLOCKING_PROJECT_STATES = {"PAUSED", "USER_OVERRIDE", "CANCELLED", "BLOCKED"}


def _within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _safe_level_name(value: str) -> str:
    name = re.sub(r"\s+", "_", str(value or "").strip())
    if not name or name in {".", ".."} or not re.fullmatch(r"[\w.-]{1,80}", name, re.UNICODE):
        raise OpenToonzPackageError(
            "level_name must be 1-80 letters, numbers, dots, dashes or underscores"
        )
    if name.startswith(".") or ".." in name:
        raise OpenToonzPackageError("level_name must not begin with a dot or contain '..'")
    windows_device_names = {
        "CON", "PRN", "AUX", "NUL",
        *{f"COM{index}" for index in range(1, 10)},
        *{f"LPT{index}" for index in range(1, 10)},
    }
    if name.split(".", 1)[0].upper() in windows_device_names:
        raise OpenToonzPackageError("level_name uses a reserved Windows device name")
    return name


def _read_batch_manifest(batch: dict) -> tuple[Path, dict]:
    path = Path(batch["manifest_path"]).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid frame batch manifest: {exc}") from exc
    if manifest.get("batch_id") and manifest["batch_id"] != batch["id"]:
        raise OpenToonzPackageError("Frame batch manifest ID does not match database record")
    return path, manifest


def _verify_package_files(package_dir: Path, manifest: dict) -> list[dict]:
    items = manifest.get("frames")
    if not isinstance(items, list) or not items:
        raise OpenToonzPackageError("OpenToonz package manifest has no frames")
    checked = []
    for item in items:
        relative = Path(item.get("relative_path") or "")
        if relative.is_absolute() or ".." in relative.parts:
            raise OpenToonzPackageError("Package frame path is not a safe relative path")
        path = (package_dir / relative).resolve()
        if not _within(path, package_dir):
            raise OpenToonzPackageError("Package frame resolves outside its package directory")
        if not path.is_file():
            raise FileNotFoundError(path)
        digest = sha256_file(path)
        if digest != item.get("sha256"):
            raise OpenToonzPackageError(f"Package frame SHA-256 mismatch: {relative}")
        width, height = image_dimensions(path)
        if (width, height) != (int(item["width"]), int(item["height"])):
            raise OpenToonzPackageError(f"Package frame dimensions changed: {relative}")
        checked.append({"frame_no": int(item["frame_no"]), "path": str(path), "sha256": digest})
    return checked


def create_opentoonz_import_package(
    studio,
    batch_id: str,
    scene_path: str | Path,
    opentoonz_project_root: str | Path,
    level_name: str,
    column_index: int = 1,
    start_row: int = 1,
) -> dict:
    """Copy an imported frame batch into an OpenToonz project's +extras folder."""
    level_name = _safe_level_name(level_name)
    if int(column_index) < 1:
        raise OpenToonzPackageError("column_index must be >= 1")
    if int(start_row) < 1:
        raise OpenToonzPackageError("start_row must be >= 1")

    batch = studio.db.one("SELECT * FROM frame_batches WHERE id=?", (batch_id,))
    if not batch:
        raise OpenToonzPackageError("Frame batch not found")
    if batch["status"] != "IMPORTED":
        raise OpenToonzPackageError("Only an IMPORTED frame batch can be staged for OpenToonz")
    project = studio.db.one("SELECT * FROM projects WHERE id=?", (batch["project_id"],))
    if not project:
        raise OpenToonzPackageError("Source Studio project was not found")
    if project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    shot = studio.db.one(
        "SELECT * FROM shots WHERE id=? AND project_id=?", (batch["shot_id"], batch["project_id"])
    )
    if not shot:
        raise OpenToonzPackageError("Source Shot was not found")
    if (shot["fps"], shot["frame_start"], shot["frame_end"]) != (
        batch["fps"], batch["frame_start"], batch["frame_end"]
    ):
        raise OpenToonzPackageError("Shot metadata no longer matches this imported frame batch")

    scene_file = Path(scene_path).expanduser().resolve()
    if not scene_file.is_file() or scene_file.suffix.lower() != ".tnz":
        raise OpenToonzPackageError("scene_path must point to an existing OpenToonz .tnz file")
    inspect_scene(scene_file)
    scene_hash = sha256_file(scene_file)

    project_root = Path(opentoonz_project_root).expanduser().resolve()
    if not project_root.is_dir():
        raise NotADirectoryError(project_root)
    if not _within(scene_file, project_root):
        raise OpenToonzPackageError(
            "Scene file must be inside the selected OpenToonz project root"
        )
    extras_dir = project_root / "+extras"
    if extras_dir.is_symlink() or not extras_dir.is_dir():
        raise OpenToonzPackageError(
            "The selected OpenToonz project must already contain a real +extras directory"
        )

    source_manifest_path, source_manifest = _read_batch_manifest(batch)
    items = sorted(source_manifest.get("frames") or [], key=lambda item: int(item["frame_no"]))
    expected_numbers = list(range(int(batch["frame_start"]), int(batch["frame_end"]) + 1))
    actual_numbers = [int(item["frame_no"]) for item in items]
    if actual_numbers != expected_numbers:
        raise OpenToonzPackageError("OpenToonz sequence staging requires a complete contiguous frame batch")
    if len(items) != int(batch["frame_count"]):
        raise OpenToonzPackageError("Frame count differs from frame batch database record")

    studio_project_root = (
        studio.root / studio.config["projects_dir"] / batch["project_id"]
    ).resolve()
    verified_sources = []
    extensions = set()
    dimensions = set()
    source_rows = []
    source_asset_snapshots = {}
    for item in items:
        source = Path(item.get("project_path") or "").expanduser().resolve()
        if not _within(source, studio_project_root):
            raise OpenToonzPackageError(f"Frame source is outside Studio project storage: {source}")
        if not source.is_file():
            raise FileNotFoundError(source)
        extension = source.suffix.lower()
        if extension not in SUPPORTED_OPENTOONZ_RASTER_EXTENSIONS:
            raise OpenToonzPackageError(
                f"OpenToonz staging does not accept {extension or '(no extension)'}; "
                "use PNG, JPEG, TIFF or BMP raster frames"
            )
        digest = sha256_file(source)
        if digest != item.get("sha256"):
            raise OpenToonzPackageError(f"Source frame SHA-256 mismatch: {source.name}")
        width, height = image_dimensions(source)
        if (width, height) != (int(item["width"]), int(item["height"])):
            raise OpenToonzPackageError(f"Source frame dimensions differ from manifest: {source.name}")
        extensions.add(extension)
        dimensions.add((width, height))
        frame_row = studio.db.one(
            "SELECT id,path,width,height,asset_id FROM frames WHERE shot_id=? AND frame_no=?",
            (batch["shot_id"], int(item["frame_no"])),
        )
        if (not frame_row or Path(frame_row["path"]).resolve() != source
                or (frame_row["width"], frame_row["height"]) != (width, height)):
            raise OpenToonzPackageError(f"Database frame row does not match source frame {item['frame_no']}")
        if frame_row["asset_id"]:
            asset = studio.db.one("SELECT * FROM assets WHERE id=?", (frame_row["asset_id"],))
            if (not asset or asset["locked"] or asset["status"] == "ARCHIVED"
                    or Path(asset["path"]).resolve() != source
                    or asset["sha256"] != digest or int(asset["version"]) < 1):
                raise OpenToonzPackageError(
                    f"Frame asset is locked, archived or no longer matches frame {item['frame_no']}"
                )
            source_asset_snapshots[asset["id"]] = {
                "path": asset["path"], "version": asset["version"],
                "sha256": asset["sha256"], "locked": asset["locked"],
                "status": asset["status"],
            }
        source_rows.append(frame_row)
        verified_sources.append((int(item["frame_no"]), source, digest, width, height))
    if len(extensions) != 1:
        raise OpenToonzPackageError("All frames in an OpenToonz image sequence must use the same file extension")
    if len(dimensions) != 1:
        raise OpenToonzPackageError("All frames in an OpenToonz image sequence must have identical dimensions")

    package_id = "otz_" + uuid.uuid4().hex[:12]
    package_dir = extras_dir / f"AIAnimationStudio_{package_id}"
    staging_dir = extras_dir / f".AIAnimationStudio_{package_id}.staging"
    if package_dir.exists() or staging_dir.exists():
        raise OpenToonzPackageError("OpenToonz package destination already exists")
    staging_dir.mkdir(parents=False, exist_ok=False)
    moved_to_final = False
    registered = False
    try:
        padding = max(4, len(str(int(batch["frame_end"]))))
        extension = next(iter(extensions))
        packaged_items = []
        for frame_no, source, digest, width, height in verified_sources:
            filename = f"{level_name}.{frame_no:0{padding}d}{extension}"
            destination = staging_dir / filename
            shutil.copy2(source, destination)
            copied_hash = sha256_file(destination)
            if copied_hash != digest:
                raise OpenToonzPackageError(f"Copied frame hash mismatch: {filename}")
            copied_dimensions = image_dimensions(destination)
            if copied_dimensions != (width, height):
                raise OpenToonzPackageError(f"Copied frame dimensions mismatch: {filename}")
            packaged_items.append({
                "frame_no": frame_no,
                "relative_path": filename,
                "sha256": copied_hash,
                "width": width,
                "height": height,
                "source_filename": source.name,
            })

        package_manifest = {
            "schema_version": 1,
            "package_id": package_id,
            "status": "READY_FOR_MANUAL_LOAD",
            "created_at": now(),
            "source": {
                "studio_project_id": batch["project_id"],
                "studio_project_name": project["name"],
                "shot_id": batch["shot_id"],
                "shot_title": shot["title"],
                "batch_id": batch_id,
                "batch_manifest_sha256": sha256_file(source_manifest_path),
                "source_fps": int(batch["fps"]),
                "frame_start": int(batch["frame_start"]),
                "frame_end": int(batch["frame_end"]),
                "frame_count": len(packaged_items),
            },
            "target": {
                "scene_path": str(scene_file),
                "scene_sha256_at_package_creation": scene_hash,
                "opentoonz_project_root": str(project_root),
                "extras_dir": str(extras_dir),
                "level_name": level_name,
                "column_index": int(column_index),
                "start_row": int(start_row),
                "fps": int(batch["fps"]),
                "dimensions": list(next(iter(dimensions))),
            },
            "frames": packaged_items,
            "boundary": (
                "Raster sequence staged under +extras only. This operation does not modify the .tnz scene; "
                "load the numbered image sequence with OpenToonz Level > Load Level and expose it in the Xsheet."
            ),
        }
        package_manifest_path = staging_dir / "opentoonz-import-package.json"
        package_manifest_path.write_text(
            json.dumps(package_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        instructions = f"""# OpenToonz import package

This package is staged for manual loading into the existing OpenToonz scene.

- Scene: {scene_file}
- OpenToonz project: {project_root}
- Raster sequence: {level_name}.{int(batch['frame_start']):0{padding}d}{extension} … {level_name}.{int(batch['frame_end']):0{padding}d}{extension}
- Source FPS: {int(batch['fps'])}
- Suggested Xsheet column: {int(column_index)}
- Suggested first row: {int(start_row)}
- Frames: {len(packaged_items)}
- Canvas: {next(iter(dimensions))[0]} × {next(iter(dimensions))[1]}

## Manual import

1. Open the scene shown above in OpenToonz.
2. In the Xsheet/Timeline, select the intended starting cell (suggested column {int(column_index)}, row {int(start_row)}).
3. Choose Level → Load Level… and select the first numbered raster file in this package.
4. Review the sequence/subsequence range and load it as one level.
5. Expose/place the loaded level in the selected Xsheet cell/column, then review the exposure timing.
6. Save the scene in OpenToonz. The Studio package operation does not edit or save the .tnz file.

After confirming the level is present and the scene has been saved, record it with:
aianim --root WORKSPACE opentoonz-package-mark-imported {package_id} --confirm

If you remove the level from the scene and save the scene before archiving this package, record that it is detached:
aianim --root WORKSPACE opentoonz-package-mark-detached {package_id} --confirm

## Integrity and rollback

Verify package files before use:
aianim --root WORKSPACE opentoonz-package-verify {package_id}

A package can only be archived while READY (not yet loaded) or DETACHED (manually removed and scene saved). Archiving requires:
aianim --root WORKSPACE opentoonz-package-rollback {package_id} --confirm-unused

This archives, rather than deletes, the staged files. Do not archive a package that is still referenced by an OpenToonz scene.
"""
        (staging_dir / "README-OpenToonz-Import.md").write_text(instructions, encoding="utf-8")

        os.replace(staging_dir, package_dir)
        moved_to_final = True
        # The staging path is no longer valid after the atomic directory rename.
        package_manifest_path = package_dir / package_manifest_path.name

        mapping_source = package_dir / ".mapping-source.json"
        mapping_manifest = {
            "batch_id": batch_id,
            "fps": int(batch["fps"]),
            "frames": [
                {
                    "frame_no": item["frame_no"],
                    "project_path": str((package_dir / item["relative_path"]).resolve()),
                    "width": item["width"],
                    "height": item["height"],
                    "sha256": item["sha256"],
                }
                for item in packaged_items
            ],
        }
        mapping_source.write_text(
            json.dumps(mapping_manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        mapping_plan_path = package_dir / "opentoonz-mapping-plan.json"
        mapping_plan = create_mapping_plan(
            scene_file, mapping_source, level_name, int(column_index)
        )
        for index, exposure in enumerate(mapping_plan["exposures"]):
            exposure["xsheet_row"] = int(start_row) + index
        mapping_plan["manifest_path"] = str(package_manifest_path.resolve())
        mapping_plan["package_id"] = package_id
        mapping_plan["package_status"] = "READY_FOR_MANUAL_LOAD"
        mapping_plan["write_performed"] = False
        mapping_plan["plan_path"] = str(mapping_plan_path.resolve())
        mapping_plan["next_step"] = (
            "Manually load the numbered raster sequence in OpenToonz, place it in the selected Xsheet cell, "
            "save the scene, then run opentoonz-package-mark-imported."
        )
        mapping_plan_path.write_text(
            json.dumps(mapping_plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        mapping_source.unlink()

        manifest_hash = sha256_file(package_manifest_path)
        mapping_plan_hash = sha256_file(mapping_plan_path)
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current_batch = con.execute(
                "SELECT * FROM frame_batches WHERE id=?", (batch_id,)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (batch["project_id"],)
            ).fetchone()
            current_shot = con.execute(
                "SELECT fps,frame_start,frame_end FROM shots WHERE id=?", (batch["shot_id"],)
            ).fetchone()
            if not current_batch or current_batch["status"] != "IMPORTED":
                raise OpenToonzPackageError("Frame batch state changed while the import package was prepared")
            if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state while the import package was prepared")
            if (current_shot["fps"], current_shot["frame_start"], current_shot["frame_end"]) != (
                batch["fps"], batch["frame_start"], batch["frame_end"]
            ):
                raise OpenToonzPackageError("Shot metadata changed while the import package was prepared")
            if sha256_file(scene_file) != scene_hash:
                raise OpenToonzPackageError("OpenToonz scene changed while the import package was prepared")
            current_source_manifest = Path(current_batch["manifest_path"]).resolve()
            if not current_source_manifest.is_file() or sha256_file(current_source_manifest) != package_manifest["source"]["batch_manifest_sha256"]:
                raise OpenToonzPackageError("Frame batch manifest changed while the package was prepared")
            current_all_rows = [
                dict(row) for row in con.execute(
                    "SELECT id,frame_no,path,width,height,asset_id FROM frames WHERE shot_id=? ORDER BY frame_no",
                    (batch["shot_id"],),
                ).fetchall()
            ]
            source_numbers = {int(item["frame_no"]) for item in items}
            current_rows = [
                row for row in current_all_rows if int(row["frame_no"]) in source_numbers
            ]
            expected_rows = [
                {
                    "id": source_rows[index]["id"],
                    "frame_no": verified_sources[index][0],
                    "path": str(verified_sources[index][1]),
                    "width": verified_sources[index][3],
                    "height": verified_sources[index][4],
                    "asset_id": source_rows[index]["asset_id"],
                }
                for index in range(len(source_rows))
            ]
            if current_rows != expected_rows:
                raise OpenToonzPackageError("Source frame rows changed while the import package was prepared")
            for asset_id, snapshot in source_asset_snapshots.items():
                current_asset = con.execute(
                    "SELECT path,version,sha256,locked,status FROM assets WHERE id=?",
                    (asset_id,),
                ).fetchone()
                if (not current_asset
                        or current_asset["path"] != snapshot["path"]
                        or current_asset["version"] != snapshot["version"]
                        or current_asset["sha256"] != snapshot["sha256"]
                        or current_asset["locked"] != snapshot["locked"]
                        or current_asset["status"] != snapshot["status"]
                        or current_asset["locked"]
                        or current_asset["status"] == "ARCHIVED"):
                    raise OpenToonzPackageError(
                        f"Frame asset {asset_id} changed while the package was prepared"
                    )
            for frame_no, source, digest, width, height in verified_sources:
                if sha256_file(source) != digest:
                    raise OpenToonzPackageError(f"Source frame changed while package was prepared: {source}")
            con.execute(
                """INSERT INTO opentoonz_import_packages
                (id,project_id,shot_id,batch_id,scene_path,scene_sha256,opentoonz_project_root,
                 extras_dir,package_dir,manifest_path,manifest_sha256,mapping_plan_sha256,
                 level_name,column_index,start_row,fps,frame_count,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (package_id, batch["project_id"], batch["shot_id"], batch_id, str(scene_file),
                 scene_hash, str(project_root), str(extras_dir), str(package_dir),
                 str(package_manifest_path), manifest_hash, mapping_plan_hash, level_name,
                 int(column_index), int(start_row), int(batch["fps"]), len(packaged_items),
                 "READY", now(), now()),
            )
        registered = True
        log_event(
            studio.db, "OPENTOONZ", "user", "opentoonz_import_package_created",
            "opentoonz_import_package", package_id,
            {"batch_id": batch_id, "scene_path": str(scene_file),
             "package_dir": str(package_dir), "frame_count": len(packaged_items),
             "level_name": level_name, "column_index": int(column_index),
             "start_row": int(start_row)},
        )
        return {
            "status": "READY_FOR_MANUAL_LOAD",
            "package_id": package_id,
            "package_dir": str(package_dir),
            "package_manifest": str(package_manifest_path),
            "mapping_plan": str(mapping_plan_path),
            "frame_count": len(packaged_items),
            "fps": int(batch["fps"]),
            "level_name": level_name,
            "column_index": int(column_index),
            "start_row": int(start_row),
            "warnings": mapping_plan["warnings"],
            "write_performed": False,
        }
    except Exception:
        # Once the package row is committed, keep its directory even if a later
        # audit-log write fails; deleting it would leave a dangling DB record.
        if not registered:
            if moved_to_final and package_dir.exists():
                shutil.rmtree(package_dir, ignore_errors=True)
            elif staging_dir.exists():
                shutil.rmtree(staging_dir, ignore_errors=True)
        raise


def verify_opentoonz_import_package(studio, package_id: str) -> dict:
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package:
        raise OpenToonzPackageError("OpenToonz import package not found")
    if package["status"] == "ARCHIVED":
        raise OpenToonzPackageError("OpenToonz import package is archived")
    package_dir = Path(package["package_dir"]).resolve()
    extras_dir = Path(package["extras_dir"]).resolve()
    if not _within(package_dir, extras_dir) or package_dir.parent != extras_dir:
        raise OpenToonzPackageError("Package directory is no longer a direct child of +extras")
    manifest_path = Path(package["manifest_path"]).resolve()
    if manifest_path.parent != package_dir or not manifest_path.is_file():
        raise OpenToonzPackageError("OpenToonz package manifest is missing or outside the package directory")
    if sha256_file(manifest_path) != package["manifest_sha256"]:
        raise OpenToonzPackageError("OpenToonz package manifest SHA-256 mismatch")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid OpenToonz package manifest: {exc}") from exc
    if (manifest.get("package_id") != package_id
            or manifest.get("status") != "READY_FOR_MANUAL_LOAD"
            or manifest.get("source", {}).get("batch_id") != package["batch_id"]
            or manifest.get("target", {}).get("level_name") != package["level_name"]):
        raise OpenToonzPackageError("OpenToonz package manifest identity/status mismatch")
    if int(manifest.get("source", {}).get("frame_count", -1)) != int(package["frame_count"]):
        raise OpenToonzPackageError("OpenToonz package frame count differs from its database record")
    frames = _verify_package_files(package_dir, manifest)
    if len(frames) != int(package["frame_count"]):
        raise OpenToonzPackageError("OpenToonz package contents do not match the registered frame count")
    plan_path = package_dir / "opentoonz-mapping-plan.json"
    if not plan_path.is_file():
        raise OpenToonzPackageError("OpenToonz mapping plan is missing")
    if sha256_file(plan_path) != package["mapping_plan_sha256"]:
        raise OpenToonzPackageError("OpenToonz mapping plan SHA-256 mismatch")
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OpenToonzPackageError(f"Invalid OpenToonz mapping plan: {exc}") from exc
    if plan.get("package_id") != package_id or len(plan.get("exposures", [])) != len(frames):
        raise OpenToonzPackageError("OpenToonz mapping plan does not match package contents")
    if (int(plan.get("fps", -1)) != int(package["fps"])
            or plan.get("target", {}).get("level_name") != package["level_name"]
            or int(plan.get("target", {}).get("column_index", -1)) != int(package["column_index"])):
        raise OpenToonzPackageError("OpenToonz mapping plan target/FPS differs from its package record")
    for index, (exposure, item) in enumerate(zip(plan["exposures"], manifest["frames"])):
        path = Path(exposure.get("file_path") or "").resolve()
        expected_path = (package_dir / item["relative_path"]).resolve()
        if (not _within(path, package_dir) or not path.is_file()
                or path != expected_path
                or int(exposure.get("source_frame_no", -1)) != int(item["frame_no"])
                or int(exposure.get("column_index", -1)) != int(package["column_index"])
                or int(exposure.get("xsheet_row", -1)) != int(package["start_row"]) + index
                or exposure.get("level_name") != package["level_name"]):
            raise OpenToonzPackageError("Mapping plan exposure does not match package frame/column/row")

    if package["script_path"]:
        script_path = Path(package["script_path"]).resolve()
        backup_path = Path(package["source_scene_backup_path"]).resolve()
        if not _within(script_path, package_dir) or not script_path.is_file():
            raise OpenToonzPackageError("Generated ToonzScript is missing or outside its package")
        if sha256_file(script_path) != package["script_sha256"]:
            raise OpenToonzPackageError("Generated ToonzScript SHA-256 mismatch")
        if not _within(backup_path, package_dir) or not backup_path.is_file():
            raise OpenToonzPackageError("Source scene backup is missing or outside its package")
        if sha256_file(backup_path) != package["source_scene_backup_sha256"]:
            raise OpenToonzPackageError("Source scene backup SHA-256 mismatch")
        output_path = Path(package["output_scene_path"]).resolve()
        project_root = Path(package["opentoonz_project_root"]).resolve()
        if (output_path.suffix.lower() != ".tnz" or not _within(output_path, project_root)
                or output_path == Path(manifest["target"]["scene_path"]).resolve()):
            raise OpenToonzPackageError("Generated output scene path is not a separate .tnz inside the project")
    if package["status"] == "IMPORTED" and package["output_scene_path"]:
        output_path = Path(package["output_scene_path"]).resolve()
        if not output_path.is_file():
            raise OpenToonzPackageError("Confirmed output scene is missing")
        if not _within(output_path, Path(package["opentoonz_project_root"]).resolve()):
            raise OpenToonzPackageError("Confirmed output scene moved outside the OpenToonz project")
        # The user may continue editing/saving the imported scene after the
        # initial confirmation; output_scene_sha256 records the last confirmed
        # save, and DETACHED confirmation refreshes it after removal.
    return {
        "status": "VERIFIED",
        "package_id": package_id,
        "package_status": package["status"],
        "frame_count": len(frames),
        "manifest_sha256": package["manifest_sha256"],
        "package_dir": str(package_dir),
    }


def _build_toonzscript(config: dict) -> str:
    """Generate a ToonzScript using only documented Scene/Level/FilePath APIs."""
    config_json = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    return """// Generated by AI Animation Studio. Review before running.
// Uses documented ToonzScript Scene, Level and FilePath APIs.
// The source .tnz is never saved or overwritten; output is a new sibling scene.
var CONFIG = %s;

function abortImport(message) {
    print("AI Animation Studio import aborted: " + message);
    throw new Error(message);
}

var sourceSceneFile = new FilePath(CONFIG.sourceScenePath);
if (!sourceSceneFile.exists)
    abortImport("Source scene no longer exists.");
if (Math.abs(sourceSceneFile.lastModified.getTime() - CONFIG.sourceSceneMtimeMs) > CONFIG.mtimeToleranceMs)
    abortImport("Source scene changed since the package/script was prepared.");

var outputSceneFile = new FilePath(CONFIG.outputScenePath);
if (outputSceneFile.exists)
    abortImport("Refusing to overwrite an existing output scene.");

for (var checkIndex = 0; checkIndex < CONFIG.frames.length; checkIndex++) {
    var frameFile = new FilePath(CONFIG.frames[checkIndex].path);
    if (!frameFile.exists)
        abortImport("A packaged raster frame is missing: " + CONFIG.frames[checkIndex].path);
}

var scene = new Scene(CONFIG.sourceScenePath);
if (scene.getLevel(CONFIG.levelName) !== undefined && scene.getLevel(CONFIG.levelName) !== null)
    abortImport("The target level name already exists in the source scene.");

var targetColumn = CONFIG.columnIndex - 1;
var targetStartRow = CONFIG.startRow - 1;

// Refuse to overwrite any occupied Xsheet cells before loading the level.
if (targetColumn < scene.columnCount) {
    for (var rowIndex = 0; rowIndex < CONFIG.frames.length; rowIndex++) {
        var absoluteRow = targetStartRow + rowIndex;
        if (absoluteRow >= scene.frameCount)
            continue;
        var existingCell = scene.getCell(absoluteRow, targetColumn);
        if (existingCell !== undefined && existingCell !== null &&
            existingCell.level !== undefined && existingCell.level !== null)
            abortImport("Target Xsheet cell is occupied at row " +
                        (CONFIG.startRow + rowIndex) + ", column " + CONFIG.columnIndex + ".");
    }
}

// Create missing columns only in the in-memory scene copy.
while (scene.columnCount <= targetColumn)
    scene.insertColumn(scene.columnCount);

var level = scene.loadLevel(CONFIG.levelName, CONFIG.frames[0].path);
if (level === undefined || level === null)
    abortImport("OpenToonz could not load the numbered raster sequence.");

var frameIds = level.getFrameIds();
if (!frameIds || frameIds.length !== CONFIG.expectedFrameCount ||
    level.frameCount !== CONFIG.expectedFrameCount)
    abortImport("Loaded level frame count does not match the verified package manifest.");

for (var frameIndex = 0; frameIndex < CONFIG.expectedFrameCount; frameIndex++) {
    if (frameIds[frameIndex] === undefined || frameIds[frameIndex] === null)
        abortImport("OpenToonz returned an invalid frame identifier at index " + frameIndex + ".");
    scene.setCell(targetStartRow + frameIndex, targetColumn, level, frameIds[frameIndex]);
}

// Save only to a new .tnz file. The original input scene remains untouched.
scene.save(CONFIG.outputScenePath);
if (!(new FilePath(CONFIG.outputScenePath)).exists)
    abortImport("OpenToonz did not create the expected output scene file.");

print("AI Animation Studio: scene copy created successfully.");
print("Output scene: " + CONFIG.outputScenePath);
print("Loaded level: " + CONFIG.levelName + ", frames: " + CONFIG.expectedFrameCount);
print("Xsheet column: " + CONFIG.columnIndex + ", first row: " + CONFIG.startRow);
""" % config_json


def generate_opentoonz_scene_copy_script(
    studio,
    package_id: str,
    output_scene_path: str | Path | None = None,
    mtime_tolerance_ms: int = 2000,
) -> dict:
    """Generate a ToonzScript that saves an imported level into a new scene copy."""
    verify_opentoonz_import_package(studio, package_id)
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package or package["status"] != "READY":
        raise OpenToonzPackageError("Only a READY package can generate a scene-copy script")
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (package["project_id"],))
    if not project or project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")

    package_dir = Path(package["package_dir"]).resolve()
    project_root = Path(package["opentoonz_project_root"]).resolve()
    scene_file = Path(package["scene_path"]).resolve()
    if not _within(scene_file, project_root) or not scene_file.is_file():
        raise OpenToonzPackageError("Source scene is missing or outside the OpenToonz project")
    if sha256_file(scene_file) != package["scene_sha256"]:
        raise OpenToonzPackageError("Source scene changed since package creation; rebuild/review the package")

    manifest_path = Path(package["manifest_path"]).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    frames = sorted(manifest["frames"], key=lambda item: int(item["frame_no"]))
    padding = max(4, len(str(int(frames[-1]["frame_no"]))))
    first_frame = (package_dir / frames[0]["relative_path"]).resolve()
    script_frames = []
    for item in frames:
        frame_path = (package_dir / item["relative_path"]).resolve()
        if not _within(frame_path, package_dir) or not frame_path.is_file():
            raise OpenToonzPackageError("A packaged frame is missing or outside the package directory")
        script_frames.append({
            "frameNo": int(item["frame_no"]),
            "path": str(frame_path).replace("\\", "/"),
            "sha256": item["sha256"],
        })

    if output_scene_path is None:
        output_file = scene_file.with_name(
            f"{scene_file.stem}_Studio_{package_id}.tnz"
        )
    else:
        output_file = Path(output_scene_path).expanduser().resolve()
    if output_file.suffix.lower() != ".tnz":
        raise OpenToonzPackageError("output_scene_path must use the .tnz extension")
    if not _within(output_file, project_root) or output_file == scene_file:
        raise OpenToonzPackageError("Output scene must be a different .tnz file inside the selected OpenToonz project")
    if not output_file.parent.is_dir():
        raise NotADirectoryError(output_file.parent)
    if output_file.exists():
        raise OpenToonzPackageError("Output scene already exists; refusing to overwrite")

    backup_path = package_dir / "source-scene-backup.tnz"
    script_path = package_dir / "import-into-scene-copy.js"
    if backup_path.exists() or script_path.exists():
        raise OpenToonzPackageError("A scene-copy script/backup already exists for this package")
    registered = False
    source_mtime_ms = int(scene_file.stat().st_mtime * 1000)
    source_hash = package["scene_sha256"]
    try:
        shutil.copy2(scene_file, backup_path)
        if sha256_file(backup_path) != source_hash:
            raise OpenToonzPackageError("Source scene backup SHA-256 mismatch")
        config = {
            "sourceScenePath": str(scene_file).replace("\\", "/"),
            "sourceSceneMtimeMs": source_mtime_ms,
            "mtimeToleranceMs": int(mtime_tolerance_ms),
            "outputScenePath": str(output_file).replace("\\", "/"),
            "levelName": package["level_name"],
            "columnIndex": int(package["column_index"]),
            "startRow": int(package["start_row"]),
            "expectedFrameCount": len(script_frames),
            "frames": script_frames,
        }
        script_text = _build_toonzscript(config)
        script_path.write_text(script_text, encoding="utf-8")
        instructions_path = package_dir / "RUN-ToonzScript.md"
        instructions_path.write_text(
            """# Create a new OpenToonz scene copy

1. Ensure the source scene is closed or not being edited.
2. In OpenToonz choose **File → Script → Run Script…**.
3. Select the generated `import-into-scene-copy.js` file in this package.
4. Read the Script Console output. The script checks the source scene timestamp, target level name,
   output path, frame files, target Xsheet cells and sequence frame count.
5. The script saves a new scene copy at the path returned by the CLI. It never saves over the source .tnz.
6. Open the new scene copy, inspect the loaded level and Xsheet exposure, save again if needed,
   close/reopen and play the sequence to confirm it.
7. After the new scene is verified, record the user's confirmation:

```bash
aianim --root WORKSPACE opentoonz-package-mark-scene-created PACKAGE_ID --confirm
```

The package contains a byte-for-byte backup of the original source scene. If the script aborts,
the original scene is still the authoritative scene; review the error and regenerate a package
rather than manually editing the original.
""",
            encoding="utf-8",
        )
        script_hash = sha256_file(script_path)
        backup_hash = sha256_file(backup_path)

        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
            ).fetchone()
            current_project = con.execute(
                "SELECT status FROM projects WHERE id=?", (package["project_id"],)
            ).fetchone()
            if not current or current["status"] != "READY":
                raise OpenToonzPackageError("Package state changed while the ToonzScript was being prepared")
            if not current_project or current_project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state while the ToonzScript was being prepared")
            if sha256_file(scene_file) != source_hash or int(scene_file.stat().st_mtime * 1000) != source_mtime_ms:
                raise OpenToonzPackageError("Source scene changed while the ToonzScript was being prepared")
            if sha256_file(manifest_path) != package["manifest_sha256"]:
                raise OpenToonzPackageError("Package manifest changed while the ToonzScript was being prepared")
            plan_path = package_dir / "opentoonz-mapping-plan.json"
            if sha256_file(plan_path) != package["mapping_plan_sha256"]:
                raise OpenToonzPackageError("Mapping plan changed while the ToonzScript was being prepared")
            updated = con.execute(
                """UPDATE opentoonz_import_packages SET status='SCRIPT_READY',
                script_path=?,script_sha256=?,source_scene_backup_path=?,
                source_scene_backup_sha256=?,output_scene_path=?,updated_at=?
                WHERE id=? AND status='READY'""",
                (str(script_path), script_hash, str(backup_path), backup_hash,
                 str(output_file), now(), package_id),
            )
            if updated.rowcount != 1:
                raise OpenToonzPackageError("Package was not READY when script metadata was committed")
        registered = True
        log_event(
            studio.db, "OPENTOONZ", "user", "opentoonz_scene_copy_script_created",
            "opentoonz_import_package", package_id,
            {"script_path": str(script_path), "script_sha256": script_hash,
             "source_scene_backup_path": str(backup_path), "output_scene_path": str(output_file),
             "source_scene_sha256": source_hash, "frame_count": len(script_frames)},
        )
        return {
            "status": "SCRIPT_READY",
            "package_id": package_id,
            "script_path": str(script_path),
            "script_sha256": script_hash,
            "source_scene_backup_path": str(backup_path),
            "source_scene_backup_sha256": backup_hash,
            "source_scene_preserved": True,
            "output_scene_path": str(output_file),
            "frame_count": len(script_frames),
            "requires_manual_execution": True,
        }
    except Exception:
        if not registered:
            script_path.unlink(missing_ok=True)
            backup_path.unlink(missing_ok=True)
        raise


def mark_opentoonz_package_scene_created(
    studio, package_id: str, confirmed: bool = False
) -> dict:
    """Record the user's confirmation that ToonzScript created and saved a new scene."""
    if not confirmed:
        raise PermissionError(
            "Explicit --confirm is required after running the script and checking the new scene in OpenToonz"
        )
    verify_opentoonz_import_package(studio, package_id)
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package or package["status"] != "SCRIPT_READY":
        raise OpenToonzPackageError("Only a SCRIPT_READY package can be marked as a created scene")
    script_path = Path(package["script_path"]).resolve()
    backup_path = Path(package["source_scene_backup_path"]).resolve()
    source_scene = Path(package["scene_path"]).resolve()
    output_scene = Path(package["output_scene_path"]).resolve()
    package_dir = Path(package["package_dir"]).resolve()
    project_root = Path(package["opentoonz_project_root"]).resolve()
    if not _within(script_path, package_dir) or not script_path.is_file():
        raise OpenToonzPackageError("Generated ToonzScript is missing or outside its package")
    if sha256_file(script_path) != package["script_sha256"]:
        raise OpenToonzPackageError("Generated ToonzScript SHA-256 mismatch")
    if not _within(backup_path, package_dir) or not backup_path.is_file():
        raise OpenToonzPackageError("Source scene backup is missing or outside its package")
    if sha256_file(backup_path) != package["source_scene_backup_sha256"]:
        raise OpenToonzPackageError("Source scene backup SHA-256 mismatch")
    if not _within(output_scene, project_root) or output_scene == source_scene:
        raise OpenToonzPackageError("Output scene is not a separate file inside the OpenToonz project")
    if not output_scene.is_file():
        raise FileNotFoundError(output_scene)
    if not source_scene.is_file() or sha256_file(source_scene) != package["scene_sha256"]:
        raise OpenToonzPackageError("Original source scene changed; refusing to confirm scene-copy import")
    if sha256_file(backup_path) != sha256_file(source_scene):
        raise OpenToonzPackageError("Source scene backup no longer matches the preserved original")
    # Parse the output as a .tnz XML scene. A valid parse does not replace visual GUI review.
    inspect_scene(output_scene)
    output_hash = sha256_file(output_scene)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute(
            "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
        ).fetchone()
        project = con.execute(
            "SELECT status FROM projects WHERE id=?", (package["project_id"],)
        ).fetchone()
        if not current or current["status"] != "SCRIPT_READY":
            raise OpenToonzPackageError("Package state changed before scene-copy confirmation")
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project entered a protected state before scene-copy confirmation")
        if current["script_sha256"] != package["script_sha256"] or sha256_file(script_path) != package["script_sha256"]:
            raise OpenToonzPackageError("ToonzScript changed during scene-copy confirmation")
        if (not output_scene.is_file() or sha256_file(output_scene) != output_hash
                or sha256_file(source_scene) != package["scene_sha256"]
                or sha256_file(backup_path) != package["source_scene_backup_sha256"]):
            raise OpenToonzPackageError("Source/output scene or source backup changed during confirmation")
        updated = con.execute(
            """UPDATE opentoonz_import_packages SET status='IMPORTED',scene_path=?,
            scene_sha256=?,output_scene_sha256=?,imported_at=?,updated_at=?
            WHERE id=? AND status='SCRIPT_READY'""",
            (str(output_scene), output_hash, output_hash, now(), now(), package_id),
        )
        if updated.rowcount != 1:
            raise OpenToonzPackageError("Package state changed before scene-copy confirmation could commit")
    log_event(
        studio.db, "OPENTOONZ", "user", "opentoonz_scene_copy_confirmed",
        "opentoonz_import_package", package_id,
        {"output_scene_path": str(output_scene), "output_scene_sha256": output_hash,
         "original_scene_preserved": str(source_scene), "script_sha256": package["script_sha256"]},
    )
    return studio.db.one("SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,))


def mark_opentoonz_package_imported(studio, package_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required after the level is loaded and the .tnz scene is saved")
    verify_opentoonz_import_package(studio, package_id)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        package = con.execute(
            "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
        ).fetchone()
        if not package or package["status"] != "READY":
            raise OpenToonzPackageError("Only READY packages can be marked imported")
        project = con.execute("SELECT status FROM projects WHERE id=?", (package["project_id"],)).fetchone()
        batch = con.execute("SELECT status FROM frame_batches WHERE id=?", (package["batch_id"],)).fetchone()
        scene_path = Path(package["scene_path"])
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        if not batch or batch["status"] != "IMPORTED":
            raise OpenToonzPackageError("Source frame batch is no longer imported")
        if not scene_path.is_file():
            raise FileNotFoundError(scene_path)
        con.execute(
            "UPDATE opentoonz_import_packages SET status='IMPORTED',imported_at=?,updated_at=? WHERE id=?",
            (now(), now(), package_id),
        )
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_marked_imported",
              "opentoonz_import_package", package_id,
              {"confirmation": "user_confirmed_level_loaded_and_scene_saved"})
    return studio.db.one("SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,))


def mark_opentoonz_package_detached(studio, package_id: str, confirmed: bool = False) -> dict:
    if not confirmed:
        raise PermissionError("Explicit --confirm is required after removing the level and saving the scene")
    verify_opentoonz_import_package(studio, package_id)
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package or package["status"] != "IMPORTED":
        raise OpenToonzPackageError("Only an IMPORTED package can be marked DETACHED")
    final_scene_hash = ""
    if package["output_scene_path"]:
        final_scene = Path(package["output_scene_path"]).resolve()
        if not final_scene.is_file():
            raise FileNotFoundError(final_scene)
        if not _within(final_scene, Path(package["opentoonz_project_root"]).resolve()):
            raise OpenToonzPackageError("Output scene is outside the OpenToonz project")
        inspect_scene(final_scene)
        final_scene_hash = sha256_file(final_scene)
    with studio.db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        current = con.execute(
            "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
        ).fetchone()
        if not current or current["status"] != "IMPORTED":
            raise OpenToonzPackageError("Package state changed before DETACHED confirmation")
        project = con.execute("SELECT status FROM projects WHERE id=?", (package["project_id"],)).fetchone()
        if not project or project["status"] in BLOCKING_PROJECT_STATES:
            raise PermissionError("Project is paused, under user control, cancelled or blocked")
        if package["output_scene_path"] and final_scene_hash:
            if sha256_file(final_scene) != final_scene_hash:
                raise OpenToonzPackageError("Output scene changed during DETACHED confirmation")
            con.execute(
                """UPDATE opentoonz_import_packages
                SET status='DETACHED',detached_at=?,output_scene_sha256=?,scene_sha256=?,updated_at=?
                WHERE id=?""",
                (now(), final_scene_hash, final_scene_hash, now(), package_id),
            )
        else:
            con.execute(
                "UPDATE opentoonz_import_packages SET status='DETACHED',detached_at=?,updated_at=? WHERE id=?",
                (now(), now(), package_id),
            )
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_marked_detached",
              "opentoonz_import_package", package_id,
              {"confirmation": "user_confirmed_level_removed_and_scene_saved"})
    return studio.db.one("SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,))


def rollback_opentoonz_import_package(studio, package_id: str, confirmed_unused: bool = False) -> dict:
    """Archive a package only before use or after the user confirms it is detached."""
    if not confirmed_unused:
        raise PermissionError("Explicit --confirm-unused is required before archiving package files")
    package = studio.db.one(
        "SELECT * FROM opentoonz_import_packages WHERE id=?", (package_id,)
    )
    if not package:
        raise OpenToonzPackageError("OpenToonz import package not found")
    if package["status"] not in {"READY", "SCRIPT_READY", "DETACHED"}:
        raise OpenToonzPackageError(
            "Only READY, SCRIPT_READY (script not yet applied) or DETACHED packages may be archived"
        )
    verify_opentoonz_import_package(studio, package_id)
    project = studio.db.one("SELECT status FROM projects WHERE id=?", (package["project_id"],))
    if not project or project["status"] in BLOCKING_PROJECT_STATES:
        raise PermissionError("Project is paused, under user control, cancelled or blocked")
    package_dir = Path(package["package_dir"]).resolve()
    extras_dir = Path(package["extras_dir"]).resolve()
    archive_root = extras_dir / "AIAnimationStudio_Archive"
    if archive_root.is_symlink():
        raise OpenToonzPackageError("OpenToonz archive directory must not be a symbolic link")
    archive_root_created = not archive_root.exists()
    archive_root.mkdir(parents=True, exist_ok=True)
    archive_dir = archive_root / package_id
    if archive_dir.exists():
        raise OpenToonzPackageError("OpenToonz package archive destination already exists")
    os.replace(package_dir, archive_dir)
    try:
        with studio.db.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            current = con.execute(
                "SELECT status,package_dir,project_id FROM opentoonz_import_packages WHERE id=?",
                (package_id,),
            ).fetchone()
            project = con.execute(
                "SELECT status FROM projects WHERE id=?", (package["project_id"],)
            ).fetchone()
            if not current or current["status"] != package["status"] or current["package_dir"] != package["package_dir"]:
                raise OpenToonzPackageError("Package state changed during archive operation")
            if not project or project["status"] in BLOCKING_PROJECT_STATES:
                raise PermissionError("Project entered a protected state before package archive")
            con.execute(
                """UPDATE opentoonz_import_packages
                SET status='ARCHIVED',package_dir=?,manifest_path=?,archived_path=?,updated_at=?
                WHERE id=?""",
                (str(archive_dir), str(archive_dir / Path(package["manifest_path"]).name),
                 str(archive_dir), now(), package_id),
            )
    except Exception:
        os.replace(archive_dir, package_dir)
        if archive_root_created:
            try:
                archive_root.rmdir()
            except OSError:
                pass
        raise
    log_event(studio.db, "OPENTOONZ", "user", "opentoonz_import_package_archived",
              "opentoonz_import_package", package_id,
              {"archive": str(archive_dir), "previous_status": package["status"]})
    return {
        "status": "ARCHIVED",
        "package_id": package_id,
        "archive": str(archive_dir),
        "files_preserved": True,
    }


def list_opentoonz_import_packages(studio, project_id: str | None = None) -> list[dict]:
    if project_id:
        return studio.db.rows(
            "SELECT * FROM opentoonz_import_packages WHERE project_id=? ORDER BY created_at DESC",
            (project_id,),
        )
    return studio.db.rows("SELECT * FROM opentoonz_import_packages ORDER BY created_at DESC")
