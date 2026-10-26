"""The register: layers, restraint, and the v1 lines that were kept."""
from __future__ import annotations

import unittest

from vera_bishop.branches.affect.personality import Personality
from vera_bishop.root.brogue import BROGUE, LEGACY_TAGS, MOODS, TAGS, Brogue


class TestLayers(unittest.TestCase):
    def test_heritage_switches_the_register_off(self):
        other = Brogue(heritage="Kerry")
        self.assertFalse(other.on())
        self.assertEqual(other.colour("The lamp is lit.", "happy"), "The lamp is lit.")
        self.assertEqual(other.tag("happy"), "")

    def test_every_mood_has_a_register(self):
        for mood in MOODS:
            self.assertIn(mood, TAGS)
            self.assertIsInstance(BROGUE.opener(mood), str)

    def test_v1_lines_survive(self):
        """Nothing she used to say was dropped when the table became layers."""
        for mood, legacy in LEGACY_TAGS.items():
            if not legacy:
                continue
            pool = " ".join(TAGS[mood]).lower()
            core = legacy.lower().rstrip(".").lstrip("— ").strip()
            self.assertIn(core, pool, f"{mood} lost {legacy!r}")

    def test_lexicon_entries_are_glossed_and_mooded(self):
        for name in ("grand", "sound", "banjaxed", "mighty"):
            entry = BROGUE.word(name)
            self.assertIsNotNone(entry, name)
            self.assertTrue(entry["gloss"])
            self.assertTrue(entry["moods"])
        self.assertIn("never 'large'", str(BROGUE.word("grand")["gloss"]))


class TestRestraint(unittest.TestCase):
    def test_deterministic(self):
        first = BROGUE.colour("The room is very quiet.", "content", seed=3)
        second = BROGUE.colour("The room is very quiet.", "content", seed=3)
        self.assertEqual(first, second)

    def test_one_tag_only(self):
        text = BROGUE.colour("The lamp is lit.", "happy", seed=0)
        self.assertEqual(text, "The lamp is lit. Isn't that grand.")
        self.assertEqual(text.count("grand"), 1, text)

    def test_existing_tag_is_not_doubled(self):
        once = BROGUE.colour("The lamp is lit.", "happy")
        twice = BROGUE.colour(once, "happy")
        self.assertEqual(once, twice)

    def test_no_tag_on_a_question(self):
        self.assertEqual(BROGUE.colour("Is the kettle on?", "curious"), "Is the kettle on?")

    def test_quotation_is_not_restyled(self):
        quoted = 'She said "the kettle is on".'
        self.assertEqual(BROGUE.colour(quoted, "happy"), quoted)

    def test_threat_is_not_decorated(self):
        text = BROGUE.colour("There is a knife on the shelf.", "happy")
        self.assertEqual(text, "There is a knife on the shelf.")

    def test_high_threat_suppresses_the_tag(self):
        self.assertEqual(BROGUE.colour("The hall is dark.", "happy", threat=0.8),
                         "The hall is dark.")

    def test_an_ordinary_mention_keeps_its_tag(self):
        """The kettle is not a threat just because it can be hot."""
        text = BROGUE.colour("I can see the kettle.", "curious")
        self.assertIn("Go on, then.", text)

    def test_seed_zero_reproduces_the_v1_lines(self):
        self.assertEqual(BROGUE.colour("I can hear Tom.", "curious"),
                         "I can hear Tom. Go on, then.")

    def test_heavy_moods_are_not_tagged(self):
        for mood in ("alarmed", "sad"):
            text = BROGUE.colour("The hallway is dark.", mood)
            self.assertEqual(text, "The hallway is dark.", mood)

    def test_intensifier_is_swapped_not_stacked(self):
        text = BROGUE.colour("The room is very quiet.", "content", seed=0)
        self.assertNotIn(" very ", text)
        self.assertTrue(" mighty " in text or " quare " in text, text)
        self.assertIn("This is grand altogether.", text)

    def test_explain_reports_a_layer(self):
        marks = BROGUE.explain("The lamp is lit.", "happy")
        self.assertTrue(marks)
        self.assertTrue(all(mark.layer in {"L0", "L1", "L2", "L3"} for mark in marks))

    def test_empty_text_is_untouched(self):
        self.assertEqual(BROGUE.colour("   ", "happy"), "   ")


class TestMergedIntoAffect(unittest.TestCase):
    def test_personality_flavour_is_the_same_register(self):
        p = Personality()
        for mood in MOODS:
            p.mood = mood
            self.assertEqual(p.flavor(), BROGUE.tag(mood), mood)

    def test_voice_uses_the_register(self):
        from vera_bishop.branches.expression.voice import Voice
        self.assertIs(Voice(accent="Irish").register, BROGUE)
        self.assertFalse(Voice(accent="neutral").register.on())


if __name__ == "__main__":
    unittest.main()
