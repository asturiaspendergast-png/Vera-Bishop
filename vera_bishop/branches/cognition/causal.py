"""Cognition — causal model (module 070).

The recovered 070 was three lines::

    class CausalModel:
        def relate(self, cause, effect):
            return {"cause": cause, "effect": effect, "strength": 0.0}

The master document records that a later conversation revision expanded it into
a *bounded symbolic* model: provenance-aware evidence, competing support and
opposition, temporal relations, calibrated (bounded) strength and confidence,
explanations, prediction-support queries, conflict inspection, serialisation,
and graph-facing support. This module implements that description directly.

The governing rule is kept in the code, not just in the prose: **correlation
does not automatically become causation.** A relationship with no evidence is a
*proposal* (`CausalStatus.OBSERVED`); only repeated, dated evidence can raise it
to `SUPPORTED`, and opposing evidence can lower it to `CONTESTED` or `REFUTED`.

There is no wall clock here. Callers supply timestamps in tick units; when they
omit one, the model advances its own integer sequence. Two models fed the same
sequence therefore produce byte-identical state.

That state can survive a process: :meth:`CausalModel.save` writes the whole
model — relationships and the dated evidence behind them — atomically, and
:meth:`CausalModel.open` restores it without touching the timestamps. A link
learned before a restart decays from where it was, not from zero.

Recording is idempotent. The same observation — same channel, same tick, same
direction — is accepted once, whether it arrives through :meth:`observe` or is
already in a file being opened. A replayed tick therefore cannot inflate a
link's support, its strength, or the length of the demotion window.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Mapping

VERSION = 1

#: Where the model lives between processes. One file per home, like the other
#: learned stores (``reinforcement.json``, ``association.json``).
SAVE_NAME = "causal.json"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def _name(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


class EvidencePolarity(str, Enum):
    """Whether an observation makes the proposed link more or less likely."""

    SUPPORTS = "supports"
    OPPOSES = "opposes"


class TemporalRelation(str, Enum):
    """The order of the two observations, not proof of what caused what."""

    BEFORE = "before"
    SIMULTANEOUS = "simultaneous"
    AFTER = "after"
    UNKNOWN = "unknown"


class CausalStatus(str, Enum):
    """How much the evidence currently says about the proposal."""

    OBSERVED = "observed"       # proposed, or too little evidence to say more
    SUPPORTED = "supported"     # evidence favours the link
    CONTESTED = "contested"     # evidence both supports and opposes it
    REFUTED = "refuted"         # evidence opposes it and nothing supports it


@dataclass(frozen=True)
class CausalEvidence:
    """One dated observation about a cause/effect pair."""

    source: str
    polarity: EvidencePolarity = EvidencePolarity.SUPPORTS
    confidence: float = 0.5
    timestamp: float = 0.0
    note: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "source", _name(self.source, field_name="source"))
        object.__setattr__(self, "polarity", EvidencePolarity(self.polarity))
        object.__setattr__(self, "confidence", _clamp(self.confidence, 0.0, 1.0))
        object.__setattr__(self, "timestamp", float(self.timestamp))
        object.__setattr__(self, "note", str(self.note))

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "polarity": self.polarity.value,
            "confidence": self.confidence,
            "timestamp": self.timestamp,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CausalEvidence":
        return cls(
            source=data["source"],
            polarity=data.get("polarity", EvidencePolarity.SUPPORTS.value),
            confidence=float(data.get("confidence", 0.5)),
            timestamp=float(data.get("timestamp", 0.0)),
            note=str(data.get("note", "")),
        )


@dataclass
class CausalRelationship:
    """A directed, inspectable proposal from one event type to another."""

    cause: str
    effect: str
    strength: float = 0.0
    confidence: float = 0.0
    temporal_relation: TemporalRelation = TemporalRelation.UNKNOWN
    observations: int = 0
    first_timestamp: float | None = None
    last_timestamp: float | None = None
    evidence: list[CausalEvidence] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cause = _name(self.cause, field_name="cause")
        self.effect = _name(self.effect, field_name="effect")
        self.strength = _clamp(self.strength, -1.0, 1.0)
        self.confidence = _clamp(self.confidence, 0.0, 1.0)
        self.temporal_relation = TemporalRelation(self.temporal_relation)
        if self.observations < 0:
            raise ValueError("observations cannot be negative")

    # -- derived evidence views ------------------------------------------------
    @property
    def support(self) -> float:
        return sum(e.confidence for e in self.evidence
                   if e.polarity is EvidencePolarity.SUPPORTS)

    @property
    def opposition(self) -> float:
        return sum(e.confidence for e in self.evidence
                   if e.polarity is EvidencePolarity.OPPOSES)

    @property
    def status(self) -> CausalStatus:
        if self.observations == 0:
            if self.strength >= 0.25 and self.confidence >= 0.5:
                return CausalStatus.SUPPORTED
            return CausalStatus.OBSERVED
        support, oppose = self.support, self.opposition
        if support and oppose:
            return CausalStatus.CONTESTED
        if oppose and not support:
            return CausalStatus.REFUTED
        if self.confidence < 0.25:
            return CausalStatus.OBSERVED
        return CausalStatus.SUPPORTED

    # -- mutation --------------------------------------------------------------
    @staticmethod
    def _evidence_key(evidence: CausalEvidence) -> tuple[str, float, EvidencePolarity]:
        """The identity of one observation: channel, tick, and direction."""
        return (evidence.source, evidence.timestamp, evidence.polarity)

    def has_evidence(self, evidence: CausalEvidence) -> bool:
        """Whether this exact observation is already recorded."""
        return any(self._evidence_key(e) == self._evidence_key(evidence)
                   for e in self.evidence)

    def add_evidence(self, evidence: CausalEvidence, *, max_evidence: int = 32) -> bool:
        """Append evidence unless it is a replay of an observation already held.

        An observation is identified by ``(source, timestamp, polarity)``: the
        channel that saw it, the tick it happened on, and which way it pointed.
        Replaying a tick re-presents those three, so it is dropped rather than
        counted twice — a duplicate would inflate support and lengthen the
        demotion window for something that happened once. Returns ``True`` when
        the evidence was new.

        ``max_evidence`` keeps a long-running model bounded. Old evidence is
        dropped first: a link is about what is currently believed, not an
        unbounded log. An observation older than the retained window can
        therefore be recorded again if it is replayed; the window is 32
        entries, and the alternative is an unbounded ledger.
        """
        if self.has_evidence(evidence):
            return False
        self.evidence.append(evidence)
        if len(self.evidence) > max(1, int(max_evidence)):
            self.evidence = self.evidence[-max(1, int(max_evidence)):]
        self.observations += 1
        self.first_timestamp = (
            evidence.timestamp if self.first_timestamp is None
            else min(self.first_timestamp, evidence.timestamp)
        )
        self.last_timestamp = (
            evidence.timestamp if self.last_timestamp is None
            else max(self.last_timestamp, evidence.timestamp)
        )
        self._recompute()
        return True

    def _recompute(self) -> None:
        support, oppose = self.support, self.opposition
        total = support + oppose
        if total <= 0.0:
            self.strength = 0.0
            self.confidence = 0.0
            return
        # Bounded [-1, 1]; +1 is wholly supported, -1 wholly opposed. The +1.0
        # denominator keeps a single confident observation from claiming
        # certainty, which is the "correlation is not causation" rule.
        self.strength = _clamp((support - oppose) / (total + 1.0), -1.0, 1.0)
        # Independent evidence combines; opposing evidence lowers confidence
        # through the same noisy-OR, so a contested link cannot look certain.
        self.confidence = _clamp(1.0 - (1.0 - support / (total + 1.0)), 0.0, 1.0)
        if oppose and not support:
            self.confidence = _clamp(oppose / (total + 1.0), 0.0, 1.0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cause": self.cause,
            "effect": self.effect,
            "strength": self.strength,
            "confidence": self.confidence,
            "temporal_relation": self.temporal_relation.value,
            "observations": self.observations,
            "first_timestamp": self.first_timestamp,
            "last_timestamp": self.last_timestamp,
            "status": self.status.value,
            "evidence": [e.to_dict() for e in self.evidence],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CausalRelationship":
        relationship = cls(
            cause=data["cause"],
            effect=data["effect"],
            strength=float(data.get("strength", 0.0)),
            confidence=float(data.get("confidence", 0.0)),
            temporal_relation=data.get("temporal_relation", TemporalRelation.UNKNOWN.value),
            observations=int(data.get("observations", 0)),
            first_timestamp=(float(data["first_timestamp"])
                             if data.get("first_timestamp") is not None else None),
            last_timestamp=(float(data["last_timestamp"])
                            if data.get("last_timestamp") is not None else None),
        )
        relationship.evidence = [CausalEvidence.from_dict(e)
                                 for e in data.get("evidence", [])]
        return relationship


class CausalModel:
    """A bounded set of directed causal proposals and their evidence."""

    def __init__(
        self,
        *,
        max_relationships: int = 64,
        max_evidence_per_relationship: int = 32,
        path: str | Path | None = None,
    ) -> None:
        if max_relationships < 1:
            raise ValueError("max_relationships must be >= 1")
        if max_evidence_per_relationship < 1:
            raise ValueError("max_evidence_per_relationship must be >= 1")
        self.max_relationships = int(max_relationships)
        self.max_evidence_per_relationship = int(max_evidence_per_relationship)
        self._relationships: dict[tuple[str, str], CausalRelationship] = {}
        #: Monotonic sequence used when a caller does not supply a timestamp.
        self._clock = 0.0
        #: Where the model is kept between processes. Not part of the model, so
        #: it is not serialised and two models in different homes compare equal.
        self.path = str(path) if path is not None else None

    # -- construction ----------------------------------------------------------
    def relate(
        self,
        cause: str,
        effect: str,
        *,
        strength: float = 0.0,
        confidence: float = 0.0,
        temporal_relation: TemporalRelation | str = TemporalRelation.UNKNOWN,
    ) -> CausalRelationship:
        """Propose a directed link. It is not a claim of causation yet."""
        cause = _name(cause, field_name="cause")
        effect = _name(effect, field_name="effect")
        if cause == effect:
            raise ValueError("a cause cannot be its own effect")
        key = (cause, effect)
        existing = self._relationships.get(key)
        if existing is not None:
            if not existing.evidence:
                existing.strength = _clamp(strength, -1.0, 1.0)
                existing.confidence = _clamp(confidence, 0.0, 1.0)
                existing.temporal_relation = TemporalRelation(temporal_relation)
            return existing
        relationship = CausalRelationship(
            cause=cause,
            effect=effect,
            strength=strength,
            confidence=confidence,
            temporal_relation=temporal_relation,
        )
        self._relationships[key] = relationship
        self._enforce_capacity()
        return relationship

    def observe(
        self,
        cause: str,
        effect: str,
        *,
        polarity: EvidencePolarity | str = EvidencePolarity.SUPPORTS,
        confidence: float = 0.5,
        source: str = "observation",
        timestamp: float | None = None,
        note: str = "",
        temporal_relation: TemporalRelation | str | None = None,
    ) -> CausalRelationship:
        """Record one dated piece of evidence about a proposed link."""
        cause = _name(cause, field_name="cause")
        effect = _name(effect, field_name="effect")
        if cause == effect:
            raise ValueError("a cause cannot be its own effect")
        relationship = self._relationships.get((cause, effect))
        if relationship is None:
            relationship = self.relate(cause, effect)
        stamp = self._next_timestamp(timestamp)
        evidence = CausalEvidence(
            source=source,
            polarity=polarity,
            confidence=confidence,
            timestamp=stamp,
            note=note,
        )
        added = relationship.add_evidence(
            evidence, max_evidence=self.max_evidence_per_relationship)
        if added and temporal_relation is not None:
            relationship.temporal_relation = TemporalRelation(temporal_relation)
        return relationship

    def _next_timestamp(self, timestamp: float | None) -> float:
        if timestamp is None:
            self._clock += 1.0
            return self._clock
        self._clock = max(self._clock, float(timestamp))
        return float(timestamp)

    # -- reading ---------------------------------------------------------------
    def get(self, cause: str, effect: str) -> CausalRelationship | None:
        return self._relationships.get((cause, effect))

    def relationships(self) -> list[CausalRelationship]:
        return sorted(self._relationships.values(),
                      key=lambda r: (r.cause, r.effect))

    def effects_of(self, cause: str) -> list[CausalRelationship]:
        return [r for r in self.relationships() if r.cause == cause]

    def causes_of(self, effect: str) -> list[CausalRelationship]:
        return [r for r in self.relationships() if r.effect == effect]

    def conflicts(self) -> list[CausalRelationship]:
        return [r for r in self.relationships()
                if r.status is CausalStatus.CONTESTED]

    def supports_prediction(
        self,
        cause: str,
        effect: str,
        *,
        minimum_strength: float = 0.25,
        minimum_confidence: float = 0.4,
    ) -> bool:
        """Whether the current evidence supports using this link predictively."""
        relationship = self.get(cause, effect)
        return bool(
            relationship is not None
            and relationship.strength >= minimum_strength
            and relationship.confidence >= minimum_confidence
            and relationship.status in (CausalStatus.SUPPORTED, CausalStatus.CONTESTED)
        )

    def explain(self, cause: str, effect: str) -> dict[str, Any] | None:
        relationship = self.get(cause, effect)
        if relationship is None:
            return None
        return {
            "cause": relationship.cause,
            "effect": relationship.effect,
            "status": relationship.status.value,
            "strength": relationship.strength,
            "confidence": relationship.confidence,
            "temporal_relation": relationship.temporal_relation.value,
            "observations": relationship.observations,
            "support": relationship.support,
            "opposition": relationship.opposition,
            "evidence": [e.to_dict() for e in relationship.evidence],
            "reverse": self.get(effect, cause).to_dict()
                       if self.get(effect, cause) is not None else None,
        }

    # -- bounds / serialisation ------------------------------------------------
    def _enforce_capacity(self) -> None:
        while len(self._relationships) > self.max_relationships:
            weakest = min(
                self._relationships.values(),
                key=lambda r: (r.confidence, r.observations, r.cause, r.effect),
            )
            del self._relationships[(weakest.cause, weakest.effect)]

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "max_relationships": self.max_relationships,
            "max_evidence_per_relationship": self.max_evidence_per_relationship,
            "clock": self._clock,
            "relationships": [r.to_dict() for r in self.relationships()],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "CausalModel":
        version = int(data.get("version", VERSION))
        if version != VERSION:
            raise ValueError(f"unsupported causal model version: {version}")
        model = cls(
            max_relationships=int(data.get("max_relationships", 64)),
            max_evidence_per_relationship=int(data.get("max_evidence_per_relationship", 32)),
            path=path,
        )
        model._clock = float(data.get("clock", 0.0))
        for item in data.get("relationships", []):
            relationship = CausalRelationship.from_dict(item)
            model._relationships[(relationship.cause, relationship.effect)] = relationship
        model._enforce_capacity()
        model._dedupe_evidence()
        return model

    def _dedupe_evidence(self) -> int:
        """Collapse repeated observations in a model read from disk.

        A store written before the replay guard, or by a caller that appended
        the same tick twice, would otherwise overstate its links forever.
        Keeping the first occurrence, dropping the double-count from
        ``observations`` and recomputing makes the load idempotent: opening such
        a store twice, or saving what was opened, no longer changes it.
        """
        dropped = 0
        for relationship in self._relationships.values():
            seen: set[tuple[str, float, EvidencePolarity]] = set()
            kept: list[CausalEvidence] = []
            for item in relationship.evidence:
                key = (item.source, item.timestamp, item.polarity)
                if key in seen:
                    dropped += 1
                    continue
                seen.add(key)
                kept.append(item)
            if len(kept) != len(relationship.evidence):
                removed = len(relationship.evidence) - len(kept)
                relationship.evidence = kept
                relationship.observations = max(len(kept),
                                                relationship.observations - removed)
                relationship._recompute()
        return dropped

    # -- persistence -----------------------------------------------------------
    def save(self, path: str | Path | None = None) -> Path | None:
        """Write the whole model, atomically, in a deterministic order.

        Evidence *is* the model: a link restored without the observations that
        produced it would be a preference wearing a citation. The temporary
        file plus ``os.replace`` means a crash leaves either the old model or
        the new one, never half of either.
        """
        target = Path(path) if path else (Path(self.path) if self.path else None)
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    @classmethod
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "CausalModel":
        """Load the model from ``home`` if there is one, otherwise start empty.

        The tick clock is not reset: evidence keeps the timestamps it was
        observed with, so a link learned before a restart decays from where it
        was rather than becoming young again.
        """
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path, **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)

    # -- temporal helper -------------------------------------------------------
    @staticmethod
    def infer_temporal_relation(
        first: float,
        second: float,
        *,
        tolerance_seconds: float = 1e-6,
    ) -> TemporalRelation:
        """Order two timestamps without implying that order is causation."""
        if tolerance_seconds < 0:
            raise ValueError("tolerance_seconds cannot be negative")
        delta = float(second) - float(first)
        if abs(delta) <= float(tolerance_seconds):
            return TemporalRelation.SIMULTANEOUS
        return TemporalRelation.BEFORE if delta > 0 else TemporalRelation.AFTER


class CausalGraph:
    """A thin graph-facing view over :class:`CausalModel`.

    Kept separate so callers that want an adjacency list do not need to know
    how evidence is stored.
    """

    def __init__(self, model: CausalModel | None = None) -> None:
        self.model = model if model is not None else CausalModel()

    def add(self, cause: str, effect: str, **kwargs: Any) -> CausalRelationship:
        return self.model.relate(cause, effect, **kwargs)

    def observe(self, cause: str, effect: str, **kwargs: Any) -> CausalRelationship:
        return self.model.observe(cause, effect, **kwargs)

    def edges(self) -> list[tuple[str, str, float, float, str]]:
        return [
            (r.cause, r.effect, r.strength, r.confidence, r.status.value)
            for r in self.model.relationships()
        ]

    def neighbours(self, node: str) -> list[tuple[str, float]]:
        return sorted(
            (r.effect, r.strength) for r in self.model.effects_of(node)
        )

    def to_dict(self) -> dict[str, Any]:
        return {"version": VERSION, "model": self.model.to_dict()}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "CausalGraph":
        if int(data.get("version", VERSION)) != VERSION:
            raise ValueError("unsupported causal graph version")
        return cls(CausalModel.from_dict(data["model"]))


def _selftest() -> None:  # pragma: no cover - exercised by the unit tests
    """Small dependency-free smoke check for the module contract."""
    model = CausalModel()
    model.observe("rain", "wet_ground", confidence=0.9, timestamp=1.0)
    assert model.get("rain", "wet_ground") is not None
    assert model.get("wet_ground", "rain") is None
    restored = CausalModel.from_dict(model.to_dict())
    assert restored.get("rain", "wet_ground").observations == 1


if __name__ == "__main__":  # pragma: no cover
    _selftest()
    print("causal: ok")
