"""Expression — the face.

Emotion is not a smile texture. It is a set of muscles, and the muscles are
named in the Facial Action Coding System: AU1 raises the inner brow, AU4 pulls
the brows together, AU6 lifts the cheek, AU12 pulls the lip corner, AU45 closes
the eye. A FACS expression is a vector of intensities over those units, which
means two things this tree cares about:

* it can be *derived* from Vera's own state instead of being picked from a
  menu of portraits, and
* it can be handed to a rig as numbers, so the same expression works on any
  face that maps the same units.

Nothing here decides how she feels. Affect does that. This module only answers
"what does that feeling do to the twenty muscles of a face", plus the two
things a face does on its own: blink, and move with speech.

Blinking is deterministic. The interval comes from a small linear congruential
generator seeded at construction, not from the clock, so a replay of the same
run produces the same blinks — the same rule the thought lattice follows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from ...bark.errors import DataContractError


class AU(str, Enum):
    """The action units this face can produce, by FACS number."""

    INNER_BROW = "AU1"        # frontalis, inner: worry, grief
    OUTER_BROW = "AU2"        # frontalis, outer: surprise, attention
    BROW_LOWER = "AU4"        # corrugator: anger, concentration, pain
    LID_RAISE = "AU5"         # levator palpebrae: fear, startle
    CHEEK_RAISE = "AU6"       # orbicularis oculi, outer: genuine smile
    LID_TIGHTEN = "AU7"       # orbicularis oculi, inner: squint
    NOSE_WRINKLE = "AU9"      # levator labii superioris: disgust
    LIP_CORNER_PULL = "AU12"  # zygomatic: the smile muscle
    LIP_CORNER_DOWN = "AU15"  # depressor anguli oris: sadness
    CHIN_RAISE = "AU17"       # mentalis: doubt, chin up
    LIP_STRETCH = "AU20"      # risorius: fear stretch
    LIP_TIGHTEN = "AU23"      # orbicularis oris: pressed lips
    LIPS_PART = "AU25"        # lips separate
    JAW_DROP = "AU26"         # masseter relaxation: mouth open
    BLINK = "AU45"            # eyelid closure
    GAZE_SIDE = "AU61"        # eyes turn left/right
    GAZE_VERTICAL = "AU62"    # eyes up/down


NAMES: dict[AU, str] = {
    AU.INNER_BROW: "inner brow raise",
    AU.OUTER_BROW: "outer brow raise",
    AU.BROW_LOWER: "brow lower",
    AU.LID_RAISE: "upper lid raise",
    AU.CHEEK_RAISE: "cheek raise",
    AU.LID_TIGHTEN: "lid tightener",
    AU.NOSE_WRINKLE: "nose wrinkle",
    AU.LIP_CORNER_PULL: "lip corner pull",
    AU.LIP_CORNER_DOWN: "lip corner down",
    AU.CHIN_RAISE: "chin raise",
    AU.LIP_STRETCH: "lip stretch",
    AU.LIP_TIGHTEN: "lip tighten",
    AU.LIPS_PART: "lips part",
    AU.JAW_DROP: "jaw drop",
    AU.BLINK: "blink",
    AU.GAZE_SIDE: "gaze side",
    AU.GAZE_VERTICAL: "gaze vertical",
}


def _unit(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


@dataclass
class Expression:
    """One face at one instant: action unit → intensity in 0..1."""

    units: dict[AU, float] = field(default_factory=dict)

    def set(self, unit: AU, value: float) -> "Expression":
        self.units[unit] = _unit(value)
        return self

    def add(self, unit: AU, value: float) -> "Expression":
        self.units[unit] = _unit(self.units.get(unit, 0.0) + value)
        return self

    def get(self, unit: AU) -> float:
        return self.units.get(unit, 0.0)

    def merge_max(self, other: "Expression") -> "Expression":
        merged = Expression(dict(self.units))
        for unit, value in other.units.items():
            merged.units[unit] = max(merged.units.get(unit, 0.0), value)
        return merged

    def dominant(self) -> tuple[AU, float] | None:
        if not self.units:
            return None
        unit = max(self.units, key=lambda u: self.units[u])
        return unit, self.units[unit]

    def describe(self, threshold: float = 0.12) -> str:
        active = sorted(
            ((u, v) for u, v in self.units.items() if v >= threshold),
            key=lambda pair: -pair[1],
        )
        if not active:
            return "neutral"
        return ", ".join(f"{NAMES[u]} {v:.2f}" for u, v in active[:4])

    def to_dict(self) -> dict[str, float]:
        return {unit.value: round(value, 3) for unit, value in sorted(
            self.units.items(), key=lambda pair: pair[0].value)}


#: Which units each emotion tends to recruit, and how strongly. These are
#: prototypes, not laws: every value is scaled by that emotion's intensity.
PROTOTYPES: dict[str, dict[AU, float]] = {
    "joy": {AU.LIP_CORNER_PULL: 0.75, AU.CHEEK_RAISE: 0.55, AU.LID_TIGHTEN: 0.2},
    "trust": {AU.LIP_CORNER_PULL: 0.3, AU.CHEEK_RAISE: 0.15, AU.LIPS_PART: 0.05},
    "fear": {AU.LID_RAISE: 0.75, AU.INNER_BROW: 0.8, AU.LIP_STRETCH: 0.45, AU.LIPS_PART: 0.2},
    "surprise": {AU.OUTER_BROW: 0.9, AU.INNER_BROW: 0.45, AU.JAW_DROP: 0.5, AU.LID_RAISE: 0.5},
    "sadness": {AU.LIP_CORNER_DOWN: 0.6, AU.INNER_BROW: 0.55, AU.CHIN_RAISE: 0.2},
    "disgust": {AU.NOSE_WRINKLE: 0.8, AU.LIP_CORNER_DOWN: 0.3, AU.BROW_LOWER: 0.35},
    "anger": {AU.BROW_LOWER: 0.85, AU.LIP_TIGHTEN: 0.6, AU.NOSE_WRINKLE: 0.25, AU.LID_TIGHTEN: 0.35},
    "anticipation": {AU.OUTER_BROW: 0.3, AU.LIPS_PART: 0.2, AU.CHEEK_RAISE: 0.1},
}


def prototype(emotions: dict[str, float]) -> Expression:
    """Turn the eight Plutchik intensities into one face."""
    face = Expression()
    for name, weights in PROTOTYPES.items():
        intensity = _unit(emotions.get(name, 0.0))
        if intensity <= 0.0:
            continue
        for unit, weight in weights.items():
            face.add(unit, weight * intensity)
    return face


#: Mouth openness by character class. Speech is read, not simulated: the rig
#: opens on vowels and closes on plosives, which is most of what a viewer sees.
OPENNESS: dict[str, float] = {
    "a": 0.85, "á": 0.85, "e": 0.55, "é": 0.55, "i": 0.3, "í": 0.3,
    "o": 0.75, "ó": 0.75, "u": 0.45, "ú": 0.45,
    "p": 0.02, "b": 0.04, "m": 0.03,
    "f": 0.12, "v": 0.12, "s": 0.1, "z": 0.1, "t": 0.14, "d": 0.14,
    "k": 0.16, "g": 0.16, "h": 0.25, "r": 0.3, "l": 0.25, "n": 0.1,
}
DEFAULT_OPENNESS = 0.22


def mouth_openness(text: str, phase: int) -> float:
    """How far the jaw is open at a point in an utterance, in 0..1."""
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return 0.0
    index = phase % len(letters)
    letter = letters[index]
    value = OPENNESS.get(letter, DEFAULT_OPENNESS)
    if index + 1 < len(letters):
        # Co-articulation: the next shape pulls the current one a third of the way.
        value = 0.68 * value + 0.32 * OPENNESS.get(letters[index + 1], DEFAULT_OPENNESS)
    return _unit(value)


class FaceDriver:
    """Turns affect, damage and speech into action units, one frame at a time."""

    def __init__(self, *, seed: int = 0x5EED, blink_period: int = 11) -> None:
        self.state = seed & 0xFFFFFFFF
        self.blink_period = max(3, int(blink_period))
        self.tick = 0
        self._speech_phase = 0
        self._last_expression = Expression()

    # ------------------------------------------------------------- blinking
    def _draw(self) -> float:
        """A deterministic 0..1 draw: replays blink in the same places."""
        self.state = (1103515245 * self.state + 12345) & 0x7FFFFFFF
        return self.state / 0x7FFFFFFF

    def _blink_interval(self, energy: float) -> int:
        fast = 1.0 - _unit(energy) * 0.35
        return max(4, int(round(self.blink_period * fast * (0.8 + 0.4 * self._draw()))))

    def blink(self, tick: int, energy: float = 0.6) -> float:
        """1.0 while the lid is shut, and a decaying tail just after."""
        interval = self._blink_interval(energy)
        phase = tick % interval
        if phase == 0:
            return 1.0
        if phase == 1:
            return 0.55
        if phase == 2:
            return 0.15
        return 0.0

    # ------------------------------------------------------------ expression
    def express(
        self,
        *,
        emotions: dict[str, float] | None = None,
        valence: float = 0.0,
        energy: float = 0.6,
        pain: float = 0.0,
        focus: str | None = None,
        speaking_text: str = "",
        tick: int | None = None,
        arousal: float = 0.3,
    ) -> Expression:
        """Sample the face. The only inputs are things Vera already knows."""
        self.tick = self.tick + 1 if tick is None else int(tick)
        face = prototype(emotions or {})

        # Valence adds a quiet baseline: she is not blank when nothing happens.
        if valence > 0.0:
            face.add(AU.LIP_CORNER_PULL, 0.28 * _unit(valence))
            face.add(AU.CHEEK_RAISE, 0.12 * _unit(valence))
        elif valence < 0.0:
            face.add(AU.LIP_CORNER_DOWN, 0.24 * _unit(-valence))

        # Pain is not an emotion and outranks one: it recruits its own set.
        if pain > 0.0:
            face.add(AU.LID_TIGHTEN, 0.65 * _unit(pain))
            face.add(AU.BROW_LOWER, 0.5 * _unit(pain))
            face.add(AU.LIP_TIGHTEN, 0.45 * _unit(pain))
            face.add(AU.INNER_BROW, 0.3 * _unit(pain))

        # Gaze follows what she is attending to; without a target it drifts
        # toward the listener and slightly down, which is what a resting face does.
        side = 0.0 if focus is None else max(-1.0, min(1.0, (self._draw() - 0.5) * 0.35))
        face.set(AU.GAZE_SIDE, side)
        face.set(AU.GAZE_VERTICAL, -0.08 + 0.12 * _unit(arousal))

        if speaking_text:
            openness = mouth_openness(speaking_text, self._speech_phase)
            self._speech_phase += 1
            face.add(AU.JAW_DROP, openness)
            face.add(AU.LIPS_PART, openness * 0.8)
        else:
            self._speech_phase = 0

        blink = self.blink(self.tick, energy)
        if blink > 0.0:
            face.set(AU.BLINK, blink)
            # A blink suppresses the lid raisers: the eye cannot be wide and shut.
            face.units[AU.LID_RAISE] = 0.0

        self._last_expression = face
        return face

    # ----------------------------------------------------------------- report
    @property
    def last(self) -> Expression:
        return self._last_expression

    def validate(self, expression: Expression) -> Expression:
        """Reject units this face does not have, rather than ignoring them."""
        unknown = [u for u in expression.units if not isinstance(u, AU)]
        if unknown:
            raise DataContractError("unknown action units", context={"units": [str(u) for u in unknown]})
        return expression
