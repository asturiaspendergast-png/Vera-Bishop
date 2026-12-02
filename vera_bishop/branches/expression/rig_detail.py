"""Expression — the Detail 49 channel.

Vera's shipping body is the 39-bone asset: ``RigFrame.to_dict()`` emits
``bones`` and ``face``, and nothing in this module changes that. Detail 49 is a
*parallel* asset with ten more bones — two clavicles and eight skirt segments —
specified in ``docs/VERA_DETAIL_49.md`` and built by
``scripts/vera_detail_49_blender.py``.

This module is the driver for that asset. It never edits a 39-bone frame: it
takes one and returns the same payload with an extra ``detail`` block. Old
renderers ignore an unknown key; the detail renderer applies it after ``bones``
and ``face``. That is the whole compatibility story, and it is why the current
runtime does not need to change.

Two channels:

* **Clavicles.** The anatomy clavicle is a plane joint (``elevation``,
  ``protraction``); the asset's clavicle is a rotation bone. :meth:`DetailRig.clavicles`
  turns the former into the latter — or, with no anatomy supplied, follows a
  conservative fraction of the existing shoulder abduction, so the armour moves
  a little even before a clavicle signal exists.
* **Skirt.** Vera's skirt is a back half-skirt with four vertical segments per
  side and no anatomy joint of its own. :meth:`DetailRig.skirt` lags each
  segment behind pelvis tilt and hip flexion. It is a driver surface, not a
  cloth solver.

Both are deliberately small and deterministic. None of this has been seen
against a real 49-bone asset yet, so the gains are conservative and the output
is clamped: a signal that cannot be checked in an engine should not be clever.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from .rig import ALL_BONES, RigFrame

#: The ten bones Detail 49 adds, after the current 39.
DETAIL_ADDITIONS: tuple[str, ...] = (
    "Clavicle_L", "Clavicle_R",
    "Skirt_L_0", "Skirt_L_1", "Skirt_L_2", "Skirt_L_3",
    "Skirt_R_0", "Skirt_R_1", "Skirt_R_2", "Skirt_R_3",
)

#: The full 49-bone contract of the detail asset, in contract order.
DETAIL_BONES: tuple[str, ...] = ALL_BONES + DETAIL_ADDITIONS

#: Parent of each added bone. ``Shoulder_*`` moves under ``Clavicle_*`` in the
#: asset; that reparent is part of the asset, not of this driver.
DETAIL_PARENT: dict[str, str] = {
    "Clavicle_L": "Chest",
    "Clavicle_R": "Chest",
    "Skirt_L_0": "Pelvis",
    "Skirt_L_1": "Skirt_L_0",
    "Skirt_L_2": "Skirt_L_1",
    "Skirt_L_3": "Skirt_L_2",
    "Skirt_R_0": "Pelvis",
    "Skirt_R_1": "Skirt_R_0",
    "Skirt_R_2": "Skirt_R_1",
    "Skirt_R_3": "Skirt_R_2",
}

#: Four vertical segments per side, not eight radial spokes: half the angular
#: sectors of Vera's back skirt contain no vertices.
SKIRT_SEGMENTS = 4

#: How far each skirt segment follows the pelvis and hips. The hem lags least in
#: bone space because the segments accumulate down the chain. Signs are
#: deliberately opposite the drive, so the skirt drags behind the body.
SKIRT_LAG: tuple[float, ...] = (0.55, 0.38, 0.24, 0.12)

#: How much of the mean hip flexion joins pelvis tilt in the skirt drive. A full
#: stride would otherwise swing the hem through the legs.
SKIRT_HIP_DRIVE = 0.5

#: Fraction of the existing shoulder abduction copied into the clavicle when no
#: explicit clavicle channel is supplied.
SHOULDER_FOLLOW = 0.25

#: Per-axis guard on every detail angle, in degrees. The asset's new bones were
#: authored with zero roll and have not had a visual review, so the driver keeps
#: well inside what a 10 degree acceptance rotation can show.
DETAIL_SOFT_LIMIT = 12.0


def _angles(source: Mapping[str, Sequence[float]] | None, name: str) -> tuple[float, float, float]:
    """Three angles for a bone, or zeroes when the frame does not name it."""
    value = source.get(name) if source else None
    if not value or len(value) < 3:
        return (0.0, 0.0, 0.0)
    return (float(value[0]), float(value[1]), float(value[2]))


def clavicle_rotation(elevation: float, protraction: float) -> dict[str, list[float]]:
    """The §7.1 proxy: one elevation/protraction pair, mirrored onto both sides."""
    return {
        "Clavicle_L": [0.0, float(elevation), float(protraction)],
        "Clavicle_R": [0.0, -float(elevation), -float(protraction)],
    }


def clavicle_follow(
    bones: Mapping[str, Sequence[float]] | None,
    *,
    follow: float = SHOULDER_FOLLOW,
) -> dict[str, list[float]]:
    """Fallback clavicles: a fraction of the shoulder's own abduction.

    Abduction already mirrors between ``Shoulder_L`` and ``Shoulder_R`` in the
    current channels, so the same positive gain lifts both clavicles outward.
    Protraction has no shoulder signal to follow and stays at zero.
    """
    return {
        "Clavicle_L": [0.0, follow * _angles(bones, "Shoulder_L")[1], 0.0],
        "Clavicle_R": [0.0, follow * _angles(bones, "Shoulder_R")[1], 0.0],
    }


def skirt_lag(
    pelvis: Sequence[float] | None = None,
    hips: Sequence[Sequence[float]] | None = None,
    *,
    hip_drive: float = SKIRT_HIP_DRIVE,
    lag: Sequence[float] = SKIRT_LAG,
) -> dict[str, list[float]]:
    """Lag the four skirt segments behind pelvis tilt and mean hip flexion.

    The skirt hangs from the pelvis, so pelvis forward tilt is the main drag and
    a stride adds half of the mean hip-flexion *magnitude*. Magnitude, not sign:
    a symmetric walk has one hip flexed and one extended, and a signed mean
    would cancel the stride out completely. The default driver is symmetric —
    the asset has two chains so it *can* bend asymmetrically, but a symmetric
    gait should not invent a difference between the sides.
    """
    drive = _angles({"Pelvis": pelvis} if pelvis else None, "Pelvis")[0]
    flexions = [_angles({"Hip": hip} if hip else None, "Hip")[0] for hip in hips or ()]
    if flexions:
        drive += hip_drive * sum(abs(flexion) for flexion in flexions) / len(flexions)

    return {
        f"Skirt_{side}_{segment}": [-float(gain) * drive, 0.0, 0.0]
        for side in ("L", "R")
        for segment, gain in enumerate(lag)
    }


@dataclass
class DetailRig:
    """Produce a ``detail`` block for the 49-bone asset from a normal frame."""

    soft_limit: float = DETAIL_SOFT_LIMIT

    def bound(self, value: float) -> float:
        return max(-self.soft_limit, min(self.soft_limit, float(value)))

    def clavicles(
        self,
        *,
        joints: Mapping[str, Mapping[str, float]] | None = None,
        bones: Mapping[str, Sequence[float]] | None = None,
    ) -> dict[str, list[float]]:
        """Clavicle rotations, from anatomy if given, else from the shoulders.

        ``joints`` is the same anatomical mapping ``Rig.compose`` takes, so a
        caller can pass the values the anatomy actually held after clamping.
        """
        if joints is None:
            raw = clavicle_follow(bones)
        else:
            raw = {}
            for side, suffix in (("l", "L"), ("r", "R")):
                axes = joints.get(f"clavicle_{side}") or {}
                sign = 1.0 if side == "l" else -1.0
                raw[f"Clavicle_{suffix}"] = [
                    0.0,
                    sign * float(axes.get("elevation", 0.0)),
                    sign * float(axes.get("protraction", 0.0)),
                ]
        return {
            name: [self.bound(value) for value in angles]
            for name, angles in raw.items()
        }

    def skirt(self, bones: Mapping[str, Sequence[float]] | None) -> dict[str, list[float]]:
        raw = skirt_lag(
            _angles(bones, "Pelvis"),
            (_angles(bones, "Hip_L"), _angles(bones, "Hip_R")),
        )
        return {
            name: [self.bound(value) for value in angles]
            for name, angles in raw.items()
        }

    def attach(
        self,
        solved: RigFrame,
        *,
        joints: Mapping[str, Mapping[str, float]] | None = None,
        bones: Mapping[str, Sequence[float]] | None = None,
    ) -> dict[str, Any]:
        """The ordinary 39-bone payload plus ``detail``.

        ``solved.to_dict()`` is not modified and the input frame is not mutated:
        the detail block is added to a fresh payload, so the current runtime and
        every existing test see exactly what they saw before.
        """
        payload = solved.to_dict()
        source = bones if bones is not None else solved.bones
        detail = {**self.clavicles(joints=joints, bones=source), **self.skirt(source)}
        payload["detail"] = {
            name: [round(value, 2) for value in angles]
            for name, angles in detail.items()
        }
        return payload

    def check(self) -> list[str]:
        """The contract itself: ten additions, the right parents, four per side."""
        problems: list[str] = []
        if len(DETAIL_BONES) != 49:
            problems.append(f"detail contract has {len(DETAIL_BONES)} bones, expected 49")
        if len(set(DETAIL_BONES)) != len(DETAIL_BONES):
            problems.append("detail contract repeats a bone name")
        if set(DETAIL_PARENT) != set(DETAIL_ADDITIONS):
            problems.append("detail parent table does not cover exactly the ten additions")
        for name in DETAIL_ADDITIONS:
            parent = DETAIL_PARENT.get(name)
            if parent not in DETAIL_BONES:
                problems.append(f"{name} names unknown parent {parent!r}")
        for side in ("L", "R"):
            clavicle = f"Clavicle_{side}"
            if DETAIL_PARENT.get(clavicle) != "Chest":
                problems.append(f"{clavicle} does not hang from Chest")
            chain = [f"Skirt_{side}_{segment}" for segment in range(SKIRT_SEGMENTS)]
            if DETAIL_PARENT.get(chain[0]) != "Pelvis":
                problems.append(f"{chain[0]} does not hang from Pelvis")
            for previous, following in zip(chain, chain[1:]):
                if DETAIL_PARENT.get(following) != previous:
                    problems.append(f"{following} is not a child of {previous}")
        return problems
