"""V2.0.0 Chapter 29 FFmpeg/ffprobe filtergraph, color/timebase, sync & QC pipeline.

Covers V2-1826 (offline core, stdlib-only):
- Safe FFmpeg filtergraph builder (scale, fps, pad, lut/colorspace, loudnorm, amix).
- Encoder capability & fallback selector (libx264 -> libopenh264 -> h264_mf -> mpeg4).
- Color metadata & timebase consistency validator.
- Multi-track A/V sync drift & duration tolerance checker.
- Structured ffprobe JSON parser & automated delivery QC report.
- Hard policy enforcement: ai_video_generation = "PROHIBITED".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple


POLICY_AI_VIDEO = "PROHIBITED"

FALLBACK_H264_ENCODERS: Tuple[str, ...] = (
    "libx264",
    "libopenh264",
    "h264_mf",
    "mpeg4",
)

CRF_SUPPORTED_ENCODERS = frozenset({"libx264", "libx265", "libvpx-vp9"})

PROHIBITED_TERMS = ("text_to_video", "image_to_video", "video_to_video", "sora", "runway", "kling", "veo")


def _check_policy(text: str) -> None:
    lowered = text.lower()
    for term in PROHIBITED_TERMS:
        if term in lowered:
            raise ValueError(f"AI video generation is {POLICY_AI_VIDEO}; forbidden term: {term}")


@dataclass(frozen=True)
class EncoderSelection:
    codec: str
    uses_crf: bool
    quality_args: Tuple[str, ...]
    fallback_used: bool
    reason: str


def select_video_encoder(
    available_encoders: Sequence[str],
    preferred_order: Sequence[str] = FALLBACK_H264_ENCODERS,
    *,
    crf: int = 18,
    bitrate: str = "8M",
) -> EncoderSelection:
    """Select the first available encoder and emit safe rate-control args."""
    avail = {e.strip().lower() for e in available_encoders if e.strip()}
    for idx, candidate in enumerate(preferred_order):
        key = candidate.strip().lower()
        if key in avail:
            if key in CRF_SUPPORTED_ENCODERS:
                return EncoderSelection(
                    codec=key,
                    uses_crf=True,
                    quality_args=("-crf", str(crf)),
                    fallback_used=(idx > 0),
                    reason=(
                        f"Selected preferred encoder '{key}'."
                        if idx == 0
                        else f"Primary encoder unavailable; fell back to '{key}'."
                    ),
                )
            return EncoderSelection(
                codec=key,
                uses_crf=False,
                quality_args=("-b:v", bitrate),
                fallback_used=(idx > 0),
                reason=f"Selected '{key}' with bitrate mode (no -crf flag).",
            )
    raise RuntimeError(
        f"No supported encoder found among {list(preferred_order)}; available={sorted(avail)}"
    )


def build_video_filtergraph(
    *,
    width: int = 1920,
    height: int = 1080,
    fps: float = 24.0,
    pixel_format: str = "yuv420p",
    letterbox: bool = True,
    color_range: str = "tv",
    extra_filters: Sequence[str] = (),
) -> str:
    """Build a deterministic FFmpeg -vf filtergraph string."""
    if width <= 0 or height <= 0 or fps <= 0:
        raise ValueError("width, height, and fps must be positive")
    filters: List[str] = []
    if letterbox:
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease")
        filters.append(f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black")
    else:
        filters.append(f"scale={width}:{height}")
    filters.append(f"fps={fps:g}")
    if color_range in ("tv", "pc"):
        filters.append(f"scale=in_range=auto:out_range={color_range}")
    for flt in extra_filters:
        _check_policy(flt)
        if flt.strip():
            filters.append(flt.strip())
    filters.append(f"format={pixel_format}")
    return ",".join(filters)


def build_audio_filtergraph(
    *,
    track_count: int = 1,
    target_sample_rate: int = 48000,
    loudnorm: bool = True,
    target_lufs: float = -16.0,
    true_peak_db: float = -1.5,
) -> str:
    """Build a deterministic multi-track audio mix + loudness filtergraph."""
    if track_count < 1:
        raise ValueError("track_count must be >= 1")
    parts: List[str] = []
    if track_count == 1:
        chain = [f"aresample={target_sample_rate}"]
        if loudnorm:
            chain.append(f"loudnorm=I={target_lufs}:TP={true_peak_db}:LRA=11")
        return ",".join(chain)

    labels = "".join(f"[{i}:a]" for i in range(track_count))
    parts.append(f"{labels}amix=inputs={track_count}:normalize=0[a_mix]")
    post = [f"aresample={target_sample_rate}"]
    if loudnorm:
        post.append(f"loudnorm=I={target_lufs}:TP={true_peak_db}:LRA=11")
    parts.append(f"[a_mix]{','.join(post)}[a_out]")
    return ";".join(parts)


def check_av_sync(
    video_duration_s: float,
    audio_duration_s: float,
    *,
    fps: float = 24.0,
    max_drift_frames: float = 1.5,
) -> Dict[str, object]:
    """Validate A/V duration alignment within frame-based tolerance."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    drift_s = round(abs(video_duration_s - audio_duration_s), 6)
    drift_frames = round(drift_s * fps, 3)
    tolerance_s = round(max_drift_frames / fps, 6)
    return {
        "in_sync": drift_frames <= max_drift_frames,
        "video_duration_s": video_duration_s,
        "audio_duration_s": audio_duration_s,
        "drift_seconds": drift_s,
        "drift_frames": drift_frames,
        "tolerance_seconds": tolerance_s,
        "max_drift_frames": max_drift_frames,
    }


def validate_color_and_timebase(
    probe_stream: Dict[str, object],
    *,
    expected_color_space: str = "bt709",
    expected_pix_fmt: str = "yuv420p",
    expected_fps: float = 24.0,
    fps_tolerance: float = 0.05,
) -> Dict[str, object]:
    """Validate color metadata, pixel format, frame rate, and timebase from ffprobe data."""
    issues: List[str] = []
    pix_fmt = str(probe_stream.get("pix_fmt", "")).lower()
    color_space = str(probe_stream.get("color_space", "")).lower()
    time_base = str(probe_stream.get("time_base", ""))
    rate_raw = str(probe_stream.get("avg_frame_rate") or probe_stream.get("r_frame_rate") or "0/1")

    fps_val = 0.0
    if "/" in rate_raw:
        num_s, den_s = rate_raw.split("/", 1)
        try:
            den = float(den_s)
            fps_val = float(num_s) / den if den else 0.0
        except ValueError:
            fps_val = 0.0
    else:
        try:
            fps_val = float(rate_raw)
        except ValueError:
            fps_val = 0.0

    if pix_fmt and pix_fmt != expected_pix_fmt.lower():
        issues.append(f"pix_fmt_mismatch:{pix_fmt}!={expected_pix_fmt}")
    if color_space and color_space != expected_color_space.lower():
        issues.append(f"color_space_mismatch:{color_space}!={expected_color_space}")
    if not time_base or time_base == "0/0":
        issues.append("missing_or_invalid_time_base")
    if abs(fps_val - expected_fps) > fps_tolerance:
        issues.append(f"fps_mismatch:{fps_val:.3f}!={expected_fps:.3f}")

    return {
        "passed": len(issues) == 0,
        "pix_fmt": pix_fmt,
        "color_space": color_space,
        "time_base": time_base,
        "measured_fps": round(fps_val, 3),
        "issues": tuple(issues),
    }


def generate_delivery_qc_report(
    ffprobe_payload: Dict[str, object],
    *,
    expected_width: int = 1920,
    expected_height: int = 1080,
    expected_fps: float = 24.0,
    expected_color_space: str = "bt709",
    require_audio: bool = True,
) -> Dict[str, object]:
    """Produce a complete offline QC report from parsed ffprobe JSON."""
    streams = ffprobe_payload.get("streams", [])
    if not isinstance(streams, list):
        raise ValueError("ffprobe_payload['streams'] must be a list")

    video_stream: Optional[Dict[str, object]] = None
    audio_stream: Optional[Dict[str, object]] = None
    for st in streams:
        if not isinstance(st, dict):
            continue
        if st.get("codec_type") == "video" and video_stream is None:
            video_stream = st
        elif st.get("codec_type") == "audio" and audio_stream is None:
            audio_stream = st

    issues: List[str] = []
    if video_stream is None:
        issues.append("missing_video_stream")
        return {
            "passed": False,
            "ai_video_generation": POLICY_AI_VIDEO,
            "issues": tuple(issues),
        }

    w = int(video_stream.get("width", 0) or 0)
    h = int(video_stream.get("height", 0) or 0)
    if w != expected_width or h != expected_height:
        issues.append(f"resolution_mismatch:{w}x{h}!={expected_width}x{expected_height}")

    color_check = validate_color_and_timebase(
        video_stream,
        expected_color_space=expected_color_space,
        expected_fps=expected_fps,
    )
    if not color_check["passed"]:
        issues.extend(color_check["issues"])  # type: ignore[arg-type]

    sync_report: Optional[Dict[str, object]] = None
    if require_audio and audio_stream is None:
        issues.append("missing_audio_stream")
    elif audio_stream is not None:
        vdur = float(video_stream.get("duration", 0.0) or 0.0)
        adur = float(audio_stream.get("duration", 0.0) or 0.0)
        if vdur > 0 and adur > 0:
            sync_report = check_av_sync(vdur, adur, fps=expected_fps)
            if not sync_report["in_sync"]:
                issues.append(f"av_sync_drift:{sync_report['drift_frames']}f")

    return {
        "passed": len(issues) == 0,
        "ai_video_generation": POLICY_AI_VIDEO,
        "resolution": f"{w}x{h}",
        "video_codec": str(video_stream.get("codec_name", "")),
        "audio_codec": str(audio_stream.get("codec_name", "")) if audio_stream else None,
        "color_timebase_check": color_check,
        "sync_check": sync_report,
        "issues": tuple(issues),
    }
