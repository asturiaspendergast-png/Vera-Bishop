"""Expression — voice.

Vera's speech is built from what she actually perceived and how she actually
feels. It never states a fact she has no evidence for: if the only thing she
knows is that something is new, she says that.

The accent is no longer a dictionary in this file. It is `root/brogue.py`, the
layered register that belongs with identity, and this module asks it to colour a
finished sentence. v1's nine tags are preserved there verbatim, so the words she
used to say are still hers; what changed is that the register can now respond to
mood, evidence and restraint instead of appending one fixed line.
"""
from __future__ import annotations

from ...bark.contracts import Intent, PerceptSet
from ...root.brogue import BROGUE, Brogue


class Voice:
    def __init__(self, *, accent: str = "Irish", max_words: int = 26,
                 register: Brogue | None = None, seed: int = 0) -> None:
        self.accent = accent
        self.max_words = max_words
        self.register = register or (BROGUE if accent.strip().lower() == "irish" else Brogue(heritage=accent))
        self.seed = seed

    def _trim(self, text: str) -> str:
        words = text.split()
        if len(words) <= self.max_words:
            return text
        return " ".join(words[: self.max_words]).rstrip(",;:") + "."

    def describe(self, percepts: PerceptSet, affect: dict[str, float]) -> str:
        top = percepts.top(3)
        if not top:
            return "It's quiet in here."
        parts = []
        for percept in top:
            if percept.sense.value == "hearing" and percept.label.startswith("voice:"):
                parts.append(f"I can hear {percept.label.split(':', 1)[1]}")
            elif percept.sense.value == "taste":
                parts.append(f"there's {percept.label.split(':', 1)[1]} on my tongue")
            elif percept.sense.value == "scent":
                parts.append(f"I can smell {percept.label}")
            elif percept.sense.value == "touch":
                parts.append(f"I can feel the {percept.label}")
            else:
                parts.append(f"I can see the {percept.label}")
        if len(parts) == 1:
            body = parts[0]
        else:
            body = ", ".join(parts[:-1]) + " and " + parts[-1]
        # Capitalise only the first character: str.capitalize() would lowercase
        # every proper noun in the sentence.
        return self._trim(body[:1].upper() + body[1:] + ".")

    def say(self, intent: Intent, percepts: PerceptSet, affect: dict[str, float],
            mood: str = "neutral") -> str:
        text = intent.parameters.get("text") if intent.parameters else None
        if not text:
            text = self.describe(percepts, affect)
        # Threat comes from the appraisal vector, so the register yields to
        # evidence about the room rather than to a keyword in the sentence.
        threat = float(affect.get("threat", 0.0) or 0.0)
        return self._trim(self.register.colour(text, mood, seed=self.seed, threat=threat))

    def flavour(self, mood: str) -> str:
        """The register's closing tag on its own, for callers that only want it."""
        return self.register.tag(mood, seed=self.seed)
