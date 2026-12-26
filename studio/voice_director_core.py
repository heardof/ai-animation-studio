"""Offline Voice Director, casting, DialogueSheet & VoiceBible core (Ch 26.7: V2-1689..V2-1718).

Zero live commercial TTS calls and zero unauthorized voice cloning.
Offline human recordings remain first-class inputs.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from studio.ch22_26_core import VoiceConsentRecord


VOICE_STYLE_TAGS = (
    "calm_authoritative",
    "warm_natural",
    "energetic_passionate",
    "gentle_healing",
    "humorous_lively",
    "mysterious_deep",
    "epic_narrative",
    "children_story",
    "documentary",
    "commercial_ad",
)


@dataclass(frozen=True)
class VoiceCastingOption:
    option_id: str
    role_name: str
    style_tag: str
    language: str
    rate: float
    pitch: float
    rationale: str
    sample_line: str
    source_mode: str = "offline_recording"  # offline_recording | configured_tts

    def __post_init__(self) -> None:
        if self.style_tag not in VOICE_STYLE_TAGS:
            raise ValueError(f"Unsupported voice style tag: {self.style_tag}")


def generate_audition_plan(
    role_name: str,
    sample_line: str,
    *,
    language: str = "zh-CN",
) -> list[VoiceCastingOption]:
    """Return at least 3 distinct audition options before batch voice production (V2-1695)."""
    return [
        VoiceCastingOption(
            option_id=f"{role_name}_opt_a",
            role_name=role_name,
            style_tag="calm_authoritative",
            language=language,
            rate=0.95,
            pitch=-1.0,
            rationale="Clear, trustworthy tone suited for opening hooks and key facts.",
            sample_line=sample_line,
        ),
        VoiceCastingOption(
            option_id=f"{role_name}_opt_b",
            role_name=role_name,
            style_tag="warm_natural",
            language=language,
            rate=1.0,
            pitch=0.0,
            rationale="Conversational delivery suited for relatable storytelling.",
            sample_line=sample_line,
        ),
        VoiceCastingOption(
            option_id=f"{role_name}_opt_c",
            role_name=role_name,
            style_tag="energetic_passionate",
            language=language,
            rate=1.1,
            pitch=1.0,
            rationale="High-energy pacing suited for climax and call-to-action beats.",
            sample_line=sample_line,
        ),
    ]


@dataclass(frozen=True)
class DialogueLine:
    line_id: str
    shot_id: str
    character_id: str
    text: str
    emotion: str
    target_duration_sec: float
    start_time_sec: float
    language: str = "zh-CN"
    performance_notes: str = ""
    pronunciation_overrides: dict[str, str] = field(default_factory=dict)


@dataclass
class VoiceBibleEntry:
    character_id: str
    voice_id: str
    style_tag: str
    language: str
    rate_range: tuple[float, float]
    consent: VoiceConsentRecord
    provenance_hash: str

    def validate(self) -> None:
        self.consent.validate_for_production()
        if not self.provenance_hash:
            raise ValueError(f"VoiceBible entry '{self.character_id}' requires provenance_hash.")


def check_voice_consistency(
    voice_bible: dict[str, VoiceBibleEntry],
    lines: list[DialogueLine],
    *,
    assigned_voices: dict[str, str],
) -> dict[str, Any]:
    """Check cross-shot voice identity consistency against VoiceBible (V2-1696, V2-1710)."""
    issues: list[dict[str, str]] = []
    for line in lines:
        entry = voice_bible.get(line.character_id)
        if not entry:
            issues.append(
                {
                    "line_id": line.line_id,
                    "shot_id": line.shot_id,
                    "character_id": line.character_id,
                    "issue": "MISSING_VOICE_BIBLE_ENTRY",
                }
            )
            continue
        actual_voice = assigned_voices.get(line.line_id, entry.voice_id)
        if actual_voice != entry.voice_id:
            issues.append(
                {
                    "line_id": line.line_id,
                    "shot_id": line.shot_id,
                    "character_id": line.character_id,
                    "issue": f"VOICE_ID_DRIFT: expected {entry.voice_id}, got {actual_voice}",
                }
            )
    return {"consistent": len(issues) == 0, "checked_lines": len(lines), "issues": issues}
