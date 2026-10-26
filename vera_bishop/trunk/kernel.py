"""Trunk — the lifecycle kernel.

Adapted from Build 211's ``app/runtime.py``, which was the first thing in the
Drive that got startup and shutdown right. The semantics are kept: ordered
start, reverse-order stop, rollback of partially started components, and
telemetry that cannot mask a failure. The class is trimmed to what this tree
actually uses.
"""
from __future__ import annotations

from enum import Enum
from threading import RLock
from typing import Any, Iterable

from ..bark.errors import StateError, VeraError


class RuntimeState(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    FAILED = "failed"


class VeraKernel:
    """Deterministic lifecycle owner for the branches."""

    def __init__(self, components: Iterable[Any] = ()) -> None:
        self._state = RuntimeState.STOPPED
        self._components: list[tuple[str, Any]] = []
        self._started: list[tuple[str, Any]] = []
        self._generation = 0
        self.errors: list[str] = []
        self._lock = RLock()
        for component in components:
            self.add(component)

    @property
    def state(self) -> RuntimeState:
        with self._lock:
            return self._state

    @property
    def running(self) -> bool:
        return self.state is RuntimeState.RUNNING

    def add(self, component: Any, name: str | None = None) -> str:
        resolved = name or getattr(component, "name", None) or type(component).__name__
        with self._lock:
            if self._state is not RuntimeState.STOPPED:
                raise StateError("components may only be added while stopped",
                                 context={"state": self._state.value})
            if any(existing == resolved for existing, _ in self._components):
                raise StateError(f"duplicate component name {resolved!r}")
            self._components.append((resolved, component))
        return resolved

    def start(self) -> "VeraKernel":
        with self._lock:
            if self._state is RuntimeState.RUNNING:
                return self
            if self._state is not RuntimeState.STOPPED:
                raise StateError("cannot start from current state", context={"state": self._state.value})
            self._state = RuntimeState.STARTING
            self._generation += 1
            components = tuple(self._components)

        started: list[tuple[str, Any]] = []
        for name, component in components:
            hook = getattr(component, "start", None)
            if hook is None:
                started.append((name, component))
                continue
            try:
                hook()
            except Exception as exc:
                self._state = RuntimeState.FAILED
                self.errors.append(f"{name} failed to start: {exc}")
                self._rollback(started)
                raise VeraError(f"{name} failed to start", context={"component": name}) from exc
            started.append((name, component))

        with self._lock:
            self._started = started
            self._state = RuntimeState.RUNNING
        return self

    def _rollback(self, started: list[tuple[str, Any]]) -> None:
        for name, component in reversed(started):
            stop = getattr(component, "stop", None)
            if stop:
                try:
                    stop()
                except Exception as exc:
                    self.errors.append(f"{name} failed to stop during rollback: {exc}")

    def stop(self) -> "VeraKernel":
        with self._lock:
            if self._state is RuntimeState.STOPPED:
                return self
            self._state = RuntimeState.STOPPING
            started = list(self._started)

        failures = 0
        for name, component in reversed(started):
            stop = getattr(component, "stop", None)
            if stop:
                try:
                    stop()
                except Exception as exc:
                    failures += 1
                    self.errors.append(f"{name} failed to stop: {exc}")

        with self._lock:
            self._started = []
            self._state = RuntimeState.FAILED if failures else RuntimeState.STOPPED
        return self

    def snapshot(self) -> dict[str, Any]:
        return {
            "state": self._state.value,
            "generation": self._generation,
            "registered": [name for name, _ in self._components],
            "active": [name for name, _ in self._started],
            "errors": list(self.errors),
        }
