"""Cognition — appraisal.

Percepts do not carry emotion. Appraisal is the step that decides what the
percept means *to her*: is it a threat, is it social, is it new, does it feel
good. Only after this does the affect branch move.

Distance matters and is handled here, not in the senses. A knife across the
room is a fact; a knife in her hand is an emergency. The senses report what is
there; appraisal decides how much it should cost her.
"""
from __future__ import annotations

from typing import Iterable

from ...bark.contracts import Percept

THREAT_WORDS = (
    "sharp", "fire", "smoke", "growl", "shout", "crash", "alarm", "danger",
    "cold", "dark", "fall", "break", "hit", "edge", "cliff",
)
#: A lamp is bright, not joyful. Only things with actual valence belong here.
PLEASANT_WORDS = ("sweet", "voice:Tom", "voice:friend", "tea", "bread", "cat", "music")
SOCIAL_WORDS = ("voice:",)


def _proximity(percept: Percept, observer: tuple[float, float] | None) -> float:
    """1.0 at contact, 0.0 at eight units or more."""
    if observer is None or percept.spatial is None:
        return 0.6
    dist = ((percept.spatial[0] - observer[0]) ** 2 + (percept.spatial[1] - observer[1]) ** 2) ** 0.5
    return max(0.0, min(1.0, 1.0 - dist / 8.0))


def appraise(
    percepts: Iterable[Percept],
    *,
    body_energy: float = 1.0,
    observer: tuple[float, float] | None = None,
    exposure: dict[str, float] | None = None,
) -> dict[str, float]:
    """Return the appraisal vector. Every value is bounded to 0..1."""
    percepts = list(percepts)
    if not percepts:
        return {
            "threat": 0.0, "social": 0.0, "novelty": 0.0, "pleasantness": 0.0,
            "arousal": 0.1, "urgency": 0.0, "energy": max(0.0, min(1.0, body_energy)),
        }

    def _match(p: Percept, words) -> bool:
        label = p.label.lower()
        return any(w in label for w in words)

    exposure = exposure or {}

    def _weighted(p: Percept, *, habituate: bool) -> float:
        base = p.salience * (0.35 + 0.65 * _proximity(p, observer))
        if not habituate:
            return base
        # Habituation applies to startle, not to fondness. The tenth tick of the
        # same knife matters less than the first; the cat is still the cat.
        # The floor stops a familiar thing from becoming invisible.
        seen = exposure.get(p.label, 0.0)
        return base * max(0.35, 1.0 / (1.0 + 0.55 * seen))

    threat = max((_weighted(p, habituate=True) for p in percepts if _match(p, THREAT_WORDS)), default=0.0)
    social = max((_weighted(p, habituate=False) for p in percepts if _match(p, SOCIAL_WORDS)), default=0.0)
    pleasant = max((_weighted(p, habituate=False) for p in percepts if _match(p, PLEASANT_WORDS)), default=0.0)
    novelty = max(p.novelty for p in percepts)
    loud = max(
        (p.features.get("loudness", 0.0) for p in percepts if p.features.get("loudness")),
        default=0.0,
    )

    arousal = min(1.0, 0.15 + 0.55 * threat + 0.3 * novelty + 0.25 * loud)
    urgency = min(1.0, 0.7 * threat + 0.3 * max(0.0, 1.0 - body_energy))
    return {
        "threat": threat,
        "social": social,
        "novelty": novelty,
        "pleasantness": pleasant,
        "arousal": arousal,
        "urgency": urgency,
        "energy": max(0.0, min(1.0, body_energy)),
    }
