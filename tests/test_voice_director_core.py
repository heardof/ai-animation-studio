import unittest

from studio.ch22_26_core import VoiceConsentRecord
from studio.voice_director_core import (
    DialogueLine,
    VoiceBibleEntry,
    check_voice_consistency,
    generate_audition_plan,
)


class TestVoiceDirectorCore(unittest.TestCase):
    def test_audition_plan_returns_three_distinct_options(self) -> None:
        opts = generate_audition_plan("narrator", "欢迎来到 AI 动画工作室。")
        self.assertGreaterEqual(len(opts), 3)
        styles = {o.style_tag for o in opts}
        self.assertEqual(len(styles), 3)

    def test_voice_bible_and_consistency_check(self) -> None:
        consent = VoiceConsentRecord("voice_hero", "Actor A", True, False, True, "contract-01")
        entry = VoiceBibleEntry(
            character_id="hero",
            voice_id="voice_hero",
            style_tag="warm_natural",
            language="zh-CN",
            rate_range=(0.9, 1.1),
            consent=consent,
            provenance_hash="sha256:deadbeef",
        )
        entry.validate()

        lines = [
            DialogueLine("l1", "s1", "hero", "出发！", "determined", 1.2, 0.0),
            DialogueLine("l2", "s2", "hero", "我们到了。", "relieved", 1.5, 2.0),
        ]
        ok = check_voice_consistency({"hero": entry}, lines, assigned_voices={"l1": "voice_hero", "l2": "voice_hero"})
        self.assertTrue(ok["consistent"])

        drift = check_voice_consistency({"hero": entry}, lines, assigned_voices={"l1": "voice_hero", "l2": "voice_other"})
        self.assertFalse(drift["consistent"])
        self.assertIn("VOICE_ID_DRIFT", drift["issues"][0]["issue"])


if __name__ == "__main__":
    unittest.main()
