"""Unit tests for studio.creative_bible (Chapter 30)."""
from __future__ import annotations

import unittest

from studio.creative_bible import (
    CreativeBibleError,
    aggregate_audience_feedback,
    build_character_bible,
    build_cinematic_bible,
    build_pre_creative_analysis,
    build_reference_research_log,
    build_scene_environment_bible,
    build_sound_bible,
    build_story_world_bible,
    build_visual_bible,
    compare_direction_options,
    detect_similarity_and_template_risk,
    evaluate_stage_quality_gates,
)


class TestCreativeBible(unittest.TestCase):
    def test_pre_creative_and_story_world_bible(self):
        with self.assertRaises(CreativeBibleError):
            build_pre_creative_analysis(
                goal="x", audience="y", emotion_arc="z", cultural_context="c", template_only=True
            )
        pre = build_pre_creative_analysis(
            goal="Show quiet urban empathy",
            audience="Young adults",
            emotion_arc="hurry -> pause -> warmth",
            cultural_context="Morning commuter subway",
            constraints=["90s runtime", "2D+2.5D hybrid"],
        )
        self.assertFalse(pre["template_only"])

        story = build_story_world_bible(
            premise="Two commuters swap umbrellas during a sudden rain",
            theme="Small kindness resets a cold morning",
            metaphor="Blue glass reflections warming into amber",
            conflict="Missing the train vs helping a stranger",
            causal_chain=["Alarm rush", "Drop umbrella", "Share shelter", "Smile parting"],
            emotion_curve=[{"beat": "open", "valence": -0.4}, {"beat": "close", "valence": 0.8}],
            world_rules=["Grounded modern city physics"],
            character_arcs={"lin": "anxious -> open"},
        )
        self.assertEqual(len(story["causal_chain"]), 4)

    def test_character_scene_visual_cinematic_sound_bibles(self):
        cb = build_character_bible(
            [
                {"id": "lin", "name": "Lin", "role": "lead"},
                {"id": "clerk", "name": "Station Clerk", "role": "supporting"},
                {"id": "rush", "name": "Morning Commuters", "role": "ensemble"},
                {"id": "passer", "name": "Passerby", "role": "background"},
            ],
            relationships=[{"from": "lin", "to": "clerk", "relation": "regular_greeting"}],
        )
        self.assertEqual(cb["role_counts"]["lead"], 1)
        self.assertEqual(cb["role_counts"]["ensemble"], 1)

        sb = build_scene_environment_bible([
            {"scene_code": "SC01", "spatial_map_ref": "map_lobby_v1", "scene_logic": "commuter flow", "crowd_activity": "steady walk", "continuity_anchors": ["turnstile_01"]}
        ])
        self.assertEqual(sb["scene_count"], 1)

        vb = build_visual_bible(
            visual_motif="Amber reflection on wet slate",
            color_script=[{"act": 1, "palette": ["#2b3a4a", "#d9822b"]}],
            materials=["wet asphalt", "matte coat"],
            lighting="Overcast diffused blue transitioning to warm awning key",
            composition_rules=["rule of thirds", "leading glass lines"],
            style_technique="Krita ink+color over Blender 2.5D layout",
        )
        self.assertIn("Amber", vb["visual_motif"])

        cin = build_cinematic_bible(
            camera_language="Measured dolly-in on hesitation",
            key_visual_moments=["Umbrella snap open in slow beat"],
            blocking_notes="Keep 180-degree axis along platform edge",
            editing_rhythm="Fast cuts in rush -> long hold in rain",
        )
        self.assertEqual(len(cin["key_visual_moments"]), 1)

        snd = build_sound_bible(
            voice_specs=[{"character": "lin", "tone": "soft breathy"}],
            narration="",
            ambience_layers=["station rain", "distant train brake"],
            foley_cues=["umbrella latch click", "wet footsteps"],
            music_motifs=["felt piano 3-note warm motif"],
        )
        self.assertEqual(len(snd["foley_cues"]), 2)

    def test_references_options_gates_feedback_and_similarity(self):
        with self.assertRaises(CreativeBibleError):
            build_reference_research_log([{"title": "Ref", "source": "web", "license_status": "unknown", "usage": "direct_copy"}])
        log = build_reference_research_log([{"title": "Rain Study", "source": "photo", "license_status": "reference_only", "usage": "inspiration_only"}])
        self.assertEqual(log["reference_count"], 1)

        with self.assertRaises(CreativeBibleError):
            compare_direction_options({"id": "hi"}, {"id": "lo"}, selected_id="lo", selection_rationale="cheaper", cost_only_override=True)
        chosen = compare_direction_options({"id": "hi"}, {"id": "lo"}, selected_id="hi", selection_rationale="stronger motif")
        self.assertFalse(chosen["lowest_cost_default_used"])

        gates = evaluate_stage_quality_gates({
            s: {"passed": True} for s in ("concept", "script", "design", "storyboard_animatic", "animation", "final_render")
        })
        self.assertTrue(gates["passed"])

        fb = aggregate_audience_feedback([
            {"sample_type": "real", "score": 8.0},
            {"sample_type": "simulated", "score": 6.0},
        ])
        self.assertFalse(fb["samples_merged"])
        self.assertEqual(fb["real_average"], 8.0)
        self.assertEqual(fb["simulated_average"], 6.0)

        sim = detect_similarity_and_template_risk("rainy subway morning commuter umbrella", ["rainy subway morning commuter umbrella coat"])
        self.assertTrue(sim["risk_flagged"])
        self.assertFalse(sim["is_legal_conclusion"])


if __name__ == "__main__":
    unittest.main()
