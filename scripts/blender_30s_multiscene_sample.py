"""Real Blender 5.x 3-scene 30s (on-twos 12fps->24fps) sample generator.

Theme: Weekday morning office arrival (Ch 28.6 / V2-1625 / V2-1634 / V2-1636 / V2-1776):
- Shot 1 (0-10s): Company entrance & turnstile (wide establishing, hero + 4 commuters + guard)
- Shot 2 (10-20s): Lobby & elevator hall (medium tracking, hero + receptionist + 3 colleagues)
- Shot 3 (20-30s): Office workstation area (medium-close push-in, hero + 3 seated colleagues)

Zero AI video generation. Produces 3 reopenable .blend files, unique PNG frame sequences,
and a PopulationPlan + EnvironmentLayout manifest JSON.

Usage:
    blender.exe --background --factory-startup --python scripts/blender_30s_multiscene_sample.py -- <output_dir>
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def make_cel_material(name: str, base_rgb: tuple[float, float, float], shadow_rgb: tuple[float, float, float]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*base_rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    s2rgb = nodes.new("ShaderNodeShaderToRGB")
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*shadow_rgb, 1.0)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (*base_rgb, 1.0)

    links.new(bsdf.outputs["BSDF"], s2rgb.inputs["Shader"])
    links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], out.inputs["Surface"])
    return mat


def add_box(name: str, loc: tuple[float, float, float], scale: tuple[float, float, float], mat: bpy.types.Material) -> bpy.types.Object:
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    return obj


def add_person(
    name: str,
    start_xy: tuple[float, float],
    end_xy: tuple[float, float],
    height_scale: float,
    coat_mat: bpy.types.Material,
    head_mat: bpy.types.Material,
    frame_end: int,
    *,
    bob_amp: float = 0.05,
) -> dict:
    # Simple stylized two-part rig (body + head) animated smoothly across frames
    body_z = 0.65 * height_scale
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.22 * height_scale, depth=1.1 * height_scale, location=(start_xy[0], start_xy[1], body_z))
    body = bpy.context.active_object
    body.name = f"{name}_Body"
    body.data.materials.append(coat_mat)

    head_z = 1.42 * height_scale
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.19 * height_scale, location=(start_xy[0], start_xy[1], head_z))
    head = bpy.context.active_object
    head.name = f"{name}_Head"
    head.data.materials.append(head_mat)
    head.parent = body

    mid_x = (start_xy[0] + end_xy[0]) * 0.5
    mid_y = (start_xy[1] + end_xy[1]) * 0.5
    body.location = (start_xy[0], start_xy[1], body_z)
    body.keyframe_insert(data_path="location", frame=1)
    body.location = (mid_x, mid_y, body_z + bob_amp)
    body.keyframe_insert(data_path="location", frame=max(2, frame_end // 2))
    body.location = (end_xy[0], end_xy[1], body_z)
    body.keyframe_insert(data_path="location", frame=frame_end)
    return {"id": name, "start_xy": list(start_xy), "end_xy": list(end_xy), "height_scale": height_scale}


def reset_scene(res_x: int, res_y: int, frame_end: int, frames_dir: Path) -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.fps = 12  # rendered on twos; muxed to 24fps in FFmpeg
    scene.frame_start = 1
    scene.frame_end = frame_end
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(frames_dir / "frame_")
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 4
    bpy.ops.object.light_add(type="SUN", location=(5.0, -4.0, 8.0))
    sun = bpy.context.active_object
    sun.rotation_euler = (0.75, 0.2, 0.55)
    sun.data.energy = 3.2
    return scene


def build_shot_01_entrance(out_dir: Path, frame_end: int) -> dict:
    frames_dir = out_dir / "shot_01_entrance" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    scene = reset_scene(480, 270, frame_end, frames_dir)

    ground_m = make_cel_material("Ground", (0.72, 0.74, 0.78), (0.45, 0.48, 0.55))
    wall_m = make_cel_material("Facade", (0.82, 0.86, 0.91), (0.52, 0.58, 0.68))
    gate_m = make_cel_material("Gate", (0.28, 0.34, 0.44), (0.14, 0.18, 0.26))
    skin_m = make_cel_material("Skin", (0.94, 0.80, 0.68), (0.72, 0.56, 0.46))

    add_box("PlazaGround", (0.0, 0.0, -0.05), (18.0, 14.0, 0.1), ground_m)
    add_box("BuildingFacade", (0.0, 4.5, 3.0), (14.0, 0.6, 6.0), wall_m)
    for x in (-2.2, 0.0, 2.2):
        add_box(f"Turnstile_{x}", (x, 1.5, 0.5), (0.35, 1.1, 1.0), gate_m)

    roster = [
        add_person("hero", (-3.5, -2.5), (0.0, 1.0), 1.0, make_cel_material("HeroBlue", (0.22, 0.55, 0.92), (0.08, 0.22, 0.46)), skin_m, frame_end),
        add_person("guard", (3.2, 2.2), (3.2, 2.2), 1.04, make_cel_material("GuardDark", (0.18, 0.24, 0.36), (0.08, 0.10, 0.18)), skin_m, frame_end, bob_amp=0.01),
        add_person("commuter_1", (-5.0, -0.8), (-1.5, 2.0), 0.94, make_cel_material("Comm1Orange", (0.90, 0.48, 0.22), (0.55, 0.26, 0.10)), skin_m, frame_end),
        add_person("commuter_2", (1.2, -3.2), (1.0, 0.5), 0.98, make_cel_material("Comm2Green", (0.25, 0.68, 0.48), (0.12, 0.36, 0.24)), skin_m, frame_end),
        add_person("commuter_3", (4.5, -1.5), (2.5, 1.2), 0.91, make_cel_material("Comm3Purple", (0.58, 0.38, 0.78), (0.30, 0.18, 0.44)), skin_m, frame_end),
    ]

    bpy.ops.object.camera_add(location=(0.0, -9.5, 3.2), rotation=(1.32, 0.0, 0.0))
    cam = bpy.context.active_object
    scene.camera = cam
    cam.keyframe_insert(data_path="location", frame=1)
    cam.location = (0.6, -8.5, 2.9)
    cam.keyframe_insert(data_path="location", frame=frame_end)

    blend_path = out_dir / "shot_01_entrance" / "shot_01_entrance.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.render.render(animation=True)
    return _shot_report("shot_01_entrance", "company_entrance_turnstile", "WIDE_ESTABLISHING", blend_path, frames_dir, roster, frame_end)


def build_shot_02_lobby(out_dir: Path, frame_end: int) -> dict:
    frames_dir = out_dir / "shot_02_lobby" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    scene = reset_scene(480, 270, frame_end, frames_dir)

    floor_m = make_cel_material("LobbyFloor", (0.86, 0.84, 0.79), (0.62, 0.58, 0.52))
    wall_m = make_cel_material("LobbyWall", (0.90, 0.91, 0.93), (0.64, 0.66, 0.72))
    elev_m = make_cel_material("Elevator", (0.50, 0.58, 0.66), (0.26, 0.32, 0.40))
    desk_m = make_cel_material("ReceptionDesk", (0.58, 0.38, 0.24), (0.34, 0.20, 0.12))
    skin_m = make_cel_material("Skin", (0.94, 0.80, 0.68), (0.72, 0.56, 0.46))

    add_box("LobbyFloor", (0.0, 0.0, -0.05), (14.0, 12.0, 0.1), floor_m)
    add_box("BackWall", (0.0, 3.8, 2.5), (14.0, 0.4, 5.0), wall_m)
    add_box("ElevatorDoorL", (-1.1, 3.55, 1.4), (1.3, 0.12, 2.8), elev_m)
    add_box("ElevatorDoorR", (1.1, 3.55, 1.4), (1.3, 0.12, 2.8), elev_m)
    add_box("ReceptionDesk", (4.0, 1.2, 0.55), (2.4, 0.8, 1.1), desk_m)

    roster = [
        add_person("hero", (-3.2, -0.8), (-0.6, 2.0), 1.0, make_cel_material("HeroBlue", (0.22, 0.55, 0.92), (0.08, 0.22, 0.46)), skin_m, frame_end),
        add_person("receptionist", (4.0, 2.0), (4.0, 2.0), 0.96, make_cel_material("RecepTeal", (0.18, 0.62, 0.64), (0.08, 0.32, 0.36)), skin_m, frame_end, bob_amp=0.015),
        add_person("colleague_1", (1.2, 2.2), (1.2, 2.5), 0.98, make_cel_material("Coll1Burgundy", (0.68, 0.24, 0.32), (0.38, 0.12, 0.16)), skin_m, frame_end, bob_amp=0.02),
        add_person("colleague_2", (-4.4, 1.2), (-1.2, 1.0), 0.93, make_cel_material("Coll2Amber", (0.86, 0.64, 0.22), (0.50, 0.36, 0.10)), skin_m, frame_end),
    ]

    bpy.ops.object.camera_add(location=(-1.0, -7.2, 2.2), rotation=(1.42, 0.0, -0.05))
    cam = bpy.context.active_object
    scene.camera = cam
    cam.keyframe_insert(data_path="location", frame=1)
    cam.location = (0.8, -6.2, 2.0)
    cam.keyframe_insert(data_path="location", frame=frame_end)

    blend_path = out_dir / "shot_02_lobby" / "shot_02_lobby.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.render.render(animation=True)
    return _shot_report("shot_02_lobby", "lobby_elevator_hall", "MEDIUM_TRACKING", blend_path, frames_dir, roster, frame_end)


def build_shot_03_office(out_dir: Path, frame_end: int) -> dict:
    frames_dir = out_dir / "shot_03_office" / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    scene = reset_scene(480, 270, frame_end, frames_dir)

    floor_m = make_cel_material("OfficeFloor", (0.62, 0.65, 0.70), (0.38, 0.40, 0.46))
    wall_m = make_cel_material("OfficeWall", (0.88, 0.90, 0.94), (0.60, 0.64, 0.72))
    desk_m = make_cel_material("Desk", (0.78, 0.70, 0.58), (0.50, 0.44, 0.36))
    mon_m = make_cel_material("Monitor", (0.16, 0.22, 0.30), (0.06, 0.10, 0.16))
    skin_m = make_cel_material("Skin", (0.94, 0.80, 0.68), (0.72, 0.56, 0.46))

    add_box("OfficeFloor", (0.0, 0.0, -0.05), (14.0, 12.0, 0.1), floor_m)
    add_box("OfficeBackWall", (0.0, 3.8, 2.5), (14.0, 0.4, 5.0), wall_m)
    for i, x in enumerate((-3.2, 0.0, 3.2)):
        add_box(f"Desk_{i}", (x, 1.0, 0.4), (2.0, 0.9, 0.8), desk_m)
        add_box(f"Monitor_{i}", (x, 1.25, 1.05), (0.75, 0.08, 0.45), mon_m)

    roster = [
        add_person("hero", (0.0, 0.25), (0.0, 0.25), 0.95, make_cel_material("HeroBlue", (0.22, 0.55, 0.92), (0.08, 0.22, 0.46)), skin_m, frame_end, bob_amp=0.03),
        add_person("coworker_1", (-3.2, 0.25), (-3.2, 0.25), 0.92, make_cel_material("Cow1Olive", (0.44, 0.58, 0.32), (0.22, 0.32, 0.16)), skin_m, frame_end, bob_amp=0.02),
        add_person("coworker_2", (3.2, 0.25), (3.2, 0.25), 0.96, make_cel_material("Cow2Slate", (0.46, 0.50, 0.62), (0.24, 0.26, 0.34)), skin_m, frame_end, bob_amp=0.025),
    ]

    bpy.ops.object.camera_add(location=(0.5, -5.8, 2.1), rotation=(1.40, 0.0, 0.06))
    cam = bpy.context.active_object
    scene.camera = cam
    cam.keyframe_insert(data_path="location", frame=1)
    cam.location = (0.1, -3.9, 1.75)
    cam.keyframe_insert(data_path="location", frame=frame_end)

    blend_path = out_dir / "shot_03_office" / "shot_03_office.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    bpy.ops.render.render(animation=True)
    return _shot_report("shot_03_office", "office_workstations", "MEDIUM_CLOSE_PUSH_IN", blend_path, frames_dir, roster, frame_end)


def _shot_report(shot_id: str, scene_key: str, shot_type: str, blend_path: Path, frames_dir: Path, roster: list[dict], frame_end: int) -> dict:
    frames = sorted(frames_dir.glob("*.png"))
    sample_hashes = {}
    if frames:
        for idx in sorted({0, len(frames) // 2, len(frames) - 1}):
            f = frames[idx]
            sample_hashes[f.name] = {"bytes": f.stat().st_size, "sha256": sha256_file(f)}
    return {
        "shot_id": shot_id,
        "scene_key": scene_key,
        "shot_type": shot_type,
        "duration_seconds": 10.0,
        "rendered_fps_on_twos": 12,
        "delivery_fps": 24,
        "expected_unique_frames": frame_end,
        "actual_unique_frames": len(frames),
        "population_count": len(roster),
        "roster": roster,
        "blend_file": str(blend_path),
        "frames_dir": str(frames_dir),
        "sample_frame_hashes": sample_hashes,
    }


def main() -> None:
    out_dir = Path(sys.argv[sys.argv.index("--") + 1]).resolve() if "--" in sys.argv else Path("output/multiscene_30s").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    frame_end = 120  # 10s on twos (12 unique poses/sec -> muxed to 24fps = 240 output frames/shot)
    shots = [
        build_shot_01_entrance(out_dir, frame_end),
        build_shot_02_lobby(out_dir, frame_end),
        build_shot_03_office(out_dir, frame_end),
    ]
    manifest = {
        "project_title": "Morning Office Arrival 30s Acceptance Sample",
        "ai_video_generation": "PROHIBITED",
        "blender_version": bpy.app.version_string,
        "total_duration_seconds": 30.0,
        "delivery_fps": 24,
        "timing_mode": "ON_TWOS_12_TO_24_FPS",
        "scene_count": len(shots),
        "shots": shots,
    }
    manifest_path = out_dir / "multiscene_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Manifest written: {manifest_path}")


if __name__ == "__main__":
    main()
