"""The Detail 49 channel, checked without Blender or Godot.

Detail 49 is a parallel 49-bone asset, so nothing here may disturb the current
39-bone frame. These tests prove the separation first — an attached frame is
the same payload plus one key, and the original ``to_dict`` still has no
``detail`` — and then the driver itself: the clavicle proxy, the conservative
shoulder follow, the four-segment skirt lag, the clamp, and the contract.
"""
from __future__ import annotations

import json
import unittest

from vera_bishop.branches.expression.rig import ALL_BONES, Rig
from vera_bishop.branches.expression.rig_detail import (
    DETAIL_ADDITIONS,
    DETAIL_BONES,
    DETAIL_PARENT,
    DETAIL_SOFT_LIMIT,
    DetailRig,
    SKIRT_LAG,
    SKIRT_SEGMENTS,
    clavicle_follow,
    clavicle_rotation,
    skirt_lag,
)


class TestDetailContract(unittest.TestCase):
    def test_the_contract_is_the_current_rig_plus_ten(self):
        self.assertEqual(len(ALL_BONES), 39)
        self.assertEqual(len(DETAIL_BONES), 49)
        self.assertEqual(tuple(DETAIL_BONES[:39]), ALL_BONES)
        self.assertEqual(tuple(DETAIL_BONES[39:]), DETAIL_ADDITIONS)
        self.assertEqual(len(set(DETAIL_BONES)), 49)

    def test_every_added_bone_hangs_from_a_real_bone(self):
        self.assertEqual(set(DETAIL_PARENT), set(DETAIL_ADDITIONS))
        for name, parent in DETAIL_PARENT.items():
            self.assertIn(parent, DETAIL_BONES, f"{name} hangs from unknown {parent}")

    def test_the_clavicles_hang_from_the_chest(self):
        for side in ("L", "R"):
            self.assertEqual(DETAIL_PARENT[f"Clavicle_{side}"], "Chest")

    def test_each_skirt_side_is_a_four_bone_chain_from_the_pelvis(self):
        self.assertEqual(SKIRT_SEGMENTS, 4)
        self.assertEqual(len(SKIRT_LAG), 4)
        for side in ("L", "R"):
            chain = [f"Skirt_{side}_{i}" for i in range(4)]
            self.assertEqual(DETAIL_PARENT[chain[0]], "Pelvis")
            for previous, following in zip(chain, chain[1:]):
                self.assertEqual(DETAIL_PARENT[following], previous)

    def test_check_passes(self):
        self.assertEqual(DetailRig().check(), [])


class TestClavicles(unittest.TestCase):
    def test_the_proxy_mirrors_elevation_and_protraction(self):
        detail = clavicle_rotation(10.0, 5.0)
        self.assertEqual(detail["Clavicle_L"], [0.0, 10.0, 5.0])
        self.assertEqual(detail["Clavicle_R"], [0.0, -10.0, -5.0])

    def test_anatomy_values_reach_each_clavicle_independently(self):
        detail = DetailRig().clavicles(joints={
            "clavicle_l": {"elevation": 8.0, "protraction": 3.0},
            "clavicle_r": {"elevation": 2.0},
        })
        self.assertEqual(detail["Clavicle_L"], [0.0, 8.0, 3.0])
        self.assertEqual(detail["Clavicle_R"], [0.0, -2.0, 0.0])

    def test_the_fallback_follows_shoulder_abduction_conservatively(self):
        bones = {"Shoulder_L": [0.0, 20.0, 0.0], "Shoulder_R": [0.0, -20.0, 0.0]}
        detail = clavicle_follow(bones, follow=0.25)
        self.assertAlmostEqual(detail["Clavicle_L"][1], 5.0)
        self.assertAlmostEqual(detail["Clavicle_R"][1], -5.0)
        self.assertLess(abs(detail["Clavicle_L"][1]), abs(20.0))

    def test_an_extreme_anatomy_value_is_clamped(self):
        detail = DetailRig().clavicles(joints={"clavicle_l": {"elevation": 40.0}})
        self.assertEqual(detail["Clavicle_L"][1], DETAIL_SOFT_LIMIT)

    def test_a_frame_without_clavicle_input_produces_zeroes(self):
        detail = DetailRig().clavicles(bones={})
        self.assertEqual(detail["Clavicle_L"], [0.0, 0.0, 0.0])
        self.assertEqual(detail["Clavicle_R"], [0.0, 0.0, 0.0])


class TestSkirt(unittest.TestCase):
    def test_there_are_four_segments_on_each_side(self):
        detail = skirt_lag((5.0, 0.0, 0.0), ())
        self.assertEqual(len(detail), 8)
        for side in ("L", "R"):
            for segment in range(4):
                self.assertIn(f"Skirt_{side}_{segment}", detail)

    def test_the_hem_follows_less_than_the_waist_in_bone_space(self):
        detail = skirt_lag((10.0, 0.0, 0.0), ())
        magnitudes = [abs(detail[f"Skirt_L_{i}"][0]) for i in range(4)]
        self.assertEqual(magnitudes, sorted(magnitudes, reverse=True))
        self.assertGreater(magnitudes[0], magnitudes[-1])

    def test_the_skirt_drags_opposite_the_pelvis_tilt(self):
        positive = skirt_lag((10.0, 0.0, 0.0), ())["Skirt_L_0"][0]
        negative = skirt_lag((-10.0, 0.0, 0.0), ())["Skirt_L_0"][0]
        self.assertLess(positive, 0.0)
        self.assertGreater(negative, 0.0)

    def test_a_stride_moves_the_skirt_further_than_standing_still(self):
        still = abs(skirt_lag((4.0, 0.0, 0.0), ())["Skirt_L_3"][0])
        striding = abs(skirt_lag(
            (4.0, 0.0, 0.0),
            ([12.0, 0.0, 0.0], [-12.0, 0.0, 0.0]),
        )["Skirt_L_3"][0])
        self.assertGreater(striding, still)

    def test_the_default_driver_does_not_invent_a_left_right_difference(self):
        detail = skirt_lag((6.0, 0.0, 0.0), ([10.0, 0.0, 0.0], [-10.0, 0.0, 0.0]))
        for segment in range(4):
            self.assertEqual(detail[f"Skirt_L_{segment}"], detail[f"Skirt_R_{segment}"])

    def test_every_axis_stays_inside_the_soft_limit(self):
        detail = DetailRig().skirt({"Pelvis": [15.0, 0.0, 0.0],
                                    "Hip_L": [45.0, 0.0, 0.0],
                                    "Hip_R": [45.0, 0.0, 0.0]})
        for angles in detail.values():
            for value in angles:
                self.assertLessEqual(abs(value), DETAIL_SOFT_LIMIT)


class TestAttach(unittest.TestCase):
    def test_attach_adds_one_key_and_changes_nothing_else(self):
        frame = Rig().frame("walk", phase=1.1)
        plain = frame.to_dict()
        detailed = DetailRig().attach(frame)
        self.assertNotIn("detail", plain)
        self.assertEqual({k: v for k, v in detailed.items() if k != "detail"}, plain)
        self.assertEqual(detailed["detail"].keys() - set(DETAIL_ADDITIONS), set())

    def test_attach_does_not_mutate_the_frame(self):
        frame = Rig().frame("walk", phase=0.7)
        before = json.dumps(frame.to_dict(), sort_keys=True)
        DetailRig().attach(frame)
        self.assertEqual(json.dumps(frame.to_dict(), sort_keys=True), before)

    def test_the_detail_block_covers_all_ten_bones(self):
        detailed = DetailRig().attach(Rig().frame("walk", phase=0.4))
        self.assertEqual(set(detailed["detail"]), set(DETAIL_ADDITIONS))

    def test_the_attached_frame_is_json_serialisable(self):
        detailed = DetailRig().attach(Rig().frame("talk", phase=0.2))
        restored = json.loads(json.dumps(detailed))
        self.assertEqual(set(restored["detail"]), set(DETAIL_ADDITIONS))
        self.assertEqual(len(restored["bones"]), len(ALL_BONES))

    def test_walking_raises_the_clavicles_above_a_rest_frame(self):
        rig = Rig()
        walking = DetailRig().attach(rig.frame("walk", phase=1.6))["detail"]
        resting = DetailRig().attach(rig.frame("rest", phase=0.0))["detail"]
        self.assertGreater(abs(walking["Clavicle_L"][1]), abs(resting["Clavicle_L"][1]))

    def test_explicit_anatomy_overrides_the_shoulder_follow(self):
        frame = Rig().frame("walk", phase=1.6)
        detailed = DetailRig().attach(
            frame, joints={"clavicle_l": {"elevation": 6.0, "protraction": 2.0}})
        self.assertEqual(detailed["detail"]["Clavicle_L"], [0.0, 6.0, 2.0])
        self.assertEqual(detailed["detail"]["Clavicle_R"], [0.0, 0.0, 0.0])

    def test_the_detail_block_is_rounded_like_the_bones(self):
        detailed = DetailRig().attach(Rig().frame("walk", phase=0.33))
        for angles in detailed["detail"].values():
            for value in angles:
                self.assertEqual(round(value, 2), value)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
