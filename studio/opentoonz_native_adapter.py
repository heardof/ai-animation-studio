"""V2.0.0 Chapter 29 OpenToonz native Level/Xsheet/scene adapter (V2-1816).

Capabilities (stdlib-only, cross-platform Windows/Linux):
- Probe installed OpenToonz GUI & headless `tcomposer` binaries.
- Build and validate native OpenToonz `.tnz` XML scene documents (camera,
  frame rate, resolution, Xsheet columns, Level references, pegbars).
- Save, reopen, and round-trip verify `.tnz` XML structure & exposure sheet.
- Build deterministic batch render command lines using `tcomposer`.
- Hard policy: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

DEFAULT_WINDOWS_DIRS: Tuple[str, ...] = (
    r"D:\360\OpenToonz",
    r"C:\Program Files\OpenToonz",
)


def probe_opentoonz_install(
    search_dirs: Sequence[str] = DEFAULT_WINDOWS_DIRS,
) -> Dict[str, object]:
    """Locate OpenToonz.exe / tcomposer.exe on disk without assuming installation."""
    found_gui: Optional[str] = None
    found_composer: Optional[str] = None
    for base in search_dirs:
        root = Path(base)
        if not root.exists():
            continue
        for exe_name in ("OpenToonz.exe", "opentoonz"):
            cand = root / exe_name
            if cand.is_file() and found_gui is None:
                found_gui = str(cand)
        for comp_name in ("tcomposer.exe", "tcomposer"):
            cand = root / comp_name
            if cand.is_file() and found_composer is None:
                found_composer = str(cand)
        if found_gui is None or found_composer is None:
            for dirpath, _, filenames in os.walk(root):
                lower_map = {f.lower(): f for f in filenames}
                if found_gui is None and "opentoonz.exe" in lower_map:
                    found_gui = str(Path(dirpath) / lower_map["opentoonz.exe"])
                if found_composer is None and "tcomposer.exe" in lower_map:
                    found_composer = str(Path(dirpath) / lower_map["tcomposer.exe"])
                if found_gui and found_composer:
                    break
    return {
        "installed": bool(found_gui),
        "gui_executable": found_gui,
        "tcomposer_executable": found_composer,
        "ai_video_generation": POLICY_AI_VIDEO,
    }


@dataclass(frozen=True)
class OpenToonzLevel:
    name: str
    level_type: str  # tlv | pli | raster
    path: str
    frame_count: int

    def __post_init__(self) -> None:
        if self.level_type not in ("tlv", "pli", "raster"):
            raise ValueError(f"Unsupported OpenToonz level type: {self.level_type}")
        if self.frame_count <= 0:
            raise ValueError("frame_count must be positive")


@dataclass(frozen=True)
class OpenToonzXsheetCell:
    frame_number: int  # 1-based
    level_name: str
    level_frame: int  # 1-based


@dataclass(frozen=True)
class OpenToonzSceneSpec:
    scene_name: str
    width: int = 1920
    height: int = 1080
    fps: float = 24.0
    levels: Tuple[OpenToonzLevel, ...] = ()
    xsheet_columns: Dict[str, Tuple[OpenToonzXsheetCell, ...]] = None  # type: ignore[assignment]
    ai_video_generation: str = POLICY_AI_VIDEO

    def __post_init__(self) -> None:
        if self.ai_video_generation != POLICY_AI_VIDEO:
            raise ValueError(f"ai_video_generation must remain {POLICY_AI_VIDEO}")
        if self.width <= 0 or self.height <= 0 or self.fps <= 0:
            raise ValueError("width, height, and fps must be positive")
        if self.xsheet_columns is None:
            object.__setattr__(self, "xsheet_columns", {})


def build_tnz_xml(spec: OpenToonzSceneSpec) -> str:
    """Serialize an OpenToonzSceneSpec into a native-style `.tnz` XML string."""
    root = ET.Element("tnz", attrib={"framecount": str(_max_frame(spec)), "version": "71.1"})
    props = ET.SubElement(root, "properties")
    cameras = ET.SubElement(props, "cameras")
    cam = ET.SubElement(cameras, "camera")
    ET.SubElement(cam, "cameraRes").text = f"{spec.width} {spec.height}"
    ET.SubElement(cam, "fps").text = f"{spec.fps:g}"
    ET.SubElement(props, "aiVideoPolicy").text = POLICY_AI_VIDEO

    level_set = ET.SubElement(root, "levelSet")
    levels_el = ET.SubElement(level_set, "levels")
    for lvl in spec.levels:
        ET.SubElement(
            levels_el,
            "level",
            attrib={
                "name": lvl.name,
                "type": lvl.level_type,
                "path": lvl.path,
                "frames": str(lvl.frame_count),
            },
        )

    xsheet = ET.SubElement(root, "xsheet")
    columns_el = ET.SubElement(xsheet, "columns")
    for col_name, cells in spec.xsheet_columns.items():
        col_el = ET.SubElement(columns_el, "levelColumn", attrib={"name": col_name})
        cells_el = ET.SubElement(col_el, "cells")
        for cell in cells:
            ET.SubElement(
                cells_el,
                "cell",
                attrib={
                    "frame": str(cell.frame_number),
                    "level": cell.level_name,
                    "levelFrame": str(cell.level_frame),
                },
            )
    return ET.tostring(root, encoding="unicode")


def _max_frame(spec: OpenToonzSceneSpec) -> int:
    max_f = 1
    for cells in spec.xsheet_columns.values():
        for c in cells:
            if c.frame_number > max_f:
                max_f = c.frame_number
    return max_f


def save_and_reopen_tnz(spec: OpenToonzSceneSpec, target_path: Path) -> Dict[str, object]:
    """Write `.tnz` to disk, reopen/parse it, and verify structural round-trip integrity."""
    xml_text = build_tnz_xml(spec)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(xml_text, encoding="utf-8")

    parsed = ET.fromstring(target_path.read_text(encoding="utf-8"))
    parsed_levels = [el.attrib.get("name") for el in parsed.findall("./levelSet/levels/level")]
    parsed_cols = [el.attrib.get("name") for el in parsed.findall("./xsheet/columns/levelColumn")]
    policy_val = parsed.findtext("./properties/aiVideoPolicy")
    res_text = parsed.findtext("./properties/cameras/camera/cameraRes")

    ok = (
        policy_val == POLICY_AI_VIDEO
        and res_text == f"{spec.width} {spec.height}"
        and set(parsed_levels) == {lvl.name for lvl in spec.levels}
        and set(parsed_cols) == set(spec.xsheet_columns.keys())
    )
    return {
        "round_trip_ok": ok,
        "path": str(target_path),
        "level_count": len(parsed_levels),
        "column_count": len(parsed_cols),
        "frame_count": int(parsed.attrib.get("framecount", "0")),
        "ai_video_generation": policy_val,
    }


def build_tcomposer_command(
    tcomposer_exe: str,
    scene_path: str,
    output_path: str,
    *,
    start_frame: int = 1,
    end_frame: int = 24,
    step: int = 1,
) -> List[str]:
    """Build a deterministic headless OpenToonz `tcomposer` render command."""
    if start_frame < 1 or end_frame < start_frame or step < 1:
        raise ValueError("Invalid frame range or step for tcomposer")
    return [
        tcomposer_exe,
        scene_path,
        "-o",
        output_path,
        "-range",
        str(start_frame),
        str(end_frame),
        "-step",
        str(step),
    ]
