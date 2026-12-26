"""Headless Blender helper: load an approved CC0 HDRI, save .blend, and render a test frame."""
from __future__ import annotations

import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    hdr_path = Path(args[0]).resolve()
    blend_out = Path(args[1]).resolve()
    png_out = Path(args[2]).resolve()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("PolyHavenWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(hdr_path), check_existing=False)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0.0, 0.0, 1.0))
    sphere = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    mat = bpy.data.materials.new("MirrorChromeCheck")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Metallic"].default_value = 0.9
        bsdf.inputs["Roughness"].default_value = 0.15
    sphere.data.materials.append(mat)

    bpy.ops.mesh.primitive_plane_add(size=8.0, location=(0.0, 0.0, 0.0))
    bpy.ops.object.camera_add(location=(0.0, -4.2, 1.4), rotation=(1.46, 0.0, 0.0))
    scene.camera = bpy.context.active_object

    blend_out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_out))
    scene.render.filepath = str(png_out)
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
