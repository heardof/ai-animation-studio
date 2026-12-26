"""Unit tests for studio.threejs_frame_adapter (Chapter 29 V2-1788..V2-1792)."""

from __future__ import annotations

import unittest

from studio.threejs_frame_adapter import (
    POLICY_AI_VIDEO,
    ThreeJsProjectManifest,
    ThreeJsShaderSpec,
    ThreeJsShotSpec,
    build_frame_sampling_plan,
    verify_benchmark_reproducibility,
)


class ThreeJsFrameAdapterTests(unittest.TestCase):
    def _sample_manifest(self) -> ThreeJsProjectManifest:
        return ThreeJsProjectManifest(
            project_id="bench_lobby_01",
            three_version="0.172.0",
            backend="webgpu",
            width=1920,
            height=1080,
            fps=24.0,
            color_space="linear-srgb",
            shots=(
                ThreeJsShotSpec("sh01", 0, 2, 35.0, (0.0, 2.0, 8.0), (0.0, 1.2, 0.0), uses_skeletal_anim=True),
                ThreeJsShotSpec("sh02", 3, 4, 50.0, (2.0, 1.8, 5.0), (0.0, 1.2, 0.0)),
                ThreeJsShotSpec("sh03", 5, 6, 85.0, (-1.0, 1.6, 3.0), (0.0, 1.4, 0.0)),
            ),
            shaders=(ThreeJsShaderSpec("glass_tint", "wgsl", "webgpu", "fs_main"),),
            assets_gltf=("assets/lobby.glb", "assets/commuter_rig.glb"),
        )

    def test_wgsl_requires_webgpu(self) -> None:
        with self.assertRaises(ValueError):
            ThreeJsShaderSpec("bad_shader", "wgsl", "webgl2", "main")

    def test_deterministic_sampling_plan(self) -> None:
        manifest = self._sample_manifest()
        plan = build_frame_sampling_plan(manifest)
        self.assertEqual(len(plan), 7)
        self.assertEqual(plan[0]["render_call"], "renderFrame(0)")
        self.assertEqual(plan[0]["abs_time_s"], 0.0)
        self.assertEqual(plan[1]["abs_time_s"], round(1 / 24.0, 6))

    def test_reproducibility_benchmark(self) -> None:
        manifest = self._sample_manifest()
        hashes = {"sh01_00000": "aaa", "sh01_00001": "bbb"}
        ok = verify_benchmark_reproducibility(manifest, hashes, dict(hashes))
        self.assertTrue(ok["passed"])
        self.assertEqual(ok["ai_video_generation"], POLICY_AI_VIDEO)

        bad = verify_benchmark_reproducibility(manifest, hashes, {"sh01_00000": "aaa", "sh01_00001": "zzz"})
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["mismatched_frames"], ("sh01_00001",))


if __name__ == "__main__":
    unittest.main()
