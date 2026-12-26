"""Real Blender 5.x headless NPR/Cel-shading (三渲二) minimal sample generator.

Usage:
    blender.exe --background --factory-startup --python scripts/blender_cel_sample.py -- <output_dir>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]


def build_cel_material(name: str = "CelToonMat") -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (-200, 0)
    bsdf.inputs["Base Color"].default_value = (0.25, 0.58, 0.92, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85

    s2rgb = nodes.new("ShaderNodeShaderToRGB")
    s2rgb.location = (80, 0)

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (320, 0)
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.09, 0.21, 0.42, 1.0)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (0.36, 0.72, 0.98, 1.0)

    links.new(bsdf.outputs["BSDF"], s2rgb.inputs["Shader"])
    links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], out.inputs["Surface"])
    return mat


def main() -> None:
    if "--" in sys.argv:
        out_dir = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    else:
        out_dir = Path("output/blender_cel_sample").resolve()
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 6
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(frames_dir / "frame_")

    # Stylized subject with Toon/Cel shader
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0.0, 0.0, 1.0))
    hero = bpy.context.active_object
    hero.name = "HeroCelSphere"
    bpy.ops.object.shade_smooth()
    mat = build_cel_material()
    hero.data.materials.append(mat)

    # Simple bounce animation across 6 frames
    hero.location = (0.0, 0.0, 1.0)
    hero.keyframe_insert(data_path="location", frame=1)
    hero.location = (0.4, 0.0, 1.35)
    hero.keyframe_insert(data_path="location", frame=3)
    hero.location = (0.8, 0.0, 1.0)
    hero.keyframe_insert(data_path="location", frame=6)

    # Sun light
    bpy.ops.object.light_add(type="SUN", location=(4.0, -3.0, 6.0))
    sun = bpy.context.active_object
    sun.rotation_euler = (0.7, 0.2, 0.6)
    sun.data.energy = 3.0

    # Camera
    bpy.ops.object.camera_add(location=(0.4, -5.0, 1.6), rotation=(1.45, 0.0, 0.0))
    scene.camera = bpy.context.active_object

    blend_path = out_dir / "cel_sample.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    # Reproducible node-graph recipe export
    recipe = {
        "recipe_id": "blender_cel_shader_to_rgb_v1",
        "blender_version": bpy.app.version_string,
        "render_engine": scene.render.engine,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "fps": scene.render.fps,
        "frame_range": [scene.frame_start, scene.frame_end],
        "shader_nodes": [
            {"type": n.type, "name": n.name} for n in mat.node_tree.nodes
        ],
        "blend_file": str(blend_path),
        "frames_dir": str(frames_dir),
    }
    recipe_path = out_dir / "cel_recipe.json"
    recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False), encoding="utf-8")

    # Headless render 6 consecutive frames
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
