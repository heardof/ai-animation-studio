import json
import pytest

from studio.config import load_config
from studio.core import Studio
from studio.providers import ProviderError, build_image_provider, build_provider, build_video_provider
from studio.task_engine import ProductionTaskEngine
from studio.video_policy import PolicyViolationError, assert_ai_video_prohibited, validate_studio_policy


@pytest.mark.parametrize("token", [
    "text_to_video",
    "image-to-video",
    "video_to_video",
    "video_generation",
    "ai_video",
    "sora-2",
    "runway-gen-3",
    "kling",
    "veo",
])
def test_prohibited_video_tokens_are_rejected(token):
    with pytest.raises(PolicyViolationError):
        assert_ai_video_prohibited(token, "test")


@pytest.mark.parametrize("allowed", [
    "static_image",
    "inbetween_frame",
    "frame_sequence",
    "blender_render",
    "krita_export",
    "ffmpeg_mux",
    "video_encoding",
    "render_shot",
    "VOICE_PRODUCTION",
])
def test_traditional_and_static_workflows_are_allowed(allowed):
    assert_ai_video_prohibited(allowed, "test")


def test_providers_reject_ai_video():
    with pytest.raises(ProviderError, match="prohibited"):
        build_video_provider({})
    with pytest.raises(ProviderError, match="prohibited"):
        build_provider({"llm": {"provider": "openai-compatible", "base_url": "https://x.test", "model": "sora-1"}})
    with pytest.raises(ProviderError, match="prohibited"):
        build_image_provider({"image_generation": {"provider": "runway", "base_url": "https://x.test", "model": "gen-3"}})


def test_config_rejects_video_policy_override(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"policy": {"ai_video_generation": "ENABLED"}}), encoding="utf-8")
    with pytest.raises(PolicyViolationError):
        load_config(tmp_path)

    assert validate_studio_policy({"policy": {"ai_video_generation": "PROHIBITED"}})["status"] == "COMPLIANT"

    (tmp_path / "config.json").write_text(json.dumps({"video_generation": {"provider": "veo"}}), encoding="utf-8")
    with pytest.raises(PolicyViolationError):
        load_config(tmp_path)


def test_task_engine_rejects_ai_video_task_type(tmp_path):
    studio = Studio(tmp_path)
    project = studio.create_project("Policy check")
    engine = ProductionTaskEngine(studio)
    with pytest.raises(PolicyViolationError):
        engine.create(project["id"], "Bad task", task_type="TEXT_TO_VIDEO")
    ok = engine.create(project["id"], "Good task", task_type="FFMPEG_MUX", objective="Do not use AI video")
    assert ok["task_type"] == "FFMPEG_MUX"
