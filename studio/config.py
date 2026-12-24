from __future__ import annotations
import json
from pathlib import Path
from .video_policy import validate_studio_policy

DEFAULT_CONFIG = {
    "studio_name": "AI Animation Studio",
    "database": "data/studio.sqlite3",
    "projects_dir": "projects",
    "logs_dir": "logs",
    "tool_detection_timeout_seconds": 5,
    "policy": {"ai_video_generation": "PROHIBITED"},
    "llm": {"provider": "none", "base_url": "", "model": "", "api_key_env": "OPENAI_API_KEY", "timeout_seconds": 90, "max_retries": 0, "retry_backoff_seconds": 0.5},
    "image_generation": {"provider": "none", "base_url": "", "model": "", "api_key_env": "OPENAI_API_KEY", "timeout_seconds": 180, "image_field_name": "image[]", "allowed_download_hosts": [], "max_shot_references": 4},
    "default_canvas": {"width": 1920, "height": 1080, "fps": 24},
    "quality_weights": {
        "drawing_detail": 15, "character_consistency": 15,
        "motion_smoothness": 15, "perspective_space": 10,
        "cinematography": 10, "lighting_color": 10,
        "story_emotion": 10, "scene_detail": 5,
        "audio_sync": 5, "technical_integrity": 5
    }
}

def load_config(root: Path) -> dict:
    path = root / "config.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
    data = json.loads(path.read_text(encoding="utf-8"))
    merged = dict(DEFAULT_CONFIG)
    merged.update(data)
    validate_studio_policy(merged)
    return merged
