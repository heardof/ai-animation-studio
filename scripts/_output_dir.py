"""Shared output directory resolver (defaults to D:\\ai-animation-studio-output when D:\\ exists)."""
from __future__ import annotations

import os
from pathlib import Path

DEFAULT_D_OUTPUT = Path(r"D:\ai-animation-studio-output")
REPO_ROOT = Path(__file__).resolve().parents[1]


def get_output_root() -> Path:
    env_dir = os.environ.get("AI_ANIMATION_OUTPUT_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    if Path("D:\\").exists():
        return DEFAULT_D_OUTPUT
    return REPO_ROOT / "output"
