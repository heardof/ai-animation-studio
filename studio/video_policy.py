"""Hard policy guard prohibiting AI video-generation capabilities (V2-1648 / V2-1649).

Static image generation/editing, frame-by-frame drawing, in-between frames,
2D/3D DCC animation rendering, and traditional FFmpeg compositing remain allowed.
"""
from __future__ import annotations

import re

PROHIBITED_VIDEO_TOKENS = (
    "text_to_video",
    "text-to-video",
    "t2v",
    "image_to_video",
    "image-to-video",
    "i2v",
    "video_to_video",
    "video-to-video",
    "v2v",
    "video_generation",
    "video-generation",
    "video_extension",
    "video-extension",
    "video_continuation",
    "video-continuation",
    "ai_video",
    "ai-video",
    "sora",
    "runway",
    "gen-2",
    "gen-3",
    "gen-4",
    "kling",
    "pika",
    "veo",
    "luma-dream",
    "dream-machine",
    "minimax-video",
    "hailuo",
    "wan-video",
    "hunyuan-video",
    "cogvideo",
    "mochi-video",
)

PROHIBITED_CONFIG_KEYS = {
    "video_generation",
    "video_provider",
    "ai_video",
    "text_to_video",
    "image_to_video",
    "video_to_video",
}

_TOKEN_RE = re.compile(
    r"(?<![a-z0-9])(" + "|".join(re.escape(t) for t in PROHIBITED_VIDEO_TOKENS) + r")(?![a-z0-9])",
    re.IGNORECASE,
)


class PolicyViolationError(PermissionError):
    """Raised whenever a prohibited AI video-generation capability is requested."""


def find_prohibited_video_token(value) -> str | None:
    """Return the matched prohibited AI video token in a string/nested structure, or None."""
    if value is None:
        return None
    if isinstance(value, str):
        match = _TOKEN_RE.search(value)
        return match.group(1) if match else None
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str) and k.strip().lower() in PROHIBITED_CONFIG_KEYS:
                if v not in (None, False, "", "none", "disabled", "prohibited"):
                    return k
            found = find_prohibited_video_token(v)
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for item in value:
            found = find_prohibited_video_token(item)
            if found:
                return found
    return None


def assert_ai_video_prohibited(value, context: str = "request") -> None:
    """Raise PolicyViolationError if ``value`` attempts to invoke or configure AI video generation."""
    token = find_prohibited_video_token(value)
    if token:
        raise PolicyViolationError(
            f"AI video generation is prohibited by project policy ({context} matched '{token}'). "
            "Use static images, frame-by-frame/DCC animation, and traditional FFmpeg compositing instead."
        )


def validate_studio_policy(config: dict) -> dict:
    """Validate Studio config contains no enabled AI video-generation provider or key."""
    policy = config.get("policy")
    if isinstance(policy, dict):
        flag = str(policy.get("ai_video_generation", "PROHIBITED")).strip().upper()
        if flag != "PROHIBITED":
            raise PolicyViolationError(
                f"policy.ai_video_generation must be 'PROHIBITED', got '{flag}'"
            )
    for key in PROHIBITED_CONFIG_KEYS:
        if key in config and config[key] not in (None, False, "", "none", "disabled", "prohibited"):
            raise PolicyViolationError(
                f"Prohibited AI video configuration key is set: '{key}'"
            )
    for section in ("llm", "image_generation"):
        sub = config.get(section)
        if isinstance(sub, dict):
            assert_ai_video_prohibited(sub.get("provider"), f"{section}.provider")
            assert_ai_video_prohibited(sub.get("model"), f"{section}.model")
    return {"ai_video_generation": "PROHIBITED", "status": "COMPLIANT"}
