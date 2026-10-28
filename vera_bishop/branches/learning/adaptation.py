"""Learning — adaptation on the tick's own clock.

Recovered module 105 adapts bounded parameters from events, with confidence and
stability. Its timestamps come from ``time.time()``, so importing it would make
the same tick produce a different value depending on when the process happened
to run. This is the behaviour rewritten natively: one parameter the executive
actually reads (``exploration``), one update per tick, no clock but the tick.

The rule is deliberately blunt, and stated so a test can invert it:

* harm lowers exploration by 0.12, and by another 0.06 when the impact is 30 J
  or more — a cut is a stronger lesson than a scald;
* an ordinary successful action raises it by 0.002, a successful *contact* by
  0.02, so a cautious stretch is recoverable but not free;
* values stay inside [0.05, 0.95], and confidence rises with every update;
* the same tick is applied once. Re-running tick *n* cannot compound a lesson.

The original module is not imported. It remains the reference in
``archive_extract/vera_core_v1/core/learning/adaptation.py`` and is exercised
by ``tools/recovery_smoke.py``; what is wired here is its behaviour, not its
wall-clock state.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

SAVE_NAME = "adaptation.json"
FORMAT_VERSION = 1

HARM_STEP = 0.12
HARD_HARM_STEP = 0.06
HARD_HARM_JOULES = 30.0
SAFE_STEP = 0.002
SAFE_CONTACT_STEP = 0.02


@dataclass
class AdaptiveParameter:
    """One bounded value, with how much evidence stands behind it."""

    name: str
    value: float
    low: float = 0.05
    high: float = 0.95
    confidence: float = 0.5
    updates: int = 0

    def __post_init__(self) -> None:
        self.name = str(self.name)
        self.low = float(self.low)
        self.high = float(self.high)
        if self.high <= self.low:
            raise ValueError(f"{self.name}: high must be greater than low")
        self.value = self.clamp(self.value)
        self.confidence = max(0.0, min(1.0, float(self.confidence)))
        self.updates = max(0, int(self.updates))

    def clamp(self, value: float) -> float:
        return max(self.low, min(self.high, float(value)))

    def apply(self, delta: float) -> float:
        """Move the value by ``delta``, bounded, and return the actual change."""
        before = self.value
        self.value = self.clamp(self.value + float(delta))
        if abs(self.value - before) > 1e-12:
            self.updates += 1
            self.confidence = min(1.0, self.confidence + 0.08)
        return self.value - before

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": round(self.value, 6),
            "low": self.low,
            "high": self.high,
            "confidence": round(self.confidence, 6),
            "updates": self.updates,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AdaptiveParameter":
        return cls(
            name=str(data["name"]),
            value=float(data["value"]),
            low=float(data.get("low", 0.05)),
            high=float(data.get("high", 0.95)),
            confidence=float(data.get("confidence", 0.5)),
            updates=int(data.get("updates", 0)),
        )


class Adaptation:
    """The few parameters she is allowed to learn by living."""

    def __init__(
        self,
        *,
        path: str | Path | None = None,
        parameters: Mapping[str, AdaptiveParameter] | None = None,
        initial: float = 0.55,
    ) -> None:
        if parameters is None:
            parameters = {
                "exploration": AdaptiveParameter("exploration", initial),
            }
        self.parameters: dict[str, AdaptiveParameter] = {
            str(name): parameter for name, parameter in parameters.items()
        }
        self.path = Path(path) if path else None
        self.last_tick = -1
        self.history: list[dict[str, Any]] = []
        #: When a tick journal owns the commit, the loop turns this off and
        #: writes this store as part of the journal. Standalone use keeps the
        #: immediate save it always had.
        self.autosave = True

    # ----------------------------------------------------------------- reads
    def value(self, name: str = "exploration", default: float = 0.55) -> float:
        parameter = self.parameters.get(name)
        return parameter.value if parameter is not None else float(default)

    def values(self) -> dict[str, float]:
        return {name: round(parameter.value, 6) for name, parameter in self.parameters.items()}

    def bounded(self, name: str, low: float, high: float) -> bool:
        parameter = self.parameters.get(name)
        return parameter is not None and low <= parameter.value <= high

    # ---------------------------------------------------------------- update
    def observe(
        self,
        *,
        tick: int,
        harm: float = 0.0,
        ok: bool = True,
        novel: bool = False,
    ) -> dict[str, Any] | None:
        """Apply one tick's outcome. Returns the update, or None if replayed."""
        tick = int(tick)
        if tick <= self.last_tick:
            return None
        self.last_tick = tick
        harm = max(0.0, float(harm or 0.0))
        parameter = self.parameters["exploration"]

        if harm > 0:
            delta = -(HARM_STEP + (HARD_HARM_STEP if harm >= HARD_HARM_JOULES else 0.0))
            source = "harm"
        elif ok:
            delta = SAFE_CONTACT_STEP if novel else SAFE_STEP
            source = "safe_contact" if novel else "safe"
        else:
            # A failed act that did not hurt is evidence about competence, not
            # danger. It neither raises nor lowers exploration.
            delta = 0.0
            source = "failed"

        applied = parameter.apply(delta)
        record = {
            "tick": tick,
            "source": source,
            "requested": round(delta, 6),
            "applied": round(applied, 6),
            "value": round(parameter.value, 6),
            "confidence": round(parameter.confidence, 4),
            "harm": round(harm, 3),
        }
        self.history.append(record)
        if len(self.history) > 120:
            self.history = self.history[-120:]
        if applied and self.autosave:
            self.save()
        return record

    # ------------------------------------------------------------ inspection
    def snapshot(self) -> dict[str, Any]:
        return {
            "parameters": {name: parameter.to_dict()
                           for name, parameter in sorted(self.parameters.items())},
            "last_tick": self.last_tick,
            "updates": sum(parameter.updates for parameter in self.parameters.values()),
            "history": self.history[-5:],
        }

    def __len__(self) -> int:
        return len(self.parameters)

    # ------------------------------------------------------------ persistence
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": FORMAT_VERSION,
            "last_tick": self.last_tick,
            "parameters": [parameter.to_dict()
                           for _, parameter in sorted(self.parameters.items())],
            "history": self.history[-50:],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *,
                  path: str | Path | None = None) -> "Adaptation":
        if int(data.get("version", 0)) != FORMAT_VERSION:
            raise ValueError(f"unsupported adaptation format {data.get('version')!r}")
        parameters = {}
        for raw in data.get("parameters", ()):
            parameter = AdaptiveParameter.from_dict(raw)
            parameters[parameter.name] = parameter
        if not parameters:
            raise ValueError("adaptation file contains no parameters")
        store = cls(path=path, parameters=parameters)
        store.last_tick = int(data.get("last_tick", -1))
        store.history = list(data.get("history", []))[-120:]
        return store

    def save(self, path: str | Path | None = None) -> Path | None:
        target = Path(path) if path else self.path
        if target is None:
            return None
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)
        temporary = target.with_name(target.name + ".tmp")
        temporary.write_text(payload, encoding="utf-8")
        os.replace(temporary, target)
        return target

    @classmethod
    def open(cls, home: str | Path | None = None, **kwargs: Any) -> "Adaptation":
        if home is None:
            return cls(**kwargs)
        path = Path(home) / SAVE_NAME
        if not path.is_file():
            return cls(path=path, **kwargs)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data, path=path)
