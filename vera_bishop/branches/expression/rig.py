"""Expression — the rig contract.

There are two skeletons in this project and they are not the same skeleton.

The *anatomical* one lives in ``anatomy.py``: fifty joints, named by joint kind
and range of motion. The *rendered* one lives in the wardrobe GLB: twenty-two
bones, four animation clips and five hundred and fourteen meshes, each rigidly
bound to exactly one bone. This module is the dictionary between them, and it
is deliberately explicit: every channel is written down, so a missing bone is a
failed check rather than a silently dead limb.

The wardrobe rig cannot move a jaw, an eye, a brow or a finger, because those
bones do not exist in the file — the mouth and eyes are welded to ``Head`` and
every finger is welded to ``Hand_L``. ``BONE_PARTS`` is what fixes that: it says
which mesh each new bone takes over, and ``tools/extend_rig.py`` rebuilds the
GLB with those bones. The names here are the contract that tool and
``vera_avatar.gd`` both obey.

Two joints share a bone (a wrist and a forearm both drive ``Hand_L``; a toe and
an ankle both drive ``Foot_L``), so a channel names the *joint* as well as the
bone. Summing by bone name alone would silently drop one of them.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ...bark.errors import DataContractError
from .anatomy import Anatomy
from .face import AU, Expression

#: The bones the wardrobe GLB ships with.
ORIGINAL_BONES: tuple[str, ...] = (
    "RigRoot", "Pelvis", "Spine", "Chest", "Neck", "Head",
    "Shoulder_L", "Elbow_L", "Hand_L", "Shoulder_R", "Elbow_R", "Hand_R",
    "Hip_L", "Knee_L", "Ankle_L", "Foot_L", "Hip_R", "Knee_R", "Ankle_R", "Foot_R",
    "Staff", "StaffTop",
)

#: Bones ``tools/extend_rig.py`` adds, and the meshes each one takes over.
#: Every wardrobe mesh is 100% weighted to a single bone, which is what makes
#: the surgery possible: re-point one joint index per part and the part moves
#: rigidly around a pivot chosen from its own geometry.
BONE_PARTS: dict[str, tuple[str, ...]] = {
    "Jaw": ("mouth_lower",),
    "Mouth_L": ("mouth_upper_1", "mouth_upper_2"),
    "Mouth_R": ("mouth_upper_3", "mouth_upper_4"),
    "Eye_L": ("L_eye_white", "L_iris", "L_iris_violet_rim", "L_pupil", "L_eye_glint",
              "L_upper_lash_1", "L_upper_lash_2"),
    "Eye_R": ("R_eye_white", "R_iris", "R_iris_violet_rim", "R_pupil", "R_eye_glint",
              "R_upper_lash_1", "R_upper_lash_2"),
    "Brow_L": ("L_brow_1", "L_brow_2"),
    "Brow_R": ("R_brow_1", "R_brow_2"),
    "Finger_L_0": ("L_finger_0",), "Finger_L_1": ("L_finger_1",),
    "Finger_L_2": ("L_finger_2",), "Finger_L_3": ("L_finger_3",),
    "Finger_R_0": ("R_finger_0",), "Finger_R_1": ("R_finger_1",),
    "Finger_R_2": ("R_finger_2",), "Finger_R_3": ("R_finger_3",),
    "Thumb_L": ("L_thumb",), "Thumb_R": ("R_thumb",),
}

ADDED_BONES: tuple[str, ...] = tuple(BONE_PARTS)
ALL_BONES: tuple[str, ...] = ORIGINAL_BONES + ADDED_BONES

#: Which existing bone each new bone hangs from, so a new part still follows the
#: head or the hand when that bone moves.
BONE_PARENT: dict[str, str] = {
    "Jaw": "Head", "Mouth_L": "Head", "Mouth_R": "Head",
    "Eye_L": "Head", "Eye_R": "Head", "Brow_L": "Head", "Brow_R": "Head",
    "Finger_L_0": "Hand_L", "Finger_L_1": "Hand_L", "Finger_L_2": "Hand_L",
    "Finger_L_3": "Hand_L", "Thumb_L": "Hand_L",
    "Finger_R_0": "Hand_R", "Finger_R_1": "Hand_R", "Finger_R_2": "Hand_R",
    "Finger_R_3": "Hand_R", "Thumb_R": "Hand_R",
}


@dataclass(frozen=True)
class Channel:
    """One anatomical axis of one joint, written onto one bone axis."""

    joint: str
    axis: str
    bone: str
    index: int  # 0 = x, 1 = y, 2 = z, in the bone's local frame
    scale: float = 1.0


#: The wardrobe model is Z-up: x is left-right, y is front-back (her face looks
#: toward -y) and z is up. A bone whose rest rotation is identity therefore
#: needs flexion on x, spread on y and twist on z — not the Y-up convention a
#: hand-written rig table usually assumes. The sign of a channel is the sign
#: that produces the *named* motion in this model, so ``scale`` is not noise:
#: a knee bends backwards, a hip flexes forwards, and abduction mirrors.
CHANNELS: tuple[Channel, ...] = (
    Channel("pelvis", "tilt", "Pelvis", 0),
    Channel("pelvis", "twist", "Pelvis", 2),
    Channel("lumbar", "flexion", "Spine", 0),
    Channel("lumbar", "lateral", "Spine", 1),
    Channel("lumbar", "twist", "Spine", 2),
    Channel("thoracic", "flexion", "Chest", 0),
    Channel("thoracic", "lateral", "Chest", 1),
    Channel("thoracic", "twist", "Chest", 2),
    Channel("neck", "flexion", "Neck", 0),
    Channel("neck", "lateral", "Neck", 1),
    Channel("neck", "twist", "Neck", 2),
    Channel("head", "flexion", "Head", 0),
    Channel("head", "twist", "Head", 2),
    Channel("jaw", "open", "Jaw", 0),
    Channel("eye_l", "yaw", "Eye_L", 2), Channel("eye_l", "pitch", "Eye_L", 0),
    Channel("eye_r", "yaw", "Eye_R", 2), Channel("eye_r", "pitch", "Eye_R", 0),
    Channel("shoulder_l", "flexion", "Shoulder_L", 0, -1.0),
    Channel("shoulder_l", "abduction", "Shoulder_L", 1, 1.0),
    Channel("shoulder_l", "rotation", "Shoulder_L", 2, 1.0),
    Channel("shoulder_r", "flexion", "Shoulder_R", 0, -1.0),
    Channel("shoulder_r", "abduction", "Shoulder_R", 1, -1.0),
    Channel("shoulder_r", "rotation", "Shoulder_R", 2, -1.0),
    Channel("elbow_l", "flexion", "Elbow_L", 0, -1.0),
    Channel("elbow_r", "flexion", "Elbow_R", 0, -1.0),
    Channel("forearm_l", "pronation", "Hand_L", 2), Channel("wrist_l", "flexion", "Hand_L", 0),
    Channel("wrist_l", "deviation", "Hand_L", 1),
    Channel("forearm_r", "pronation", "Hand_R", 2), Channel("wrist_r", "flexion", "Hand_R", 0),
    Channel("wrist_r", "deviation", "Hand_R", 1, -1.0),
    Channel("hip_l", "flexion", "Hip_L", 0, -1.0), Channel("hip_l", "abduction", "Hip_L", 1),
    Channel("hip_l", "rotation", "Hip_L", 2),
    Channel("hip_r", "flexion", "Hip_R", 0, -1.0), Channel("hip_r", "abduction", "Hip_R", 1, -1.0),
    Channel("hip_r", "rotation", "Hip_R", 2, -1.0),
    Channel("knee_l", "flexion", "Knee_L", 0), Channel("knee_r", "flexion", "Knee_R", 0),
    Channel("ankle_l", "flexion", "Ankle_L", 0), Channel("ankle_r", "flexion", "Ankle_R", 0),
    Channel("subtalar_l", "inversion", "Foot_L", 1), Channel("toe_l", "flexion", "Foot_L", 0),
    Channel("subtalar_r", "inversion", "Foot_R", 1), Channel("toe_r", "flexion", "Foot_R", 0),
    Channel("thumb_cmc_l", "flexion", "Thumb_L", 0, -1.0),
    Channel("thumb_cmc_l", "abduction", "Thumb_L", 1),
    Channel("thumb_cmc_r", "flexion", "Thumb_R", 0, -1.0),
    Channel("thumb_cmc_r", "abduction", "Thumb_R", 1, -1.0),
)

#: Fingers are generated: three joints of one digit fold into one bone, which is
#: the honest limit of a rig with no per-knuckle bones.
for _side in ("l", "r"):
    _suffix = _side.upper()
    for _digit in range(4):
        _bone = f"Finger_{_suffix}_{_digit}"
        CHANNELS += (Channel(f"mcp_{_side}_{_digit}", "flexion", _bone, 0),
                     Channel(f"mcp_{_side}_{_digit}", "abduction", _bone, 1),)
        CHANNELS += tuple(
            Channel(f"{_joint}_{_side}_{_digit}", "flexion", _bone, 0)
            for _joint in ("pip", "dip")
        )


@dataclass
class RigFrame:
    """What the renderer receives: bone rotations in degrees, in bone space."""

    bones: dict[str, list[float]] = field(default_factory=dict)
    face: dict[str, dict[str, list[float]]] = field(default_factory=dict)
    pose: str = "idle"

    def to_dict(self) -> dict[str, object]:
        return {
            "pose": self.pose,
            "bones": {name: [round(v, 2) for v in angles] for name, angles in self.bones.items()},
            "face": {
                name: {channel: [round(v, 4) for v in values] for channel, values in channels.items()}
                for name, channels in self.face.items()
            },
        }


class Rig:
    """Compose anatomy and face into bone transforms the GLB understands."""

    def __init__(self, anatomy: Anatomy | None = None) -> None:
        self.anatomy = anatomy or Anatomy()
        self._channels = CHANNELS

    # ------------------------------------------------------------ composition
    def compose(self, joints: dict[str, dict[str, float]]) -> dict[str, list[float]]:
        """Anatomical joint values → one Euler triple per bone, in degrees."""
        bones: dict[str, list[float]] = {name: [0.0, 0.0, 0.0] for name in ALL_BONES}
        for channel in self._channels:
            axes = joints.get(channel.joint)
            if not axes:
                continue
            value = axes.get(channel.axis)
            if value is None:
                continue
            bones[channel.bone][channel.index] += value * channel.scale
        return bones

    # -------------------------------------------------------------- the face
    def face_channels(
        self,
        expression: Expression,
        *,
        head_yaw: float = 0.0,
        head_pitch: float = 0.0,
    ) -> dict[str, dict[str, list[float]]]:
        """Action units → bone rotation, translation and scale for the face.

        Translation is in metres, in the bone's local frame. A positive brow
        translation is up; a positive mouth translation is outwards, away from
        the midline on that side. Scale on an eye is a blink: the eyeball and
        its lashes squash towards the socket, which is what a lid does.
        """
        au = {unit: expression.get(unit) for unit in AU}
        blink = au[AU.BLINK]
        squint = au[AU.LID_TIGHTEN]
        wide = au[AU.LID_RAISE] * (1.0 - blink)

        brow_y = 0.006 * au[AU.INNER_BROW] + 0.014 * au[AU.OUTER_BROW] - 0.008 * au[AU.BROW_LOWER]
        brow_z = -0.004 * au[AU.BROW_LOWER]
        smile = au[AU.LIP_CORNER_PULL]
        frown = au[AU.LIP_CORNER_DOWN]
        mouth_y = (0.010 * smile - 0.008 * frown
                   + 0.004 * au[AU.CHEEK_RAISE] - 0.004 * au[AU.LIP_TIGHTEN])
        mouth_x = 0.005 * au[AU.LIP_STRETCH] + 0.004 * smile
        eye_scale_y = max(0.08, 1.0 - 0.92 * blink)
        eye_scale_x = 1.0 + 0.05 * wide - 0.12 * squint
        gaze_y = head_yaw * 0.5 + 30.0 * au[AU.GAZE_SIDE]
        gaze_x = head_pitch * 0.35 + 14.0 * au[AU.GAZE_VERTICAL]

        return {
            "Jaw": {
                "r": [28.0 * au[AU.JAW_DROP], 0.0, 0.0],
                "t": [0.0, 0.0, 0.0],
                "s": [1.0, 1.0, 1.0],
            },
            "Eye_L": {"r": [gaze_x, gaze_y, 0.0], "t": [0.0, 0.0, 0.0],
                      "s": [eye_scale_x, eye_scale_y, 1.0]},
            "Eye_R": {"r": [gaze_x, gaze_y, 0.0], "t": [0.0, 0.0, 0.0],
                      "s": [eye_scale_x, eye_scale_y, 1.0]},
            "Brow_L": {"r": [0.0, 0.0, 0.0], "t": [-brow_z, brow_y, brow_z], "s": [1.0, 1.0, 1.0]},
            "Brow_R": {"r": [0.0, 0.0, 0.0], "t": [brow_z, brow_y, brow_z], "s": [1.0, 1.0, 1.0]},
            "Mouth_L": {"r": [0.0, 0.0, -2.0 * frown], "t": [-mouth_x, mouth_y, 0.0],
                        "s": [1.0, 1.0, 1.0]},
            "Mouth_R": {"r": [0.0, 0.0, 2.0 * frown], "t": [mouth_x, mouth_y, 0.0],
                        "s": [1.0, 1.0, 1.0]},
        }

    # --------------------------------------------------------------- posing
    def frame(
        self,
        pose: str,
        *,
        phase: float = 0.0,
        expression: Expression | None = None,
        head_yaw: float = 0.0,
        head_pitch: float = 0.0,
        effort: float = 0.55,
    ) -> RigFrame:
        """Produce one validated frame: pose program, then anatomy, then face."""
        joints = pose_program(pose, phase=phase, effort=effort)
        checked = self.anatomy.hold(joints)
        return RigFrame(
            bones=self.compose(checked.pose),
            face=self.face_channels(
                expression or Expression(), head_yaw=head_yaw, head_pitch=head_pitch),
            pose=pose,
        )

    # ------------------------------------------------------------- capability
    def capability(self) -> dict[str, object]:
        """What this renderer can show, and what it can only intend."""
        coverage = self.anatomy.coverage()
        return {
            **coverage,
            "animated_bones": len({c.bone for c in self._channels}),
            "added_bones": list(ADDED_BONES),
            "shared_bones": sorted(
                {c.bone for c in self._channels
                 if sum(1 for other in self._channels if other.bone == c.bone) > 1}
            ),
            "no_bone": sorted(j.name for j in self.anatomy.joints.values() if j.bone is None),
            "note": "PIP and DIP fold into the finger bone; the clavicle and subtalar "
                    "share the shoulder and foot bones.",
        }

    def check(self) -> list[str]:
        """Every channel must name a real joint, axis and bone. Returns problems."""
        problems: list[str] = []
        bones = set(ALL_BONES)
        for channel in self._channels:
            if channel.bone not in bones:
                problems.append(f"channel {channel.joint}.{channel.axis} targets unknown bone {channel.bone}")
                continue
            if channel.joint not in self.anatomy.joints:
                problems.append(f"channel targets unknown joint {channel.joint}")
                continue
            try:
                self.anatomy.joints[channel.joint].axis(channel.axis)
            except DataContractError:
                problems.append(f"joint {channel.joint} has no axis {channel.axis}")
        return problems


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _curl(side: str, amount: float) -> dict[str, dict[str, float]]:
    """A finger curl: three joints, one bone, so the values are summed by the rig."""
    amount = _clamp(amount, 0.0, 1.0)
    out: dict[str, dict[str, float]] = {}
    for digit in range(4):
        out[f"mcp_{side}_{digit}"] = {"flexion": 55.0 * amount}
        out[f"pip_{side}_{digit}"] = {"flexion": 60.0 * amount}
        out[f"dip_{side}_{digit}"] = {"flexion": 35.0 * amount}
    return out


def pose_program(pose: str, *, phase: float = 0.0, effort: float = 0.55) -> dict[str, dict[str, float]]:
    """A small motor program per pose. Every value sits inside an anatomical range.

    The GLB's own clips are not used. A clip is a recording of somebody else's
    motion; these are Vera's, and they carry her energy, her phase and her
    damage. A hurting joint is narrowed by ``Anatomy.hold`` before it reaches a
    bone, so a sprained knee shortens her stride without a special case here.
    """
    effort = _clamp(effort, 0.0, 1.0)
    swing = math.sin(phase)
    opposite = math.sin(phase + math.pi)
    base: dict[str, dict[str, float]] = {
        "lumbar": {"flexion": 1.2 + 0.8 * math.sin(phase * 0.7)},
        "thoracic": {"flexion": 1.0 + 0.6 * math.sin(phase * 0.7)},
        "neck": {"flexion": 1.0 * math.sin(phase * 0.5), "twist": 0.3 * swing},
        "shoulder_l": {"abduction": 5.0, "flexion": 2.0},
        "shoulder_r": {"abduction": 5.0, "flexion": 2.0},
        "elbow_l": {"flexion": 8.0},
        "elbow_r": {"flexion": 8.0},
        "wrist_l": {"flexion": 2.0},
        "wrist_r": {"flexion": 2.0},
        "thumb_cmc_l": {"flexion": 8.0},
        "thumb_cmc_r": {"flexion": 8.0},
        "jaw": {"open": 0.0},
        "eye_l": {"yaw": 0.0, "pitch": 0.0},
        "eye_r": {"yaw": 0.0, "pitch": 0.0},
    }
    base.update(_curl("l", 0.18))
    base.update(_curl("r", 0.18))

    if pose in ("walk", "run"):
        # A run has to stay inside hip *extension* (-30), which is the joint's
        # harder limit: 38 degrees of stride put the trailing leg past it.
        stride = 24.0 if pose == "walk" else 28.0
        knee = 26.0 if pose == "walk" else 46.0
        arm = 18.0 if pose == "walk" else 34.0
        base["hip_l"] = {"flexion": stride * swing}
        base["hip_r"] = {"flexion": stride * opposite}
        base["knee_l"] = {"flexion": max(2.0, knee * (0.5 - 0.5 * math.cos(phase)))}
        base["knee_r"] = {"flexion": max(2.0, knee * (0.5 - 0.5 * math.cos(phase + math.pi)))}
        base["ankle_l"] = {"flexion": 6.0 * swing}
        base["ankle_r"] = {"flexion": -6.0 * swing}
        # Contralateral swing: the arm opposite the forward leg goes forward.
        base["shoulder_l"] = {"flexion": 10.0 - arm * swing, "abduction": 6.0}
        base["shoulder_r"] = {"flexion": 10.0 - arm * opposite, "abduction": 6.0}
        base["elbow_l"] = {"flexion": 18.0 + 10.0 * abs(swing)}
        base["elbow_r"] = {"flexion": 18.0 + 10.0 * abs(opposite)}
        base["lumbar"] = {"flexion": 3.0 * effort + 1.5, "twist": 4.0 * swing}
        base.update(_curl("l", 0.25 + 0.1 * effort))
        base.update(_curl("r", 0.25 + 0.1 * effort))
    elif pose == "talk":
        base["shoulder_l"] = {"flexion": 6.0, "abduction": 9.0}
        base["shoulder_r"] = {"flexion": 6.0, "abduction": 9.0}
        base["elbow_l"] = {"flexion": 26.0 + 6.0 * math.sin(phase * 1.7)}
        base["elbow_r"] = {"flexion": 24.0 + 6.0 * math.sin(phase * 1.7 + 1.0)}
        base["neck"] = {"flexion": 2.0 * math.sin(phase), "twist": 3.0 * math.sin(phase * 0.8)}
        base["wrist_l"] = {"deviation": 8.0 * math.sin(phase * 1.3)}
    elif pose == "reach":
        base["shoulder_r"] = {"flexion": 68.0, "abduction": 18.0}
        base["elbow_r"] = {"flexion": 26.0}
        base["wrist_r"] = {"flexion": -12.0}
        base.update(_curl("r", 0.05))
        base["thoracic"] = {"twist": -8.0, "flexion": 3.0}
        base["neck"] = {"flexion": 6.0, "twist": -6.0}
    elif pose == "drink":
        base["shoulder_r"] = {"flexion": 42.0, "abduction": 14.0}
        base["elbow_r"] = {"flexion": 96.0}
        base["wrist_r"] = {"flexion": 14.0}
        base["forearm_r"] = {"pronation": -28.0}
        base["neck"] = {"flexion": 10.0}
        base["thoracic"] = {"flexion": 4.0}
        base["jaw"] = {"open": 6.0}
        base.update(_curl("r", 0.55))
    elif pose == "rest":
        base["lumbar"] = {"flexion": 6.0}
        base["thoracic"] = {"flexion": 3.0}
        base["neck"] = {"flexion": 8.0}
        base["head"] = {"flexion": 6.0}
        base["shoulder_l"] = {"flexion": 4.0, "abduction": 2.0}
        base["shoulder_r"] = {"flexion": 4.0, "abduction": 2.0}
        base["elbow_l"] = {"flexion": 12.0}
        base["elbow_r"] = {"flexion": 12.0}
        base["knee_l"] = {"flexion": 4.0}
        base["knee_r"] = {"flexion": 4.0}
        base["hip_l"] = {"flexion": 2.0}
        base["hip_r"] = {"flexion": 2.0}
    elif pose == "look":
        base["neck"] = {"twist": 14.0, "flexion": -3.0}
        base["head"] = {"twist": 12.0}
        base["eye_l"] = {"yaw": 30.0}
        base["eye_r"] = {"yaw": 30.0}
    elif pose in ("hurt", "limp"):
        lean = 12.0 if pose == "hurt" else 6.0
        base["lumbar"] = {"flexion": lean, "lateral": 4.0 if pose == "limp" else 0.0}
        base["thoracic"] = {"flexion": lean * 0.4}
        base["neck"] = {"flexion": 6.0}
        base["shoulder_l"] = {"flexion": 16.0, "abduction": 6.0}
        base["shoulder_r"] = {"flexion": 16.0, "abduction": 6.0}
        base["elbow_l"] = {"flexion": 48.0}
        base["elbow_r"] = {"flexion": 52.0}
        base["knee_l"] = {"flexion": 14.0 if pose == "limp" else 6.0}
        base["knee_r"] = {"flexion": 4.0}
        base.update(_curl("l", 0.7))
    return base
