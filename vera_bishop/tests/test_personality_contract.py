"""The OCEAN boundary is where a saved file meets her personality."""
from __future__ import annotations

import unittest

from vera_bishop.bark.errors import DataContractError
from vera_bishop.branches.affect.personality import Ocean, Personality


class TestOceanValidation(unittest.TestCase):
    def test_the_defaults_are_in_range(self):
        self.assertIsInstance(Ocean().validate(), Ocean)

    def test_a_trait_above_one_is_refused(self):
        with self.assertRaises(DataContractError) as caught:
            Ocean(openness=1.2).validate()
        self.assertIn("OCEAN trait openness", str(caught.exception))

    def test_a_trait_below_zero_is_refused(self):
        with self.assertRaises(DataContractError):
            Ocean(neuroticism=-0.01).validate()

    def test_a_bool_is_not_a_trait(self):
        """isinstance(True, int) is True, so a flag would have passed the old check."""
        with self.assertRaises(DataContractError):
            Ocean(openness=True).validate()

    def test_a_string_is_refused_rather_than_coerced(self):
        with self.assertRaises(DataContractError):
            Ocean(extraversion="0.5").validate()

    def test_the_boundary_values_are_allowed(self):
        self.assertIsInstance(Ocean(openness=0.0, neuroticism=1.0).validate(), Ocean)

    def test_personality_checks_the_ocean_it_is_given(self):
        with self.assertRaises(DataContractError):
            Personality(ocean=Ocean(agreeableness=2.0))

    def test_a_saved_ocean_with_a_bad_trait_is_refused_on_load(self):
        saved = {"ocean": {"openness": 0.5, "conscientiousness": 3.0}, "valence": 0.0}
        with self.assertRaises(DataContractError):
            Personality.from_dict(saved)

    def test_a_saved_ocean_round_trips(self):
        original = Ocean(openness=0.31, conscientiousness=0.42)
        restored = Personality.from_dict({"ocean": original.to_dict()}).ocean
        self.assertAlmostEqual(restored.openness, 0.31)
        self.assertAlmostEqual(restored.conscientiousness, 0.42)


if __name__ == "__main__":
    unittest.main()
