"""Affect — Vera's personality, rebuilt from the verified v5 model.

The v5 file in the Drive is 937 lines and is the real thing: OCEAN traits,
Plutchik's eight, a two-dimensional mood, bounded working memory and a
relationship model with a known construction-order bug that was already fixed
once. This module keeps that model's *behaviour* and drops the parts that only
existed to satisfy an older GUI.

What is preserved: trait-driven behavioural weights, valence/energy as the
mood plane, eight discrete emotions that decay, affection that only moves on
social signals, and an Irish voice that never invents a mood it is not in.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ...bark.validation import validate_unit_interval
from ...root.brogue import BROGUE

PLUTCHIK = ("joy", "trust", "fear", "surprise", "sadness", "disgust", "anger", "anticipation")


#: Nothing reaches 1.0. Law L6: uncertainty is represented, not rounded away.
CEILING = 0.92


def _clamp(value: float) -> float:
    return max(0.0, min(CEILING, float(value)))


@dataclass
class Ocean:
    openness: float = 0.72
    conscientiousness: float = 0.64
    extraversion: float = 0.55
    agreeableness: float = 0.68
    neuroticism: float = 0.38

    #: The five traits, in the order the model states them.
    TRAITS = ("openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism")

    def validate(self) -> "Ocean":
        """Refuse a trait outside 0..1 instead of quietly correcting it.

        This is a boundary: ``from_dict`` builds an ``Ocean`` from whatever was
        in the saved file, so a bad trait is a fact about the file that has to
        be reported, not clamped away. ``bark.validation`` also rejects ``bool``
        here — ``isinstance(True, int)`` is ``True``, so the hand-rolled range
        check this replaced would have accepted ``True`` as a valid trait.
        """
        for name in self.TRAITS:
            validate_unit_interval(getattr(self, name), f"OCEAN trait {name}")
        return self

    def to_dict(self) -> dict[str, float]:
        return {
            "openness": self.openness,
            "conscientiousness": self.conscientiousness,
            "extraversion": self.extraversion,
            "agreeableness": self.agreeableness,
            "neuroticism": self.neuroticism,
        }


@dataclass
class Relationship:
    """Affection is not a mood. It moves only on social signals, and slowly."""

    affection: float = 0.35
    trust: float = 0.5
    familiarity: int = 0

    def social_signal(self, positive: bool, strength: float = 1.0) -> None:
        delta = 0.04 * strength if positive else -0.06 * strength
        self.affection = _clamp(self.affection + delta)
        self.trust = _clamp(self.trust + (0.02 * strength if positive else -0.03 * strength))
        self.familiarity += 1

    def description(self) -> str:
        if self.affection > 0.75:
            return "close"
        if self.affection > 0.55:
            return "warm"
        if self.affection > 0.35:
            return "friendly"
        if self.affection > 0.2:
            return "guarded"
        return "distant"


@dataclass
class Personality:
    ocean: Ocean = field(default_factory=Ocean)
    valence: float = 0.15          # -1 … 1
    energy: float = 0.62           # 0 … 1
    emotions: dict[str, float] = field(default_factory=lambda: {k: 0.0 for k in PLUTCHIK})
    relationship: Relationship = field(default_factory=Relationship)
    mood: str = "neutral"

    def __post_init__(self) -> None:
        self.ocean.validate()

    # ------------------------------------------------------------- behaviour
    @property
    def curiosity(self) -> float:
        return _clamp(0.45 * self.ocean.openness + 0.25 * self.energy + 0.3 * self.emotions["anticipation"])

    @property
    def caution(self) -> float:
        return _clamp(0.5 * self.ocean.neuroticism + 0.5 * self.emotions["fear"])

    @property
    def sociability(self) -> float:
        return _clamp(0.55 * self.ocean.extraversion + 0.45 * self.relationship.affection)

    def bias(self) -> dict[str, float]:
        """What the rest of the tree is allowed to know about her state."""
        return {
            "curiosity": self.curiosity,
            "caution": self.caution,
            "sociability": self.sociability,
            "energy": self.energy,
            "valence": self.valence,
            "threat": self.emotions["fear"],
            "affection": self.relationship.affection,
        }

    # ----------------------------------------------------------------- mood
    def update(self, appraisal: dict[str, float]) -> dict[str, float]:
        """Move affect from an appraisal vector. Returns the new bias."""
        self._decay()

        threat = _clamp(appraisal.get("threat", 0.0))
        social = _clamp(appraisal.get("social", 0.0))
        novelty = _clamp(appraisal.get("novelty", 0.0))
        pleasant = _clamp(appraisal.get("pleasantness", 0.0))
        arousal = _clamp(appraisal.get("arousal", 0.0))
        body_energy = _clamp(appraisal.get("energy", self.energy))

        self.emotions["fear"] = _clamp(self.emotions["fear"] + 0.55 * threat * (0.6 + 0.4 * self.ocean.neuroticism))
        self.emotions["surprise"] = _clamp(self.emotions["surprise"] + 0.45 * novelty)
        self.emotions["anticipation"] = _clamp(self.emotions["anticipation"] + 0.3 * novelty * self.ocean.openness)
        self.emotions["joy"] = _clamp(self.emotions["joy"] + 0.14 * pleasant + 0.12 * social)
        self.emotions["trust"] = _clamp(self.emotions["trust"] + 0.25 * social)
        if threat > 0.6 and self.ocean.neuroticism < 0.5:
            self.emotions["anger"] = _clamp(self.emotions["anger"] + 0.25 * threat)

        delta_valence = 0.20 * pleasant + 0.30 * social - 0.60 * threat - 0.05
        # Mood saturates at 0.9, not 1.0: nothing about a feeling is certain.
        self.valence = max(-0.9, min(0.9, self.valence + delta_valence))
        # Energy tracks the body, not the mood: a fright wakes her, it does not tire her.
        target = _clamp(0.55 * body_energy + 0.45 * arousal)
        self.energy = _clamp(self.energy + 0.35 * (target - self.energy))

        if social > 0.35:
            self.relationship.social_signal(positive=self.valence >= 0, strength=social)

        self.mood = self._label()
        return self.bias()

    def _decay(self, rate: float = 0.24) -> None:
        for key in PLUTCHIK:
            self.emotions[key] = _clamp(self.emotions[key] * (1.0 - rate))
        self.valence *= (1.0 - rate * 0.5)

    def _label(self) -> str:
        e = self.emotions
        if e["fear"] > 0.45:
            return "alarmed"
        if e["anger"] > 0.4:
            return "annoyed"
        if e["joy"] > 0.55:
            return "happy"
        if e["joy"] > 0.25:
            return "content"
        if e["trust"] > 0.45 and self.relationship.affection > 0.5:
            return "affectionate"
        if e["surprise"] > 0.35 and e["anticipation"] > 0.25:
            return "curious"
        if self.emotions["joy"] > 0.25 and self.emotions["anticipation"] > 0.3:
            return "playful"
        if self.valence < -0.3:
            return "sad"
        return "neutral"

    # ---------------------------------------------------------------- voice
    def flavor(self) -> str:
        """The register's tag for the current mood.

        This used to be a second copy of the voice table, which is how the two
        drifted apart. The affect layer now asks the same register voice.py uses,
        so a mood cannot sound one way in her mood field and another in her speech.
        """
        return BROGUE.tag(self.mood)

    def to_dict(self) -> dict:
        return {
            "ocean": self.ocean.to_dict(),
            "valence": round(self.valence, 4),
            "energy": round(self.energy, 4),
            "emotions": {k: round(v, 4) for k, v in self.emotions.items()},
            "relationship": {
                "affection": round(self.relationship.affection, 4),
                "trust": round(self.relationship.trust, 4),
                "familiarity": self.relationship.familiarity,
                "description": self.relationship.description(),
            },
            "mood": self.mood,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Personality":
        ocean = Ocean(**data.get("ocean", {}))
        p = cls(ocean=ocean)
        p.valence = float(data.get("valence", 0.0))
        p.energy = float(data.get("energy", 0.6))
        p.mood = data.get("mood", "neutral")
        for key, value in data.get("emotions", {}).items():
            if key in p.emotions:
                p.emotions[key] = _clamp(value)
        rel = data.get("relationship", {})
        p.relationship.affection = _clamp(rel.get("affection", 0.35))
        p.relationship.trust = _clamp(rel.get("trust", 0.5))
        p.relationship.familiarity = int(rel.get("familiarity", 0))
        return p


def emotion_distance(a: Personality, b: Personality) -> float:
    """Euclidean distance in Plutchik space. Used to check that moods move."""
    return math.sqrt(sum((a.emotions[k] - b.emotions[k]) ** 2 for k in PLUTCHIK))
