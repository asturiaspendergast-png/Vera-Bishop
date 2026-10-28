"""Expression — anatomy.

A body is not a bag of bones that may rotate freely. Every joint has a *kind*:
a hinge that swings one way (elbow, knee), a pivot that spins (forearm), a
ball-and-socket that swings and spins (shoulder, hip), a saddle (thumb), a
condyloid (wrist, knuckles), and a plane joint that only glides (scapula,
subtalar). The kind decides which axes exist; the range decides how far each
axis goes. Asking a hinge to abduct is not a large request, it is a
nonsensical one, so this module refuses it rather than clamping.

Three things follow from that, and all three are deliberate:

* **Her own muscles cannot dislocate her.** A motor command is clamped at the
  limit, and the excess is reported back to the executive as an excursion. The
  joint does not leave its socket because she asked it to; asking is limited by
  the same anatomy that limits the motion.
* **Outside force can.** ``impact()`` is the only path to a dislocation or a
  fracture, and it is the path the world uses when she falls.
* **Damage narrows the range.** A sprained joint keeps a fraction of its arc,
  a dislocated one is locked until it is reduced, and a fractured one is locked
  until it heals. Healing is measured in ticks, so a long run can show a bruise
  fade.

The numbers are approximate adult ranges of motion in degrees. They are not
clinical: they are close enough that an impossible pose looks impossible, and
they are all in one table so they can be argued with in one place.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable

from ...bark.errors import DataContractError


class JointType(str, Enum):
    """What a joint is mechanically allowed to do."""

    HINGE = "hinge"                # one axis: elbow, knee, jaw, toe
    PIVOT = "pivot"                # one axis, axial spin: forearm, neck turn
    BALL_SOCKET = "ball_socket"    # three axes: shoulder, hip, eye
    SADDLE = "saddle"              # two axes at right angles: thumb base
    CONDYLOID = "condyloid"        # two axes, no spin: wrist, knuckle
    PLANE = "plane"                # gliding translation, no rotation: scapula
    FIXED = "fixed"                # fused: skull sutures, pelvis ring


class AxisKind(str, Enum):
    ROTATION = "rotation"
    SLIDE = "slide"


class Severity(str, Enum):
    STRAIN = "strain"
    SPRAIN = "sprain"
    DISLOCATION = "dislocation"
    FRACTURE = "fracture"


#: How many ticks each grade takes to heal, and how much of its arc a joint
#: keeps while hurt. Index 0 is "unhurt" so a grade can be used directly.
SPRAIN_TICKS = (0, 30, 60, 90)
SPRAIN_KEPT = (1.0, 0.75, 0.5, 0.3)
DISLOCATION_TICKS = 12
FRACTURE_TICKS = 240


@dataclass(frozen=True)
class Axis:
    """One degree of freedom, named the way a clinician would name it."""

    name: str
    low: float
    high: float
    kind: AxisKind = AxisKind.ROTATION
    unit: str = "deg"

    def describe(self) -> str:
        return f"{self.name} {self.low:g}..{self.high:g}{self.unit}"


@dataclass(frozen=True)
class Joint:
    """A joint, its axes, and the bone that can show it (if one exists)."""

    name: str
    kind: JointType
    region: str
    axes: tuple[Axis, ...]
    bone: str | None = None
    parent: str | None = None
    #: Degrees past the limit that are absorbed as strain before tissue tears.
    tolerance: float = 6.0
    #: Degrees past the limit at which the joint is considered out of socket.
    dislocation_margin: float = 18.0
    #: Joules the bone tolerates before it breaks. Ligaments are weaker than
    #: bone in a young body, which is why a sprain is the common outcome.
    strength_j: float = 220.0
    note: str = ""

    def axis(self, name: str) -> Axis:
        for candidate in self.axes:
            if candidate.name == name:
                return candidate
        raise DataContractError(
            f"{self.name} is a {self.kind.value} joint and has no {name!r} axis",
            context={"joint": self.name, "axes": [a.name for a in self.axes]},
        )

    def describe(self) -> str:
        bones = f"bone {self.bone}" if self.bone else "no bone"
        return f"{self.name} ({self.kind.value}, {bones}): " + ", ".join(a.describe() for a in self.axes)


@dataclass(frozen=True)
class Excursion:
    """A command that went past a limit. Reported, never silently swallowed."""

    joint: str
    axis: str
    requested: float
    limit: float
    excess: float
    severity: Severity

    def to_dict(self) -> dict[str, object]:
        return {
            "joint": self.joint,
            "axis": self.axis,
            "requested": round(self.requested, 3),
            "limit": round(self.limit, 3),
            "excess": round(self.excess, 3),
            "severity": self.severity.value,
        }

    def describe(self) -> str:
        return (
            f"{self.joint}.{self.axis} asked for {self.requested:g}, limit {self.limit:g} "
            f"({self.severity.value} by {self.excess:g})"
        )


@dataclass
class Injury:
    """Damage. ``healed_at`` is a schedule; ``healed`` is a fact about the clock.

    Conflating the two is tempting and wrong: a sprain created at tick 0 with a
    heal tick of 30 is not healed at tick 0, it is *scheduled*. The distinction
    decides whether pain, narrowing and locking apply on the tick the injury
    happens, which is the only tick that matters for a limp.
    """

    joint: str
    severity: Severity
    tick: int
    grade: int = 1
    healed_at: int | None = None
    healed: bool = False
    note: str = ""

    def describe(self) -> str:
        when = f"heals at tick {self.healed_at}" if self.healed_at is not None else "unresolved"
        state = "healed" if self.healed else "active"
        return (f"{self.severity.value} grade {self.grade} of {self.joint} "
                f"(tick {self.tick}, {when}, {state})")

    def to_dict(self) -> dict[str, object]:
        return {
            "joint": self.joint,
            "severity": self.severity.value,
            "grade": self.grade,
            "tick": self.tick,
            "healed_at": self.healed_at,
            "healed": self.healed,
            "note": self.note,
        }


@dataclass
class Validation:
    """The answer to a motor command: what she can do, and what she asked for."""

    pose: dict[str, dict[str, float]] = field(default_factory=dict)
    excursions: list[Excursion] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.excursions and not self.refused

    def notes(self) -> list[str]:
        return [e.describe() for e in self.excursions] + self.refused


def _axis(name: str, low: float, high: float, kind: AxisKind = AxisKind.ROTATION) -> Axis:
    return Axis(name=name, low=low, high=high, kind=kind)


def _mirrored() -> tuple[list[Joint], list[Joint]]:
    """The joints that exist twice, once per side. Written once, mirrored."""

    left: list[Joint] = []
    right: list[Joint] = []

    for side, bucket, suffix in (("l", left, "_L"), ("r", right, "_R")):
        bucket.extend(
            [
                Joint(
                    f"shoulder_{side}", JointType.BALL_SOCKET, "arm",
                    (_axis("flexion", -45.0, 180.0), _axis("abduction", -20.0, 180.0),
                     _axis("rotation", -90.0, 90.0)),
                    bone=f"Shoulder{suffix}", parent="thoracic",
                ),
                Joint(
                    f"elbow_{side}", JointType.HINGE, "arm",
                    (_axis("flexion", 0.0, 150.0),),
                    bone=f"Elbow{suffix}", parent=f"shoulder_{side}", strength_j=180.0,
                ),
                Joint(
                    f"forearm_{side}", JointType.PIVOT, "arm",
                    (_axis("pronation", -80.0, 85.0),),
                    bone=f"Hand{suffix}", parent=f"elbow_{side}", note="shares the hand bone",
                ),
                Joint(
                    f"wrist_{side}", JointType.CONDYLOID, "arm",
                    (_axis("flexion", -70.0, 80.0), _axis("deviation", -20.0, 35.0)),
                    bone=f"Hand{suffix}", parent=f"forearm_{side}",
                    note="shares the hand bone",
                ),
                Joint(
                    f"thumb_cmc_{side}", JointType.SADDLE, "hand",
                    (_axis("flexion", -10.0, 55.0), _axis("abduction", 0.0, 50.0)),
                    bone=f"Thumb{suffix}", parent=f"wrist_{side}", strength_j=90.0,
                ),
                Joint(
                    f"hip_{side}", JointType.BALL_SOCKET, "leg",
                    (_axis("flexion", -30.0, 120.0), _axis("abduction", -30.0, 45.0),
                     _axis("rotation", -40.0, 40.0)),
                    bone=f"Hip{suffix}", parent="pelvis", strength_j=380.0,
                ),
                Joint(
                    f"knee_{side}", JointType.HINGE, "leg",
                    (_axis("flexion", -5.0, 140.0),),
                    bone=f"Knee{suffix}", parent=f"hip_{side}", strength_j=320.0,
                ),
                Joint(
                    f"ankle_{side}", JointType.HINGE, "leg",
                    (_axis("flexion", -20.0, 45.0),),
                    bone=f"Ankle{suffix}", parent=f"knee_{side}", strength_j=260.0,
                ),
                Joint(
                    f"subtalar_{side}", JointType.PLANE, "leg",
                    (_axis("inversion", -20.0, 30.0), _axis("eversion", -15.0, 20.0)),
                    bone=f"Foot{suffix}", parent=f"ankle_{side}", note="shares the foot bone",
                ),
                Joint(
                    f"toe_{side}", JointType.HINGE, "leg",
                    (_axis("flexion", 0.0, 60.0),),
                    bone=f"Foot{suffix}", parent=f"subtalar_{side}", note="shares the foot bone",
                ),
            ]
        )
        for digit in range(4):
            bucket.extend(
                [
                    Joint(
                        f"mcp_{side}_{digit}", JointType.CONDYLOID, "hand",
                        (_axis("flexion", -20.0, 90.0), _axis("abduction", -15.0, 15.0)),
                        bone=f"Finger{suffix}_{digit}", parent=f"wrist_{side}",
                        strength_j=70.0,
                    ),
                    Joint(
                        f"pip_{side}_{digit}", JointType.HINGE, "hand",
                        (_axis("flexion", 0.0, 100.0),),
                        parent=f"mcp_{side}_{digit}", strength_j=45.0,
                        note="no bone of its own; folded into the finger bone",
                    ),
                    Joint(
                        f"dip_{side}_{digit}", JointType.HINGE, "hand",
                        (_axis("flexion", 0.0, 70.0),),
                        parent=f"pip_{side}_{digit}", strength_j=40.0,
                        note="no bone of its own; folded into the finger bone",
                    ),
                ]
            )
        bucket.append(
            Joint(
                f"clavicle_{side}", JointType.PLANE, "torso",
                (_axis("elevation", -10.0, 25.0), _axis("protraction", -15.0, 20.0)),
                bone=f"Shoulder{suffix}", parent="thoracic",
                note="glides; shares the shoulder bone",
            )
        )
    return left, right


def default_joints() -> tuple[Joint, ...]:
    """The whole skeleton, in one table, so it can be argued with in one place."""

    left, right = _mirrored()
    spine_and_head = [
        Joint("pelvis", JointType.BALL_SOCKET, "torso",
              (_axis("tilt", -15.0, 15.0), _axis("twist", -10.0, 10.0)),
              bone="Pelvis", strength_j=520.0),
        Joint("lumbar", JointType.BALL_SOCKET, "torso",
              (_axis("flexion", -20.0, 40.0), _axis("lateral", -25.0, 25.0),
               _axis("twist", -15.0, 15.0)),
              bone="Spine", parent="pelvis"),
        Joint("thoracic", JointType.BALL_SOCKET, "torso",
              (_axis("flexion", -15.0, 25.0), _axis("lateral", -20.0, 20.0),
               _axis("twist", -20.0, 20.0)),
              bone="Chest", parent="lumbar"),
        Joint("neck", JointType.BALL_SOCKET, "head",
              (_axis("flexion", -45.0, 45.0), _axis("lateral", -45.0, 45.0),
               _axis("twist", -70.0, 70.0)),
              bone="Neck", parent="thoracic", strength_j=150.0),
        Joint("head", JointType.CONDYLOID, "head",
              (_axis("flexion", -30.0, 30.0), _axis("twist", -30.0, 30.0)),
              bone="Head", parent="neck", note="occipitoatlantal, small on purpose"),
        Joint("jaw", JointType.HINGE, "head",
              (_axis("open", 0.0, 45.0), _axis("protrusion", -4.0, 8.0, AxisKind.SLIDE)),
              bone="Jaw", parent="head", strength_j=120.0),
        Joint("eye_l", JointType.BALL_SOCKET, "head",
              (_axis("yaw", -35.0, 35.0), _axis("pitch", -30.0, 25.0)),
              bone="Eye_L", parent="head", tolerance=2.0, note="gaze; blink rides this bone's scale"),
        Joint("eye_r", JointType.BALL_SOCKET, "head",
              (_axis("yaw", -35.0, 35.0), _axis("pitch", -30.0, 25.0)),
              bone="Eye_R", parent="head", tolerance=2.0, note="gaze; blink rides this bone's scale"),
        Joint("brow_l", JointType.PLANE, "face",
              (_axis("raise", -6.0, 14.0, AxisKind.SLIDE),),
              bone="Brow_L", parent="head", tolerance=1.0),
        Joint("brow_r", JointType.PLANE, "face",
              (_axis("raise", -6.0, 14.0, AxisKind.SLIDE),),
              bone="Brow_R", parent="head", tolerance=1.0),
        Joint("mouth_l", JointType.PLANE, "face",
              (_axis("pull", -8.0, 12.0, AxisKind.SLIDE),),
              bone="Mouth_L", parent="head", tolerance=1.0),
        Joint("mouth_r", JointType.PLANE, "face",
              (_axis("pull", -8.0, 12.0, AxisKind.SLIDE),),
              bone="Mouth_R", parent="head", tolerance=1.0),
    ]
    return tuple(spine_and_head + left + right)


class Anatomy:
    """The body's limits, its damage, and the record of both."""

    def __init__(self, joints: Iterable[Joint] | None = None) -> None:
        table = tuple(joints) if joints is not None else default_joints()
        self.joints: dict[str, Joint] = {}
        for joint in table:
            if joint.name in self.joints:
                raise DataContractError(f"duplicate joint {joint.name!r}")
            self.joints[joint.name] = joint
        self.injuries: list[Injury] = []
        self.excursions: list[Excursion] = []
        self.tick: int = 0

    # ------------------------------------------------------------- inspection
    def joint(self, name: str) -> Joint:
        if name not in self.joints:
            raise DataContractError(f"no such joint {name!r}", context={"joint": name})
        return self.joints[name]

    def by_region(self, region: str) -> list[Joint]:
        return [j for j in self.joints.values() if j.region == region]

    def coverage(self) -> dict[str, object]:
        """How much of this skeleton a rig can actually show."""
        boned = [j for j in self.joints.values() if j.bone]
        return {
            "joints": len(self.joints),
            "with_bone": len(boned),
            "intent_only": len(self.joints) - len(boned),
            "bones": sorted({j.bone for j in boned if j.bone}),
            "kinds": {kind.value: sum(1 for j in self.joints.values() if j.kind is kind)
                      for kind in JointType},
        }

    def limitations(self) -> list[str]:
        return [f"{j.name}: {j.note}" for j in self.joints.values() if j.note]

    # --------------------------------------------------------------- damage
    def active(self, severity: Severity | None = None) -> list[Injury]:
        return [
            i for i in self.injuries
            if not i.healed and (severity is None or i.severity is severity)
        ]

    def injury_for(self, joint: str) -> Injury | None:
        for injury in self.active():
            if injury.joint == joint:
                return injury
        return None

    @property
    def locked(self) -> set[str]:
        """Joints that cannot move at all right now."""
        return {
            i.joint for i in self.active()
            if i.severity in (Severity.DISLOCATION, Severity.FRACTURE)
        }

    @property
    def pain(self) -> float:
        """0..1, from what is actually damaged. Pain never invents itself."""
        total = 0.0
        for injury in self.active():
            weight = {
                Severity.STRAIN: 0.08,
                Severity.SPRAIN: 0.18,
                Severity.DISLOCATION: 0.38,
                Severity.FRACTURE: 0.55,
            }[injury.severity]
            total += weight * (0.6 + 0.2 * injury.grade)
        return min(1.0, total)

    def range_for(self, joint: str, axis: str) -> tuple[float, float]:
        """The arc available *now*: anatomy minus damage."""
        spec = self.joint(joint)
        base = spec.axis(axis)
        injury = self.injury_for(joint)
        if injury is None:
            return base.low, base.high
        if injury.severity is Severity.DISLOCATION or injury.severity is Severity.FRACTURE:
            return 0.0, 0.0
        kept = SPRAIN_KEPT[min(len(SPRAIN_KEPT) - 1, injury.grade)]
        centre = (base.low + base.high) / 2.0
        half = (base.high - base.low) / 2.0 * kept
        return round(centre - half, 3), round(centre + half, 3)

    # ------------------------------------------------------------ validation
    def validate(self, command: dict[str, dict[str, float]], *, record: bool = True) -> Validation:
        """Clamp a motor command to what the body can do, and say what was cut.

        A hinge asked to abduct is a contract error, not a wide stretch: the
        axis does not exist, so the command is refused outright. A hinge asked
        for 200 degrees of flexion is a real request that the body stops at its
        limit, and the excess is recorded so the executive can learn not to ask.
        """
        result = Validation()
        for name, axes in command.items():
            joint = self.joint(name)
            cleaned: dict[str, float] = {}
            for axis_name, requested in axes.items():
                requested = float(requested)
                spec = joint.axis(axis_name)  # raises if the axis is impossible
                low, high = self.range_for(name, axis_name)
                already = self.injury_for(name)
                if already and already.severity is Severity.FRACTURE:
                    # A broken bone does not accept the movement at all.
                    result.refused.append(f"{name}.{axis_name}: fractured, held at 0")
                    cleaned[axis_name] = 0.0
                    continue
                if spec.kind is AxisKind.SLIDE and spec.unit != "deg":
                    low, high = spec.low, spec.high
                value = min(high, max(low, requested))
                cleaned[axis_name] = round(value, 3)
                excess = requested - value
                if abs(excess) <= 1e-9:
                    continue
                if abs(excess) <= joint.tolerance:
                    severity = Severity.STRAIN
                elif abs(excess) <= joint.dislocation_margin:
                    severity = Severity.SPRAIN
                else:
                    severity = Severity.SPRAIN
                    result.refused.append(
                        f"{name}.{axis_name}: {requested:g} is past the joint's margin, "
                        f"refused rather than torn"
                    )
                excursion = Excursion(
                    joint=name, axis=axis_name, requested=requested,
                    limit=value, excess=excess, severity=severity,
                )
                result.excursions.append(excursion)
                if record:
                    self.excursions.append(excursion)
            if cleaned:
                result.pose[name] = cleaned
        if len(self.excursions) > 500:
            self.excursions = self.excursions[-500:]
        return result

    def hold(self, command: dict[str, dict[str, float]]) -> Validation:
        """Validate without recording: used for poses a rig invents each tick."""
        return self.validate(command, record=False)

    # ---------------------------------------------------------------- damage
    def sprain(self, joint: str, *, grade: int = 1, tick: int | None = None) -> Injury:
        tick = self.tick if tick is None else tick
        grade = max(1, min(3, int(grade)))
        injury = Injury(joint=joint, severity=Severity.SPRAIN, tick=tick, grade=grade,
                        healed_at=tick + SPRAIN_TICKS[grade])
        self.injuries.append(injury)
        return injury

    def dislocate(self, joint: str, *, tick: int | None = None, note: str = "") -> Injury:
        tick = self.tick if tick is None else tick
        self.joint(joint)
        injury = Injury(joint=joint, severity=Severity.DISLOCATION, tick=tick, grade=2,
                        note=note or "out of socket; needs reduction")
        self.injuries.append(injury)
        return injury

    def fracture(self, joint: str, *, tick: int | None = None, note: str = "") -> Injury:
        tick = self.tick if tick is None else tick
        self.joint(joint)
        injury = Injury(joint=joint, severity=Severity.FRACTURE, tick=tick, grade=3,
                        healed_at=tick + FRACTURE_TICKS, note=note or "broken; locked until union")
        self.injuries.append(injury)
        return injury

    def reduce(self, joint: str, *, tick: int | None = None) -> Injury | None:
        """Put a dislocated joint back. Still hurts, still needs time."""
        tick = self.tick if tick is None else tick
        injury = self.injury_for(joint)
        if injury is None or injury.severity is not Severity.DISLOCATION:
            return None
        injury.severity = Severity.SPRAIN
        injury.grade = 3
        injury.healed_at = tick + DISLOCATION_TICKS
        injury.note = "reduced"
        return injury

    def impact(self, joint: str, joules: float, *, tick: int | None = None) -> Injury | None:
        """Outside force. This, not her muscles, is what breaks her.

        Ligaments fail before bone in most young bodies, so the ordering is
        sprain, then dislocation, then fracture at the joint's strength.
        """
        tick = self.tick if tick is None else tick
        spec = self.joint(joint)
        joules = max(0.0, float(joules))
        if joules <= 0.0:
            return None
        if joules >= spec.strength_j:
            return self.fracture(joint, tick=tick, note=f"{joules:.0f} J impact")
        if joules >= spec.strength_j * 0.55:
            return self.dislocate(joint, tick=tick, note=f"{joules:.0f} J impact")
        if joules >= spec.strength_j * 0.2:
            grade = 1 if joules < spec.strength_j * 0.35 else 2
            return self.sprain(joint, grade=grade, tick=tick)
        return None

    def fall(self, energy: float, *, tick: int | None = None) -> list[Injury]:
        """A fall lands on the wrists and the knees before anything else."""
        tick = self.tick if tick is None else tick
        hurt: list[Injury] = []
        for joint, share in (("wrist_l", 0.34), ("wrist_r", 0.30), ("knee_l", 0.22),
                             ("knee_r", 0.22), ("ankle_l", 0.16), ("ankle_r", 0.16)):
            injury = self.impact(joint, energy * share, tick=tick)
            if injury is not None:
                hurt.append(injury)
        return hurt

    def advance(self, tick: int | None = None) -> list[Injury]:
        """Heal what has had its time. Returns the injuries that closed."""
        self.tick = self.tick + 1 if tick is None else tick
        closed: list[Injury] = []
        for injury in self.injuries:
            if injury.healed:
                continue
            if injury.healed_at is not None and self.tick >= injury.healed_at:
                injury.healed = True
                closed.append(injury)
        return closed

    # ----------------------------------------------------------------- report
    def report(self) -> dict[str, object]:
        active = self.active()
        return {
            "joints": len(self.joints),
            "pain": round(self.pain, 3),
            "locked": sorted(self.locked),
            "injuries": [i.to_dict() for i in active],
            "excursions": [e.to_dict() for e in self.excursions[-8:]],
        }
