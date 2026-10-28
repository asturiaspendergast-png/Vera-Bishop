"""Expression — the self-image spec, and that it rides the real tick's frame.

The 2023 origin (`avatar_self_image.py`) built a mood palette from a mock
personality and hardcoded her biography. These tests pin the two things that
make the native version different: the biography comes from `root.identity`,
and the mood comes from the live affect model, all the way out to the frame the
Godot bridge sends.
"""
from __future__ import annotations

import re
import tempfile
import unittest

from vera_bishop import build
from vera_bishop.bark.contracts import ActionType, BodyState, Intent
from vera_bishop.branches.expression.avatar import AvatarController
from vera_bishop.branches.expression.self_image import (
    MOOD_PALETTES,
    NEUTRAL,
    build as build_self_image,
    palette,
)
from vera_bishop.root.identity import IDENTITY

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

#: Every label `Personality._label` can currently return, plus `playful`, which
#: the 2023 palette set had. `playful` is unreachable today because `content`
#: is tested first for the same joy band; the palette is kept for the fix, and
#: `test_the_palette_set_covers_the_labels_the_model_can_produce` records the
#: reachable subset rather than pretending otherwise.
LABELS = ("happy", "content", "affectionate", "curious", "playful",
          "neutral", "sad", "annoyed", "alarmed")


class TestPalette(unittest.TestCase):
    def test_every_palette_is_complete_and_a_real_hex_colour(self):
        for mood, entry in MOOD_PALETTES.items():
            with self.subTest(mood=mood):
                self.assertEqual(set(entry), {"primary", "accent", "expression"})
                self.assertRegex(entry["primary"], HEX)
                self.assertRegex(entry["accent"], HEX)
                self.assertTrue(entry["expression"])

    def test_the_palette_set_covers_the_labels_the_model_can_produce(self):
        for mood in LABELS:
            with self.subTest(mood=mood):
                self.assertIn(mood, MOOD_PALETTES)

    def test_an_unknown_mood_falls_back_to_neutral_instead_of_inventing_one(self):
        self.assertEqual(palette("elated"), MOOD_PALETTES[NEUTRAL])
        spec = build_self_image("elated")
        self.assertTrue(spec["fallback"])
        self.assertEqual(spec["mood"], NEUTRAL)
        self.assertEqual(spec["asked_mood"], "elated")

    def test_mood_matching_is_case_and_space_insensitive(self):
        self.assertEqual(palette("  Happy "), MOOD_PALETTES["happy"])


class TestSelfImage(unittest.TestCase):
    def test_the_biography_comes_from_the_root_not_the_expression_layer(self):
        spec = build_self_image("happy")
        self.assertEqual(spec["name"], IDENTITY.name)
        self.assertEqual(spec["alias"], IDENTITY.alias)
        self.assertEqual(spec["appearance"], IDENTITY.appearance)
        self.assertEqual(spec["voice_accent"], IDENTITY.voice)
        self.assertEqual(spec["signature_motif"], IDENTITY.appearance["motif"])

    def test_different_moods_produce_visibly_different_specs(self):
        happy = build_self_image("happy")
        sad = build_self_image("sad")
        self.assertNotEqual(happy["palette"]["primary"], sad["palette"]["primary"])
        self.assertNotEqual(happy["palette"]["expression"], sad["palette"]["expression"])
        self.assertEqual(happy["name"], sad["name"])

    def test_the_spec_is_deterministic(self):
        self.assertEqual(build_self_image("curious"), build_self_image("curious"))

    def test_it_says_what_it_is_not(self):
        spec = build_self_image("neutral")
        self.assertIn("not rendered artwork", spec["kind"])


class TestTheFrameCarriesIt(unittest.TestCase):
    def _speak(self, avatar, body):
        return avatar.protocol_message(
            Intent(ActionType.SPEAK, target="Tom", parameters={"text": "hello"}),
            body)

    def test_the_frame_changes_when_the_mood_changes(self):
        body = BodyState(x=1.0, y=1.0, energy=0.8)
        avatar = AvatarController()
        avatar.update_affect({"valence": 0.5}, None, mood="happy")
        happy = self._speak(avatar, body)["self_image"]
        avatar.update_affect({"valence": -0.6}, None, mood="sad")
        sad = self._speak(avatar, body)["self_image"]
        self.assertEqual(happy["mood"], "happy")
        self.assertEqual(sad["mood"], "sad")
        self.assertNotEqual(happy["palette"], sad["palette"])

    def test_a_tick_publishes_the_same_spec_the_frame_carries(self):
        with tempfile.TemporaryDirectory() as home:
            vera = build(home)
            frame = None
            for _ in range(12):
                report = vera.tick()
                if vera.avatar.last_frame:
                    frame = dict(vera.avatar.last_frame)
                    break
            self.assertIsNotNone(frame, "no tick produced a frame in 12 ticks")
            self.assertIn("self_image", frame)
            self.assertEqual(frame["self_image"]["mood"], vera.personality.mood)
            self.assertEqual(frame["self_image"], build_self_image(vera.personality.mood,
                                                                   vera.identity))
            # The same spec is on the tick report and in state(), so a caller
            # does not have to reach into the renderer's frame to read it.
            self.assertEqual(report.mobius["self_image"]["mood"], vera.personality.mood)
            self.assertEqual(vera.state()["self_image"],
                             build_self_image(vera.personality.mood, vera.identity))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
