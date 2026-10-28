"""Cognition — concept activation network (module 072).

The recovered 072 stopped after `ConceptNetwork.link`: there was no activation
step, no traversal, no bound, and no way to inspect or save the network. This
completes it without adding a heavyweight embedding system.

A concept is a name, a bounded activation, and weighted associations to other
names. Co-occurrence forms links; a tick lets activation spread one hop and
decay. Everything is explicit and inspectable, so a later semantic layer can
replace the weights without changing callers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping

VERSION = 1


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _label(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("concept name must be a non-empty string")
    return value.strip()


@dataclass
class Concept:
    name: str
    associations: dict[str, float] = field(default_factory=dict)
    activation: float = 0.0

    def __post_init__(self) -> None:
        self.name = _label(self.name)
        self.activation = _clamp(self.activation)
        self.associations = {
            _label(k): _clamp(v) for k, v in self.associations.items()
            if _label(k) != self.name
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "associations": {k: self.associations[k]
                             for k in sorted(self.associations)},
            "activation": self.activation,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Concept":
        return cls(
            name=data["name"],
            associations={k: float(v) for k, v in data.get("associations", {}).items()},
            activation=float(data.get("activation", 0.0)),
        )


class ConceptNetwork:
    """A bounded associative graph with a deterministic spreading rule."""

    def __init__(self, *, max_concepts: int = 256,
                 max_associations: int = 32) -> None:
        if max_concepts < 1 or max_associations < 1:
            raise ValueError("bounds must be >= 1")
        self.max_concepts = int(max_concepts)
        self.max_associations = int(max_associations)
        self.nodes: dict[str, Concept] = {}

    # -- construction ---------------------------------------------------------
    def get_or_create(self, name: str) -> Concept:
        name = _label(name)
        concept = self.nodes.get(name)
        if concept is None:
            if len(self.nodes) >= self.max_concepts:
                self._evict_weakest()
            concept = Concept(name=name)
            self.nodes[name] = concept
        return concept

    def _evict_weakest(self) -> None:
        if not self.nodes:
            return
        victim = min(
            self.nodes.values(),
            key=lambda c: (c.activation, len(c.associations), c.name),
        )
        del self.nodes[victim.name]
        for other in self.nodes.values():
            other.associations.pop(victim.name, None)

    def link(self, a: str, b: str, strength: float = 1.0, *,
             symmetric: bool = False) -> None:
        a, b = _label(a), _label(b)
        if a == b:
            raise ValueError("a concept cannot be associated with itself")
        source = self.get_or_create(a)
        self.get_or_create(b)
        source.associations[b] = _clamp(strength)
        self._trim_associations(source)
        if symmetric:
            target = self.get_or_create(b)
            target.associations[a] = _clamp(strength)
            self._trim_associations(target)

    def _trim_associations(self, concept: Concept) -> None:
        if len(concept.associations) <= self.max_associations:
            return
        keep = sorted(concept.associations.items(),
                      key=lambda item: (-item[1], item[0]))[:self.max_associations]
        concept.associations = dict(keep)

    def observe(self, labels: Iterable[str], *, strength: float = 0.25) -> None:
        """Co-occurrence: every pair of distinct labels gets a link both ways."""
        names: list[str] = []
        for label in labels:
            name = _label(label)
            if name not in names:
                names.append(name)
        for name in names:
            self.get_or_create(name)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                self.link(first, second, strength=strength, symmetric=True)

    # -- activation -----------------------------------------------------------
    def activate(self, name: str, amount: float = 1.0) -> Concept:
        concept = self.get_or_create(name)
        concept.activation = _clamp(concept.activation + float(amount))
        return concept

    def spread(self, *, decay: float = 0.5) -> None:
        """One synchronous hop of activation, then decay toward zero."""
        decay = _clamp(decay)
        previous = {name: concept.activation for name, concept in self.nodes.items()}
        for name in sorted(self.nodes):
            concept = self.nodes[name]
            incoming = sum(
                previous.get(other, 0.0) * strength
                for other, strength in concept.associations.items()
            )
            concept.activation = _clamp(
                previous[name] * (1.0 - decay) + incoming * decay * 0.5
            )

    # -- reading --------------------------------------------------------------
    def neighbours(self, name: str, *, limit: int = 5) -> list[tuple[str, float]]:
        concept = self.nodes.get(_label(name))
        if concept is None:
            return []
        ordered = sorted(concept.associations.items(), key=lambda item: (-item[1], item[0]))
        return ordered[:max(0, int(limit))]

    def top(self, n: int = 5) -> list[Concept]:
        return sorted(self.nodes.values(),
                      key=lambda c: (-c.activation, c.name))[:max(0, int(n))]

    def __len__(self) -> int:
        return len(self.nodes)

    # -- persistence ----------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "max_concepts": self.max_concepts,
            "max_associations": self.max_associations,
            "nodes": [self.nodes[name].to_dict() for name in sorted(self.nodes)],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ConceptNetwork":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported concept network version")
        network = cls(
            max_concepts=int(data.get("max_concepts", 256)),
            max_associations=int(data.get("max_associations", 32)),
        )
        for item in data.get("nodes", []):
            concept = Concept.from_dict(item)
            if concept.name in network.nodes:
                raise ValueError(f"duplicate concept: {concept.name}")
            network.nodes[concept.name] = concept
        network._enforce_capacity()
        return network

    def _enforce_capacity(self) -> None:
        while len(self.nodes) > self.max_concepts:
            self._evict_weakest()
        for concept in self.nodes.values():
            self._trim_associations(concept)
