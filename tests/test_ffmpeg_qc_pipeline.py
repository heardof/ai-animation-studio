"""Unit tests for studio.ffmpeg_qc_pipeline (Chapter 29 V2-1826)."""

from __future__ import annotations

import unittest

from studio.ffmpeg_qc_pipeline import (
    POLICY_AI_VIDEO,
    build_audio_filtergraph,
    build_video_filtergraph,
    check_av_sync,
    generate_delivery_qc_report,
    select_video_encoder,
    validate_color_and_timebase,
)


class FfmpegQcPipelineTests(unittest.TestCase):
    def test_encoder_fallback_and_crf_gating(self) -> None:
        primary = select_video_encoder(["libx264", "libopenh264"])
        self.assertEqual(primary.codec, "libx264")
        self.assertTrue(primary.uses_crf)
        self.assertEqual(primary.quality_args, ("-crf", "18"))
        self.assertFalse(primary.fallback_used)

        fallback = select_video_encoder(["libopenh264", "h264_mf", "mpeg4"], bitrate="6M")
        self.assertEqual(fallback.codec, "libopenh264")
        self.assertFalse(fallback.uses_crf)
        self.assertEqual(fallback.quality_args, ("-b:v", "6M"))
        self.assertTrue(fallback.fallback_used)

        with self.assertRaises(RuntimeError):
            select_video_encoder(["unknown_codec"])

    def test_filtergraphs_and_policy_guard(self) -> None:
        vf = build_video_filtergraph(width=1280, height=720, fps=24.0)
        self.assertIn("scale=1280:720:force_original_aspect_ratio=decrease", vf)
        self.assertIn("fps=24", vf)
        self.assertIn("format=yuv420p", vf)

        with self.assertRaises(ValueError):
            build_video_filtergraph(extra_filters=["text_to_video=1"])

        af_single = build_audio_filtergraph(track_count=1)
        self.assertIn("loudnorm=", af_single)
        af_multi = build_audio_filtergraph(track_count=3)
        self.assertIn("amix=inputs=3:normalize=0", af_multi)

    def test_sync_color_and_delivery_qc(self) -> None:
        sync_ok = check_av_sync(5.0, 5.02, fps=24.0)
        self.assertTrue(sync_ok["in_sync"])
        sync_bad = check_av_sync(5.0, 5.3, fps=24.0)
        self.assertFalse(sync_bad["in_sync"])

        color_ok = validate_color_and_timebase(
            {
                "pix_fmt": "yuv420p",
                "color_space": "bt709",
                "time_base": "1/12288",
                "avg_frame_rate": "24/1",
            }
        )
        self.assertTrue(color_ok["passed"])

        report = generate_delivery_qc_report(
            {
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 1920,
                        "height": 1080,
                        "pix_fmt": "yuv420p",
                        "color_space": "bt709",
                        "time_base": "1/12288",
                        "avg_frame_rate": "24/1",
                        "duration": "5.0",
                    },
                    {
                        "codec_type": "audio",
                        "codec_name": "aac",
                        "duration": "5.01",
                    },
                ]
            }
        )
        self.assertTrue(report["passed"])
        self.assertEqual(report["ai_video_generation"], POLICY_AI_VIDEO)

        bad_report = generate_delivery_qc_report(
            {
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 640,
                        "height": 360,
                        "pix_fmt": "yuv444p",
                        "color_space": "bt601",
                        "time_base": "0/0",
                        "avg_frame_rate": "30/1",
                        "duration": "5.0",
                    }
                ]
            }
        )
        self.assertFalse(bad_report["passed"])
        self.assertIn("missing_audio_stream", bad_report["issues"])
        self.assertIn("resolution_mismatch:640x360!=1920x1080", bad_report["issues"])


if __name__ == "__main__":
    unittest.main()
