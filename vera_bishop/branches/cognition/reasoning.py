"""Cognition — inspectable forward reasoning (module 077).

The recovered 077 had one method and a comment: "start with explicit,
inspectable rules; model calls can be added later", but it returned no
conclusion for any facts. This implements the explicit rule engine that comment
describes.

Facts are string literals. A rule is a finite set of premises and one
conclusion, with a confidence multiplier. Derivation is a bounded fixed point;
the confidence of a derived fact is the weakest premise times the rule's own
confidence. Nothing is probabilistic and nothing consults a model.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

VERSION = 1


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def _literal(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("a fact must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class Rule:
    name: str
    premises: tuple[str, ...]
    conclusion: str
    confidence: float = 1.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "name", _literal(self.name))
        premises = tuple(dict.fromkeys(_literal(p) for p in self.premises))
        if not premises:
            raise ValueError("a rule needs at least one premise")
        object.__setattr__(self, "premises", premises)
        object.__setattr__(self, "conclusion", _literal(self.conclusion))
        object.__setattr__(self, "confidence", _clamp(self.confidence))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "premises": list(self.premises),
            "conclusion": self.conclusion,
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Rule":
        return cls(
            name=data["name"],
            premises=tuple(data.get("premises", ())),
            conclusion=data["conclusion"],
            confidence=float(data.get("confidence", 1.0)),
        )


@dataclass(frozen=True)
class Inference:
    conclusion: str | None
    confidence: float
    evidence: tuple[str, ...] = field(default_factory=tuple)
    fired: tuple[str, ...] = field(default_factory=tuple)
    conflicts: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "confidence", _clamp(self.confidence))
        object.__setattr__(self, "evidence", tuple(str(e) for e in self.evidence))
        object.__setattr__(self, "fired", tuple(str(f) for f in self.fired))
        object.__setattr__(self, "conflicts", tuple(tuple(c) for c in self.conflicts))

    def to_dict(self) -> dict[str, Any]:
        return {
            "conclusion": self.conclusion,
            "confidence": self.confidence,
            "evidence": list(self.evidence),
            "fired": list(self.fired),
            "conflicts": [list(c) for c in self.conflicts],
        }


class Reasoner:
    """A deterministic, bounded forward-chaining rule engine."""

    def __init__(self, rules: Iterable[Rule] | None = None, *,
                 max_iterations: int = 32) -> None:
        if max_iterations < 1:
            raise ValueError("max_iterations must be >= 1")
        self.rules: list[Rule] = list(rules or ())
        self.max_iterations = int(max_iterations)

    def add_rule(self, rule: Rule) -> Rule:
        if not isinstance(rule, Rule):
            raise TypeError("rule must be a Rule")
        if any(existing.name == rule.name for existing in self.rules):
            raise ValueError(f"duplicate rule name: {rule.name}")
        self.rules.append(rule)
        return rule

    @staticmethod
    def _normalise_facts(facts: Iterable[str] | Mapping[str, bool | float]) -> dict[str, float]:
        if isinstance(facts, Mapping):
            known: dict[str, float] = {}
            for literal, truth in facts.items():
                if truth:
                    known[_literal(literal)] = _clamp(
                        float(truth) if isinstance(truth, (int, float)) else 1.0
                    )
            return known
        known = {}
        for literal in facts:
            known[_literal(literal)] = 1.0
        return known

    def derive(self, facts: Iterable[str] | Mapping[str, bool | float]) -> dict[str, float]:
        known = self._normalise_facts(facts)
        for _ in range(self.max_iterations):
            changed = False
            for rule in self.rules:
                if not all(premise in known for premise in rule.premises):
                    continue
                confidence = min(known[premise] for premise in rule.premises) * rule.confidence
                current = known.get(rule.conclusion, -1.0)
                if confidence > current:
                    known[rule.conclusion] = _clamp(confidence)
                    changed = True
            if not changed:
                break
        return known

    @staticmethod
    def _conflicts(known: Mapping[str, float]) -> list[tuple[str, str]]:
        conflicts: list[tuple[str, str]] = []
        for literal in sorted(known):
            if literal.startswith("not "):
                opposite = literal[4:].strip()
                if opposite in known:
                    conflicts.append((opposite, literal))
        return conflicts

    def infer(self, facts: Iterable[str] | Mapping[str, bool | float]) -> Inference:
        initial = self._normalise_facts(facts)
        known = self.derive(initial)
        fired: list[str] = []
        for rule in self.rules:
            if rule.conclusion in known and all(p in known for p in rule.premises):
                fired.append(rule.name)
        candidates = [
            (literal, confidence) for literal, confidence in known.items()
            if literal not in initial
        ]
        if not candidates:
            # A rule may have re-derived an existing fact; report the strongest
            # fact rather than pretending reasoning produced nothing.
            candidates = list(known.items())
        if not candidates:
            return Inference(conclusion=None, confidence=0.0,
                             evidence=tuple(sorted(initial)),
                             fired=tuple(fired),
                             conflicts=tuple(self._conflicts(known)))
        candidates.sort(key=lambda item: (-item[1], item[0]))
        conclusion, confidence = candidates[0]
        return Inference(
            conclusion=conclusion,
            confidence=confidence,
            evidence=tuple(sorted(known)),
            fired=tuple(dict.fromkeys(fired)),
            conflicts=tuple(self._conflicts(known)),
        )

    def explain(self, facts: Iterable[str] | Mapping[str, bool | float]) -> dict[str, Any]:
        return self.infer(facts).to_dict()

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "max_iterations": self.max_iterations,
            "rules": [rule.to_dict() for rule in self.rules],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Reasoner":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported reasoner version")
        return cls(
            [Rule.from_dict(item) for item in data.get("rules", [])],
            max_iterations=int(data.get("max_iterations", 32)),
        )


def default_rules() -> list[Rule]:
    """The small rule set used by the live tick, kept here so it is auditable."""
    return [
        Rule("energy_explore", ("energy_ok",), "can_explore", 0.8),
        Rule("threat_caution", ("threat_seen",), "be_cautious", 0.9),
        Rule("verified_trust", ("verified",), "claim_trusted", 0.8),
        Rule("careful_explore", ("can_explore", "be_cautious"), "act_carefully", 0.7),
        Rule("safe_explore", ("can_explore", "not threat_seen"), "explore_safely", 0.7),
    ]


def _selftest() -> None:  # pragma: no cover
    reasoner = Reasoner(default_rules())
    result = reasoner.infer(["energy_ok", "verified"])
    assert result.conclusion in {"can_explore", "claim_trusted", "explore_safely"}


if __name__ == "__main__":  # pragma: no cover
    _selftest()
    print("reasoning: ok")
