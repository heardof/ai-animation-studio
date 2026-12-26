"""Render 3 distinct visual style variants of the same subject/scene in Blender 5.3.1.

Covers V2-1461 (multi-style comparison samples), V2-1468 (3 style directions),
and V2-1579 (combining geometry/shading techniques with a controlled render method).

Outputs to D:\\ai-animation-studio-output\\multistyle_3ways (via scripts._output_dir).
Zero AI video generation; zero network calls.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import bpy  # type: ignore[import-not-found]

STYLES = (
    {
        "style_id": "cel_anime_blue",
        "label": "Cel-Shaded Anime Blue",
        "base": (0.24, 0.56, 0.94),
        "shadow": (0.08, 0.20, 0.44),
        "bg": (0.76, 0.86, 0.96),
        "interpolation": "CONSTANT",
        "roughness": 0.85,
        "sun_energy": 3.2,
    },
    {
        "style_id": "warm_pastel_storybook",
        "label": "Warm Pastel Storybook",
        "base": (0.94, 0.62, 0.46),
        "shadow": (0.58, 0.34, 0.28),
        "bg": (0.98, 0.93, 0.84),
        "interpolation": "LINEAR",
        "roughness": 0.95,
        "sun_energy": 2.4,
    },
    {
        "style_id": "noir_monochrome",
        "label": "Noir High-Contrast Monochrome",
        "base": (0.82, 0.82, 0.85),
        "shadow": (0.05, 0.05, 0.07),
        "bg": (0.12, 0.13, 0.16),
        "interpolation": "CONSTANT",
        "roughness": 0.35,
        "sun_energy": 5.0,
    },
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_style_material(spec: dict) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=f"Mat_{spec['style_id']}")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*spec["base"], 1.0)
    bsdf.inputs["Roughness"].default_value = spec["roughness"]
    s2rgb = nodes.new("ShaderNodeShaderToRGB")
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = spec["interpolation"]
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (*spec["shadow"], 1.0)
    ramp.color_ramp.elements[1].position = 0.42
    ramp.color_ramp.elements[1].color = (*spec["base"], 1.0)
    links.new(bsdf.outputs["BSDF"], s2rgb.inputs["Shader"])
    links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], out.inputs["Surface"])
    return mat


def render_variant(out_dir: Path, spec: dict) -> dict:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 360
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("StyleWorld")
    scene.world = world
    world.use_nodes = True
    bg_node = world.node_tree.nodes.get("Background")
    if bg_node:
        bg_node.inputs[0].default_value = (*spec["bg"], 1.0)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0, location=(0.0, 0.0, 1.0))
    hero = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    hero.data.materials.append(build_style_material(spec))

    bpy.ops.mesh.primitive_plane_add(size=10.0, location=(0.0, 0.0, 0.0))
    bpy.ops.object.light_add(type="SUN", location=(4.0, -3.0, 6.0))
    sun = bpy.context.active_object
    sun.rotation_euler = (0.7, 0.2, 0.6)
    sun.data.energy = spec["sun_energy"]

    bpy.ops.object.camera_add(location=(0.0, -4.6, 1.5), rotation=(1.46, 0.0, 0.0))
    scene.camera = bpy.context.active_object

    png_path = out_dir / f"{spec['style_id']}.png"
    scene.render.filepath = str(png_path)
    bpy.ops.render.render(write_still=True)
    return {
        "style_id": spec["style_id"],
        "label": spec["label"],
        "interpolation": spec["interpolation"],
        "roughness": spec["roughness"],
        "image_file": str(png_path),
        "bytes": png_path.stat().st_size,
        "sha256": sha256_file(png_path),
    }


def main() -> None:
    out_dir = Path(sys.argv[sys.argv.index("--") + 1]).resolve() if "--" in sys.argv else Path(r"D:\ai-animation-studio-output\multistyle_3ways")
    out_dir.mkdir(parents=True, exist_ok=True)
    variants = [render_variant(out_dir, spec) for spec in STYLES]
    manifest = {
        "ai_video_generation": "PROHIBITED",
        "blender_version": bpy.app.version_string,
        "variant_count": len(variants),
        "all_hashes_unique": len({v["sha256"] for v in variants}) == len(variants),
        "variants": variants,
    }
    manifest_path = out_dir / "multistyle_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote: {manifest_path}")


if __name__ == "__main__":
    main()
