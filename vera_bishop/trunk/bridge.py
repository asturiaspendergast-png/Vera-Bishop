"""Trunk — the bridge, and the trace that proves what crossed it.

Bridge Trace Contract v0, the item the roadmap has carried as *"specified,
never implemented"* for months. The shell can already call Vera: `vera tick 2`
runs the loop and prints an answer. What it could not do is prove the crossing
happened, or show the same event from both ends. A verb without a trace is a
function call with a story attached.

The contract is deliberately small, because its job is to be the waist:

    verb  ->  handler  ->  result  ->  trace line  ->  audit

* **One call, one trace.** A call produces exactly one record, written before
  the caller sees the result. A refused or failed call is recorded too — the
  audit is worthless if it only contains successes.
* **Durable and bounded.** Traces append to a JSONL file under her home, and
  the file is trimmed when it passes its cap. No timer writes it; no thread
  owns it; no network is involved.
* **Replayable.** `trace_id` is a counter (`t0001`), not a random uuid, so the
  same session produces the same ids on a second run. `elapsed_ms` is a
  measurement and is the only field that is allowed to differ.
* **Layered.** This module knows nothing about StitchRIP and nothing about the
  loop. A limb registers handlers; the trunk supplies the contract and the
  record. That is why the shell can be replaced without touching this file.

The archived v4.x builds "bridged" by sharing a global and hoping. This does
not: the trace is the interface, and both sides read it.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

CONTRACT = "bridge-trace/v0"

#: Traces kept on disk and in memory. A bridge that grows without bound is a
#: memory leak that argues it is a feature.
MAX_TRACES = 2000

#: Longest string a trace stores from an argument or a result. The shell gets
#: the full text; the record keeps enough to identify the call.
MAX_FIELD = 200


def _clip(value: Any, limit: int = MAX_FIELD) -> str:
    text = value if isinstance(value, str) else repr(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


@dataclass(frozen=True)
class BridgeTrace:
    """One crossing of the boundary, in the order the boundary saw it."""

    trace_id: str
    verb: str
    args: dict[str, Any]
    status: str  # "ok" | "refused" | "failed"
    tick: int
    result: str
    elapsed_ms: float
    contract: str = CONTRACT

    @property
    def ok(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract": self.contract,
            "trace_id": self.trace_id,
            "verb": self.verb,
            "args": self.args,
            "status": self.status,
            "tick": self.tick,
            "result": self.result,
            "elapsed_ms": round(self.elapsed_ms, 3),
        }

    def line(self) -> str:
        return f"trace {self.trace_id} {self.status} {self.verb} {self.elapsed_ms:.2f}ms"


@dataclass(frozen=True)
class BridgeResult:
    ok: bool
    text: str
    trace: BridgeTrace


class Bridge:
    """A verb registry with an audit trail. Handlers are supplied, not imported."""

    def __init__(
        self,
        home: str | Path | None = None,
        *,
        clock: Callable[[], float] = time.perf_counter,
        tick_source: Callable[[], int] | None = None,
    ) -> None:
        self.home = Path(home).expanduser() if home else None
        self._clock = clock
        self._tick = tick_source or (lambda: 0)
        self._handlers: dict[str, Callable[..., str]] = {}
        self._summaries: dict[str, str] = {}
        self.traces: list[BridgeTrace] = []
        self._seq = self._existing()

    # ------------------------------------------------------------- registry
    def register(self, verb: str, handler: Callable[..., str], *, summary: str = "") -> None:
        if not verb.isidentifier():
            raise ValueError(f"verb must be an identifier: {verb!r}")
        self._handlers[verb] = handler
        self._summaries[verb] = summary

    def verbs(self) -> dict[str, str]:
        return {verb: self._summaries.get(verb, "") for verb in sorted(self._handlers)}

    # ----------------------------------------------------------------- call
    def call(self, verb: str, **kwargs: Any) -> BridgeResult:
        started = self._clock()
        args = {key: _clip(value) for key, value in sorted(kwargs.items())}

        handler = self._handlers.get(verb)
        if handler is None:
            status, text = "refused", f"unknown verb {verb!r}"
        else:
            try:
                text, status = str(handler(**kwargs)), "ok"
            except Exception as exc:  # recorded, never swallowed silently
                text, status = f"{type(exc).__name__}: {exc}", "failed"

        # Read after the handler: a trace answers "where did this leave her?",
        # which is the question an audit actually asks. Read before, `vera tick
        # 2` would record tick 0 on a fresh session.
        tick = int(self._tick())
        self._seq += 1
        trace = BridgeTrace(
            trace_id=f"t{self._seq:04d}",
            verb=verb,
            args=args,
            status=status,
            tick=tick,
            result=_clip(text),
            elapsed_ms=(self._clock() - started) * 1000.0,
        )
        self._record(trace)
        return BridgeResult(ok=status == "ok", text=text, trace=trace)

    # ---------------------------------------------------------------- audit
    def audit(self, limit: int = 10, *, verb: str | None = None) -> list[dict[str, Any]]:
        """Newest first: the last `limit` crossings, optionally for one verb.

        Read from the log when there is one, because the log is the durable
        record and memory is not: a second session on the same home must be
        able to audit the first session's crossings.
        """
        records = [r for r in self._records() if verb is None or r.get("verb") == verb]
        return list(reversed(records))[: max(0, limit)]

    def _records(self) -> list[dict[str, Any]]:
        path = self.log_path
        if path is not None:
            try:
                if path.exists():
                    parsed = []
                    for line in path.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        try:
                            parsed.append(json.loads(line))
                        except json.JSONDecodeError:
                            continue
                    if parsed:
                        return parsed
            except OSError:  # pragma: no cover
                pass
        return [t.to_dict() for t in self.traces]

    def trace(self, trace_id: str) -> dict[str, Any] | None:
        for trace in self.traces:
            if trace.trace_id == trace_id:
                return trace.to_dict()
        return self._from_disk(trace_id)

    @property
    def log_path(self) -> Path | None:
        return self.home / "trace.jsonl" if self.home else None

    # --------------------------------------------------------------- storage
    def _existing(self) -> int:
        """Continue from the highest id on disk, not from the number of lines.

        Counting lines would make a restart reuse ids as soon as the log has
        been trimmed: two different crossings with one `trace_id` is the one
        thing an audit trail must never do.
        """
        path = self.log_path
        if path is None or not path.exists():
            return 0
        try:
            lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        except OSError:  # pragma: no cover - unreadable log is not fatal
            return 0
        for line in reversed(lines):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            trace_id = str(record.get("trace_id", ""))
            if trace_id.startswith("t") and trace_id[1:].isdigit():
                return int(trace_id[1:])
        return 0

    def _record(self, trace: BridgeTrace) -> None:
        self.traces.append(trace)
        if len(self.traces) > MAX_TRACES:
            self.traces = self.traces[-MAX_TRACES:]
        path = self.log_path
        if path is None:
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(trace.to_dict(), sort_keys=True) + "\n")
            self._trim(path)
        except OSError:  # pragma: no cover - a read-only home must not break a tick
            pass

    def _trim(self, path: Path) -> None:
        try:
            with path.open("r", encoding="utf-8") as handle:
                lines = [line for line in handle if line.strip()]
            if len(lines) <= MAX_TRACES:
                return
            keep = lines[-MAX_TRACES // 2:]
            with path.open("w", encoding="utf-8") as handle:
                handle.writelines(keep)
        except OSError:  # pragma: no cover
            return

    def _from_disk(self, trace_id: str) -> dict[str, Any] | None:
        path = self.log_path
        if path is None or not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if record.get("trace_id") == trace_id:
                        return record
        except OSError:  # pragma: no cover
            return None
        return None
