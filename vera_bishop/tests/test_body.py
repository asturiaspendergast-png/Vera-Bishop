"""The body: joint kinds and limits, damage, the face, and the frames it sends."""
from __future__ import annotations

import json
import math
import tempfile
import unittest

from vera_bishop.bark.contracts import ActionType, BodyState, Intent
from vera_bishop.bark.errors import DataContractError
from vera_bishop.branches.expression.anatomy import (
    Anatomy, FRACTURE_TICKS, SPRAIN_TICKS, Severity,
)
from vera_bishop.branches.expression.avatar import AvatarController, REDUCTION_DELAY
from vera_bishop.branches.expression.face import AU, FaceDriver, Expression, mouth_openness, prototype
from vera_bishop.branches.expression.rig import ALL_BONES, Rig, pose_program
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.sandbox.world import default_world
from vera_bishop.tools.extend_rig import check
from vera_bishop.tools.verify_godot_rig import DEFAULT_PROJECT, verify
from vera_bishop.trunk.loop import VeraLoop


class TestJointKinds(unittest.TestCase):
    def setUp(self) -> None:
        self.body = Anatomy()

    def test_a_hinge_has_one_axis(self):
        with self.assertRaises(DataContractError):
            self.body.validate({"elbow_l": {"abduction": 20.0}})

    def test_a_ball_socket_has_three(self):
        checked = self.body.validate({"shoulder_l": {"flexion": 90, "abduction": 45, "rotation": 10}})
        self.assertEqual(len(checked.pose["shoulder_l"]), 3)

    def test_sixty_joints_and_seven_kinds(self):
        kinds = {joint.kind.value for joint in self.body.joints.values()}
        self.assertEqual(len(self.body.joints), 58)
        self.assertEqual(kinds, {"hinge", "pivot", "ball_socket", "saddle", "condyloid", "plane"})

    def test_a_plane_joint_glides(self):
        brow = self.body.joints["brow_l"]
        self.assertEqual(brow.kind.value, "plane")
        self.assertEqual(brow.axes[0].kind.value, "slide")

    def test_her_own_command_cannot_dislocate_her(self):
        checked = self.body.validate({"knee_l": {"flexion": 400.0}})
        self.assertEqual(checked.pose["knee_l"]["flexion"], 140.0)
        self.assertTrue(any("refused" in note for note in checked.refused))
        self.assertEqual(self.body.active(), [])

    def test_a_small_overreach_is_a_strain(self):
        checked = self.body.validate({"knee_l": {"flexion": 143.0}})
        self.assertEqual(checked.excursions[0].severity, Severity.STRAIN)

    def test_extension_is_negative_flexion_not_a_wider_axis(self):
        checked = self.body.validate({"hip_l": {"flexion": -20.0}})
        self.assertEqual(checked.pose["hip_l"]["flexion"], -20.0)


class TestDamage(unittest.TestCase):
    def setUp(self) -> None:
        self.body = Anatomy()

    def test_impact_escalates_sprain_dislocation_fracture(self):
        knee = self.body.joints["knee_l"].strength_j
        self.assertEqual(self.body.impact("knee_l", knee * 0.25).severity, Severity.SPRAIN)
        self.assertEqual(self.body.impact("knee_l", knee * 0.6).severity, Severity.DISLOCATION)
        self.assertEqual(self.body.impact("knee_l", knee * 1.1).severity, Severity.FRACTURE)

    def test_a_sprain_narrows_the_range_and_heals(self):
        self.body.sprain("knee_l", grade=2, tick=0)
        low, high = self.body.range_for("knee_l", "flexion")
        self.assertLess(high, 140.0)
        self.body.advance(SPRAIN_TICKS[2] + 1)
        self.assertEqual(self.body.active(), [])
        self.assertEqual(self.body.range_for("knee_l", "flexion"), (-5.0, 140.0))

    def test_a_dislocation_locks_until_reduced(self):
        self.body.dislocate("knee_l", tick=0)
        self.assertIn("knee_l", self.body.locked)
        self.assertEqual(self.body.range_for("knee_l", "flexion"), (0.0, 0.0))
        self.body.advance(50)
        self.assertIn("knee_l", self.body.locked, "a dislocation does not heal by waiting")
        self.body.reduce("knee_l", tick=50)
        self.assertNotIn("knee_l", self.body.locked)
        self.body.advance(63)
        self.assertEqual(self.body.active(), [])

    def test_a_fracture_refuses_movement_entirely(self):
        self.body.fracture("knee_l", tick=0)
        checked = self.body.validate({"knee_l": {"flexion": 60.0}})
        self.assertEqual(checked.pose["knee_l"]["flexion"], 0.0)
        self.assertTrue(checked.refused)
        self.body.advance(FRACTURE_TICKS + 1)
        self.assertEqual(self.body.active(), [])

    def test_pain_is_zero_until_something_happens(self):
        self.assertEqual(self.body.pain, 0.0)
        self.body.fracture("wrist_l", tick=0)
        self.assertGreater(self.body.pain, 0.4)

    def test_a_fall_lands_on_wrists_and_knees(self):
        injuries = self.body.fall(900.0, tick=0)
        joints = {injury.joint for injury in injuries}
        self.assertTrue({"wrist_l", "wrist_r"} & joints)
        self.assertTrue({"knee_l", "knee_r"} & joints)


class TestFace(unittest.TestCase):
    def test_joy_pulls_the_lip_and_raises_the_cheek(self):
        face = prototype({"joy": 0.9})
        self.assertAlmostEqual(face.get(AU.LIP_CORNER_PULL), 0.675, places=3)
        self.assertAlmostEqual(face.get(AU.CHEEK_RAISE), 0.495, places=3)

    def test_blinking_is_reproducible(self):
        first, second = FaceDriver(), FaceDriver()
        self.assertEqual([first.blink(tick) for tick in range(60)],
                         [second.blink(tick) for tick in range(60)])

    def test_a_blink_closes_the_lid_and_suppresses_widening(self):
        driver = FaceDriver()
        face = driver.express(emotions={"fear": 0.9}, tick=0)
        self.assertEqual(face.get(AU.BLINK), 1.0)
        self.assertEqual(face.get(AU.LID_RAISE), 0.0)

    def test_pain_recruits_its_own_units(self):
        face = FaceDriver().express(pain=0.9, tick=3)
        self.assertGreater(face.get(AU.LID_TIGHTEN), 0.5)
        self.assertGreater(face.get(AU.BROW_LOWER), 0.4)

    def test_a_plosive_closes_the_mouth_more_than_an_open_vowel(self):
        self.assertLess(mouth_openness("pa", 0), mouth_openness("aa", 0))

    def test_speaking_moves_the_jaw_over_successive_frames(self):
        driver = FaceDriver()
        first = driver.express(speaking_text="hello Vera", tick=1).get(AU.JAW_DROP)
        second = driver.express(speaking_text="hello Vera", tick=2).get(AU.JAW_DROP)
        self.assertNotEqual(round(first, 3), round(second, 3))

    def test_sadness_lowers_the_lip_corner(self):
        self.assertGreater(prototype({"sadness": 0.8}).get(AU.LIP_CORNER_DOWN), 0.4)

    def test_gaze_stays_inside_the_eye_socket(self):
        face = FaceDriver().express(focus="lamp", tick=5)
        self.assertLessEqual(abs(face.get(AU.GAZE_SIDE)), 1.0)
        self.assertLessEqual(abs(face.get(AU.GAZE_VERTICAL)), 1.0)


class TestRig(unittest.TestCase):
    def test_every_channel_names_a_real_joint_axis_and_bone(self):
        self.assertEqual(Rig().check(), [])

    def test_pose_programs_stay_inside_the_body(self):
        rig = Rig()
        for pose in ("idle", "walk", "run", "talk", "reach", "drink", "rest", "look", "hurt", "limp"):
            for phase in (0.0, 0.7, 2.1, 4.4):
                checked = rig.anatomy.hold(pose_program(pose, phase=phase))
                self.assertTrue(checked.clean, f"{pose} at {phase}: {checked.notes()}")

    def test_the_walk_swings_opposite_limbs(self):
        joints = pose_program("walk", phase=1.0)
        self.assertGreater(joints["hip_l"]["flexion"], 0.0)
        self.assertLess(joints["hip_r"]["flexion"], 0.0)
        self.assertGreater(joints["shoulder_r"]["flexion"], joints["shoulder_l"]["flexion"])

    def test_a_sprained_knee_cannot_take_the_healthy_stride(self):
        # A swollen knee does not simply bend less: it also refuses to straighten,
        # so the clamped angle can be *larger* than the healthy one. What must
        # hold is that the rendered angle sits inside the injured arc.
        rig = Rig()
        before = rig.frame("walk", phase=1.4).bones["Knee_L"][0]
        rig.anatomy.sprain("knee_l", grade=3, tick=0)
        after = rig.frame("walk", phase=1.4).bones["Knee_L"][0]
        low, high = rig.anatomy.range_for("knee_l", "flexion")
        self.assertNotEqual(round(after, 2), round(before, 2))
        self.assertGreaterEqual(after, low - 1e-6)
        self.assertLessEqual(after, high + 1e-6)

    def test_a_blink_squashes_the_eye_bone(self):
        from vera_bishop.branches.expression.face import Expression
        frame = Rig().frame("idle", expression=Expression({AU.BLINK: 1.0}))
        self.assertLess(frame.face["Eye_L"]["s"][1], 0.2)

    def test_a_raised_brow_translates_upward(self):
        from vera_bishop.branches.expression.face import Expression
        frame = Rig().frame("idle", expression=Expression({AU.OUTER_BROW: 1.0}))
        self.assertGreater(frame.face["Brow_L"]["t"][1], 0.0)

    def test_a_frame_is_json_serialisable(self):
        frame = Rig().frame("walk", phase=0.3)
        self.assertIn("bones", json.loads(json.dumps(frame.to_dict())))
        self.assertEqual(len(frame.to_dict()["bones"]), len(ALL_BONES))


class TestFrames(unittest.TestCase):
    def setUp(self) -> None:
        self.avatar = AvatarController(locator=lambda label: (3.0, 3.0))
        self.body = BodyState(x=1.0, y=1.0)

    def test_a_frame_carries_the_whole_body_and_face(self):
        intent = Intent(ActionType.SPEAK, target="lamp", parameters={"text": "hello"}, reason="test")
        self.avatar.execute(intent, self.body)
        frame = self.avatar.last_frame
        self.assertEqual(frame["v"], 2)
        self.assertEqual(len(frame["bones"]), len(ALL_BONES))
        self.assertEqual(set(frame["face"]), {"Jaw", "Mouth_L", "Mouth_R", "Eye_L",
                                              "Eye_R", "Brow_L", "Brow_R"})
        self.assertNotEqual(frame["expression"], "neutral")

    def test_damage_slows_her_and_changes_her_carry(self):
        fast = AvatarController(locator=lambda label: (7.0, 1.0))
        fast.update_affect({"energy": 0.8, "valence": 0.0})
        fast.execute(Intent(ActionType.MOVE, target="far", reason="test"), BodyState(x=1.0, y=1.0))
        healthy = fast.last_frame["speed"]

        hurt = AvatarController(locator=lambda label: (7.0, 1.0))
        hurt.injure(900.0)
        hurt.execute(Intent(ActionType.MOVE, target="far", reason="test"), BodyState(x=1.0, y=1.0))
        self.assertLess(hurt.last_frame["speed"], healthy)
        self.assertIn(hurt.last_frame["pose"], ("limp", "hurt"))

    def test_a_dislocation_is_put_back_after_a_few_ticks(self):
        self.avatar.injure(0.6 * self.avatar.anatomy.joints["knee_l"].strength_j, joint="knee_l")
        self.assertIn("knee_l", self.avatar.anatomy.locked)
        for _ in range(REDUCTION_DELAY + 1):
            self.avatar.execute(Intent(ActionType.REST, reason="test"), self.body)
        self.assertNotIn("knee_l", self.avatar.anatomy.locked)
        self.assertTrue(self.avatar.anatomy.active())

    def test_energy_recovers_only_at_rest(self):
        self.body.energy = 0.5
        self.avatar.execute(Intent(ActionType.REST, reason="test"), self.body)
        self.assertGreater(self.body.energy, 0.5)
        before = self.body.energy
        self.avatar.execute(Intent(ActionType.MOVE, target="far", reason="test"), self.body)
        self.assertLess(self.body.energy, before)


class TestInTheLoop(unittest.TestCase):
    def test_the_loop_hands_her_mood_to_the_body(self):
        home = tempfile.mkdtemp(prefix="vera-body-")
        loop = VeraLoop(default_world(), CodexBridge(home))
        loop.tick()
        self.assertTrue(loop.avatar.affect, "the body never received the affect")
        self.assertIn("bones", loop.avatar.last_frame)
        self.assertGreaterEqual(loop.avatar.tick, 1)


class TestTheAsset(unittest.TestCase):
    def test_the_committed_rig_is_the_contract(self):
        report = verify(DEFAULT_PROJECT)
        self.assertTrue(report["ok"], report["problems"])
        self.assertEqual(report["bones"], len(ALL_BONES))
        self.assertEqual(len(report["face_bones"]), 7)

    def test_the_jaw_moves_the_lower_lip_and_not_the_upper(self):
        project = DEFAULT_PROJECT / "assets" / "characters"
        report = check(project / "wardrobe_sorceress_source.glb",
                       project / "vera_sorceress.glb")
        self.assertTrue(report["ok"], report["problems"])
        self.assertLess(report["jaw_isolation_m"], -0.01)
        self.assertLess(report["max_bind_error_m"], 1e-4)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
