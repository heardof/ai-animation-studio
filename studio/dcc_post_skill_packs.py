"""V2.0.0 Chapter 29 DCC, 2D, compositing, editing & audio skill packs (V2-1808..V2-1815, V2-1817..V2-1825).

Provides versioned, evidence-gated ToolSkillPack descriptors covering:
- Houdini (V2-1808..V2-1810)
- Blender (V2-1811..V2-1812)
- Toon Boom Harmony (V2-1813)
- Moho (V2-1814)
- TVPaint (V2-1815)
- Krita / Clip Studio Paint (V2-1817)
- DaVinci Resolve (V2-1818)
- Fusion (V2-1819)
- Nuke (V2-1820)
- Natron (V2-1821)
- After Effects / Cavalry (V2-1822)
- Kdenlive / Resolve editing (V2-1823)
- REAPER (V2-1824)
- Ardour / Audacity (V2-1825)

Hard policy: ai_video_generation = "PROHIBITED". Commercial/paid tools always
surface license/cost approval requirements and never auto-purchase.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


POLICY_AI_VIDEO = "PROHIBITED"


@dataclass(frozen=True)
class ToolSkillPack:
    tool_id: str
    display_name: str
    category: str  # dcc_3d | anim_2d | painting | compositing | motion_graphics | editing | audio
    task_ids: Tuple[str, ...]
    license_model: str  # open_source | commercial | freemium
    requires_paid_approval: bool
    automation_api: str
    core_capabilities: Tuple[str, ...]
    manual_handover_boundaries: Tuple[str, ...]
    default_skill_ceiling: str = "L2"
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.default_skill_ceiling not in ("L0", "L1", "L2", "L3", "L4"):
            raise ValueError(f"Invalid skill ceiling: {self.default_skill_ceiling}")


DEFAULT_TOOL_SKILL_PACKS: Tuple[ToolSkillPack, ...] = (
    ToolSkillPack(
        tool_id="houdini",
        display_name="Houdini",
        category="dcc_3d",
        task_ids=("V2-1808", "V2-1809", "V2-1810"),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="hou / hython / PDG / Solaris USD",
        core_capabilities=("SOP/VEX procedural modeling", "FX simulation caches", "Crowd & KineFX", "Solaris/USD/Karma"),
        manual_handover_boundaries=("Commercial license activation", "Interactive VEX lookdev signoff"),
    ),
    ToolSkillPack(
        tool_id="blender",
        display_name="Blender",
        category="dcc_3d",
        task_ids=("V2-1811", "V2-1812"),
        license_model="open_source",
        requires_paid_approval=False,
        automation_api="bpy / CLI --background",
        core_capabilities=("Python scene build", "Geometry Nodes", "Grease Pencil", "Rigging", "Cycles/Eevee & Compositor"),
        manual_handover_boundaries=("Hero animation polish", "Final artistic shading approval"),
    ),
    ToolSkillPack(
        tool_id="toon_boom_harmony",
        display_name="Toon Boom Harmony",
        category="anim_2d",
        task_ids=("V2-1813",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="Harmony QtScript / XML",
        core_capabilities=("Frame-by-frame + Cut-out hybrid", "Deformers", "Node compositing", "Xsheet & camera"),
        manual_handover_boundaries=("License & dongle activation", "Lead animator cleanup review"),
    ),
    ToolSkillPack(
        tool_id="moho",
        display_name="Moho",
        category="anim_2d",
        task_ids=("V2-1814",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="Lua scripting",
        core_capabilities=("Smart/Vitruvian Bones", "FK/IK & Dynamics", "3D Camera", "Lip Sync"),
        manual_handover_boundaries=("Commercial license check", "Mesh deformer visual QA"),
    ),
    ToolSkillPack(
        tool_id="tvpaint",
        display_name="TVPaint",
        category="anim_2d",
        task_ids=("V2-1815",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="George scripts",
        core_capabilities=("Bitmap key animation", "CTG coloring", "Puppet Layers & Warp", "2D Camera & Storyboard"),
        manual_handover_boundaries=("Paid license verification", "Hand-drawn inbetween cleanup"),
    ),
    ToolSkillPack(
        tool_id="krita_csp",
        display_name="Krita / Clip Studio Paint",
        category="painting",
        task_ids=("V2-1817",),
        license_model="freemium",
        requires_paid_approval=True,
        automation_api="Krita Python API / PSD & ORA exchange",
        core_capabilities=("Character & BG painting", "Perspective & color scripts", "Storyboards & roughs", "PSD/ORA roundtrip"),
        manual_handover_boundaries=("Clip Studio Paint lacks reliable public automation API; GUI manual handover required",),
    ),
    ToolSkillPack(
        tool_id="davinci_resolve",
        display_name="DaVinci Resolve",
        category="editing",
        task_ids=("V2-1818", "V2-1823"),
        license_model="freemium",
        requires_paid_approval=True,
        automation_api="DaVinciResolveScript Python API",
        core_capabilities=("Media pool & proxy workflow", "Multi-track editing", "Color management/HDR", "Fairlight & delivery preflight"),
        manual_handover_boundaries=("Studio-only features require paid license verification", "Final color grading signoff"),
    ),
    ToolSkillPack(
        tool_id="fusion",
        display_name="Fusion",
        category="compositing",
        task_ids=("V2-1819",),
        license_model="freemium",
        requires_paid_approval=True,
        automation_api="Python / Lua Fusion scripting",
        core_capabilities=("Node compositing", "Planar/3D tracking", "Roto/Keying", "Particles & macros"),
        manual_handover_boundaries=("Studio GPU/codec features", "Manual edge roto touchup"),
    ),
    ToolSkillPack(
        tool_id="nuke",
        display_name="Nuke",
        category="compositing",
        task_ids=("V2-1820",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="Python / NDK / BlinkScript",
        core_capabilities=("Deep & multi-pass compositing", "3D camera projection", "Tracking & keying", "Shot versioning"),
        manual_handover_boundaries=("Floating/commercial license check", "Third-party OFX plugin licensing"),
    ),
    ToolSkillPack(
        tool_id="natron",
        display_name="Natron",
        category="compositing",
        task_ids=("V2-1821",),
        license_model="open_source",
        requires_paid_approval=False,
        automation_api="NatronRenderer CLI / Python API",
        core_capabilities=("OpenFX node compositing", "Tracking & keying", "Roto", "Batch frame rendering"),
        manual_handover_boundaries=("OpenFX plugin availability per OS build",),
    ),
    ToolSkillPack(
        tool_id="ae_cavalry",
        display_name="After Effects / Cavalry",
        category="motion_graphics",
        task_ids=("V2-1822",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="ExtendScript / JS expressions / Cavalry API",
        core_capabilities=("Procedural shapes", "Data-driven motion graphics", "Dynamic typography", "Reusable templates"),
        manual_handover_boundaries=("Adobe/Cavalry subscription license check", "Font licensing verification"),
    ),
    ToolSkillPack(
        tool_id="kdenlive",
        display_name="Kdenlive",
        category="editing",
        task_ids=("V2-1823",),
        license_model="open_source",
        requires_paid_approval=False,
        automation_api="MLT XML / melt CLI",
        core_capabilities=("Multi-track editing", "Proxy media", "Subtitles & pacing", "Platform delivery exports"),
        manual_handover_boundaries=("Creative pacing & cut review",),
    ),
    ToolSkillPack(
        tool_id="reaper",
        display_name="REAPER",
        category="audio",
        task_ids=("V2-1824",),
        license_model="commercial",
        requires_paid_approval=True,
        automation_api="ReaScript Python / Lua",
        core_capabilities=("Dialogue/ADR/Foley editing", "Bus routing & automation", "Dynamics/EQ", "Stem exports"),
        manual_handover_boundaries=("License check after evaluation period", "Final listening mix approval"),
    ),
    ToolSkillPack(
        tool_id="ardour_audacity",
        display_name="Ardour / Audacity",
        category="audio",
        task_ids=("V2-1825",),
        license_model="open_source",
        requires_paid_approval=False,
        automation_api="Audacity mod-script-pipe / Ardour Lua",
        core_capabilities=("Audio restoration", "Dialogue cleanup & denoising", "Loudness normalization", "Master validation"),
        manual_handover_boundaries=("Subjective vocal clarity & noise-floor signoff",),
    ),
)


def list_skill_packs(
    category: str | None = None,
    *,
    only_open_source: bool = False,
) -> Tuple[ToolSkillPack, ...]:
    """Filter registered tool skill packs by category or open-source licensing."""
    result: List[ToolSkillPack] = []
    for pack in DEFAULT_TOOL_SKILL_PACKS:
        if category and pack.category != category.strip().lower():
            continue
        if only_open_source and pack.license_model != "open_source":
            continue
        result.append(pack)
    return tuple(result)


def resolve_tool_access(
    tool_id: str,
    *,
    installed: bool,
    paid_approved: bool = False,
    benchmark_verified: bool = False,
) -> Dict[str, object]:
    """Enforce licensing, approval, and evidence-gated skill ceilings for a pack."""
    lookup = {p.tool_id: p for p in DEFAULT_TOOL_SKILL_PACKS}
    key = tool_id.strip().lower()
    if key not in lookup:
        raise ValueError(f"Unknown tool pack: {tool_id}")
    pack = lookup[key]

    blocked_reason = ""
    if not installed:
        level, allowed, blocked_reason = "L0", False, "tool_not_installed"
    elif pack.requires_paid_approval and not paid_approved:
        level, allowed, blocked_reason = "L1", False, "paid_license_approval_required"
    elif not benchmark_verified:
        level, allowed = pack.default_skill_ceiling, True
    else:
        level, allowed = "L3", True

    return {
        "tool_id": pack.tool_id,
        "display_name": pack.display_name,
        "allowed": allowed,
        "skill_level": level,
        "blocked_reason": blocked_reason,
        "manual_handover_boundaries": pack.manual_handover_boundaries,
        "ai_video_generation": POLICY_AI_VIDEO,
    }


def build_blender_batch_command(
    blender_exe: str,
    blend_file: str,
    python_script: str,
    *,
    output_dir: str,
    start_frame: int = 1,
    end_frame: int = 24,
) -> List[str]:
    """V2-1812: Build a deterministic headless Blender CLI render command."""
    if start_frame < 1 or end_frame < start_frame:
        raise ValueError("Invalid Blender frame range")
    return [
        blender_exe,
        "--background",
        blend_file,
        "--python",
        python_script,
        "--render-output",
        output_dir,
        "--frame-start",
        str(start_frame),
        "--frame-end",
        str(end_frame),
        "--render-anim",
    ]
