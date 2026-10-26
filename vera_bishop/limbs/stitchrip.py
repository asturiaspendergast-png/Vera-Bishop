"""Limbs — Vera's seat inside StitchRIP.

The terminal was always hers: `limbs/terminal.py` draws her body read-out, but a
read-out is a spectator view. What was missing is the other direction — typing at
her and getting an answer built from her own state. This module is that binding.

It is deliberately thin. StitchRIP (`stitchreaperos/terminal/`) already is a real
shell: registry, history, aliases, VFS, capability detection, a pager. Rebuilding
any of that here would be the mistake the project keeps making. So this adds one
builtin, `vera`, which reads the shell's stdout the same way `ls` or `echo` does,
and answers from the live loop behind it.

Why one command and subcommands rather than seven builtins: the help screen is a
shared resource. `vera tick`, `vera look`, `vera note` are one feature with one
entry in the command reference, and `vera help` documents the rest.

Layering: this is a limb, so it may import a host. The core tree never imports
StitchRIP; `vera_bishop` runs headless and under Godot without it installed, and
`install()` degrades to a clear message instead of an ImportError.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ..branches.memory.codex_bridge import CodexBridge
from ..sandbox.world import default_world
from ..trunk.bridge import Bridge
from ..trunk.loop import VeraLoop

#: Her codex doubles as her internal storage on the virtual phone. Same path the
#: Android probe writes its capability file beside, so there is one home, not two.
DEFAULT_HOME = Path(os.environ.get("VERA_HOME", "~/.vera_codex")).expanduser()

USAGE = """\
vera                     her state in one screen
vera status              the same, said plainly
vera tick [n]            run n ticks (default 1) and report the last
vera look                what she perceives right now, in her own words
vera mood                OCEAN, Plutchik, relationship
vera hold <concept> [w]  keep a concept in mind (default weight 5); shows the tilt
vera recall <query>      search her codex; prints ids and snippets
vera why                 why she did the last thing, and the Möbius verdict
vera note <text>         write a note to her codex, verbatim
vera audit [n]           the last n crossings and their trace ids
vera trace <id>          one crossing, in full (works after a restart)
vera help                this list"""


class VeraSession:
    """One Vera, opened on first use and kept for the shell's lifetime."""

    def __init__(self, home: str | Path | None = None) -> None:
        self.home = Path(home).expanduser() if home else DEFAULT_HOME
        self._loop: VeraLoop | None = None
        # Every verb the shell can run crosses here, so the crossing is a
        # record rather than a convention. The tick source is lazy: reading it
        # must never be the reason she boots.
        self.bridge = Bridge(
            self.home / "bridge",
            tick_source=lambda: self._loop.tick_count if self._loop else 0,
        )
        for verb, handler, summary in (
            ("status", lambda: self.status(), "her state in one screen"),
            ("tick", lambda count=1: self.tick(int(count)), "run n ticks and report the last"),
            ("look", lambda: self.look(), "what she perceives right now"),
            ("mood", lambda: self.mood(), "OCEAN, Plutchik, relationship"),
            ("hold", lambda concept, weight=5.0: self.hold(concept, float(weight)),
             "seed a concept in the lattice"),
            ("recall", lambda query: self.recall(query), "search her codex"),
            ("why", lambda: self.why(), "why she did the last thing"),
            ("note", lambda text: self.note(text), "write a note to the codex"),
        ):
            self.bridge.register(verb, handler, summary=summary)

    # ------------------------------------------------------------------ setup
    @property
    def loop(self) -> VeraLoop:
        if self._loop is None:
            self.home.mkdir(parents=True, exist_ok=True)
            self._loop = VeraLoop(default_world(), CodexBridge(self.home))
        return self._loop

    @property
    def opened(self) -> bool:
        return self._loop is not None

    # --------------------------------------------------------------- answers
    def status(self) -> str:
        loop = self.loop
        body = loop.body
        thinking, weight = loop.lattice.dominant()
        tilt = loop.attention.last_residual_gains
        tilt_text = ", ".join(f"{label}×{gain:.2f}" for label, gain in sorted(tilt.items())) or "(none yet)"
        return "\n".join((
            f"{loop.identity.name} — {loop.identity.role}",
            f"  voice     {loop.identity.voice}, register "
            f"{loop.voice.register.heritage} v{self._register_version()}",
            f"  tick      {loop.tick_count}",
            f"  body      x={body.x:5.2f} y={body.y:5.2f} pose={body.pose} energy={body.energy:4.2f}",
            f"  mood      {loop.personality.mood} (valence {loop.personality.valence:+.2f})",
            f"  thinking  {thinking or '(quiet)'}" + (f" {weight:.2f}" if thinking else ""),
            f"  tilt      {tilt_text}",
            f"  memory    {loop.memory.count()} records in {self.home}",
        ))

    def hold(self, concept: str, weight: float = 5.0) -> str:
        """Seed a concept deliberately, so the tilt can be seen and tested."""
        self.loop.lattice.seed(concept, weight)
        activation = self.loop.lattice.activation(concept)
        return (f"holding {concept!r} at {activation:.2f} — read before the next tick, "
                f"tilt capped at 1.25×")

    def tick(self, count: int = 1) -> str:
        loop = self.loop
        count = max(1, int(count))
        reports = loop.run(count)
        last = reports[-1]
        lines = [f"ran {count} tick(s); last is {last.summary()}"]
        lines.append(f"  saw   {', '.join(last.attention) or '(nothing attended)'}")
        if last.intent:
            lines.append(f"  did   {last.intent.action.value} -> {last.intent.target}")
            lines.append(f"  why   {last.intent.reason}")
        lines.append(f"  mood  {loop.personality.mood}")
        if last.mobius:
            lines.append(f"  möbius {last.mobius.get('status', '?')}  writes {last.memory_writes}")
        return "\n".join(lines)

    def look(self) -> str:
        loop = self.loop
        percepts = loop.senses.perceive(loop.tick_count + 1)
        text = loop.voice.describe(percepts, loop.personality.bias())
        return f"{text}\n  senses: {', '.join(sorted({p.sense.value for p in percepts.percepts})) or '(none)'}"

    def mood(self) -> str:
        p = self.loop.personality
        ocean = ", ".join(f"{k[:4]}={v:.2f}" for k, v in p.ocean.to_dict().items())
        feelings = ", ".join(f"{k}={v:.2f}" for k, v in p.emotions.items() if v > 0.01) or "(all quiet)"
        flavour = f" — {p.flavor()}" if p.flavor() else ""
        return "\n".join((
            f"mood {p.mood}{flavour}",
            f"  valence {p.valence:+.2f}  energy {p.energy:.2f}",
            f"  ocean   {ocean}",
            f"  feels   {feelings}",
            f"  bond    {p.relationship.description()} "
            f"(affection {p.relationship.affection:.2f}, trust {p.relationship.trust:.2f}, "
            f"met {p.relationship.familiarity}x)",
        ))

    def recall(self, query: str) -> str:
        hits = self.loop.memory.recall(query, limit=5)
        if not hits:
            return f"nothing in the codex for {query!r}."
        lines = [f"{len(hits)} record(s) for {query!r}:"]
        for hit in hits:
            ident = hit.get("memory_id") or hit.get("id") or "?"
            snippet = str(hit.get("content", "")).replace("\n", " ")
            lines.append(f"  {ident}  {snippet[:88]}")
        return "\n".join(lines)

    def why(self) -> str:
        loop = self.loop
        if not loop.reports:
            return "she has not ticked yet; nothing to explain."
        last = loop.reports[-1]
        verdict = (last.mobius or {})
        return "\n".join((
            f"tick {last.tick}: {last.intent.action.value} -> {last.intent.target}",
            f"  reason   {last.intent.reason}",
            f"  status   {last.intent.status.value}",
            f"  möbius   {verdict.get('status', '?')} "
            f"(forward {verdict.get('forward')}, reverse {verdict.get('reverse')})",
            f"  evidence {verdict.get('claim', 'none')}",
        ))

    def note(self, text: str) -> str:
        # The codex has a fixed vocabulary and no "note" kind, so a typed note is
        # stored as what it is: something stated, kept verbatim, tagged so it can
        # be found again. Inventing a kind would mean editing the vendored engine.
        memory_id = self.loop.memory.remember(
            content=text,
            kind="semantic",
            source="stitchrip",
            confidence=0.9,
            verification="direct_observation",
            tags=["note", "typed"],
        )
        return f"noted as {memory_id}."

    def _register_version(self) -> str:
        from ..root.brogue import VERSION
        return VERSION

    # ------------------------------------------------------------- the trace
    def audit(self, count: int = 10) -> str:
        records = self.bridge.audit(count)
        if not records:
            return "no crossings yet; every vera verb writes one."
        lines = [f"{len(records)} trace(s), newest first ({self.bridge.log_path}):"]
        for record in records:
            lines.append(
                f"  {record['trace_id']}  tick {record['tick']:<4} {record['status']:<7} "
                f"{record['verb']:<7} {record['elapsed_ms']:>7.2f}ms  {record['result'][:44]}"
            )
        return "\n".join(lines)

    def trace(self, trace_id: str) -> str:
        record = self.bridge.trace(trace_id)
        if record is None:
            return f"no trace {trace_id!r} in this session or on disk."
        return "\n".join(f"  {key:<10} {value!r}" for key, value in record.items())


# ---------------------------------------------------------------- shell builtin
def attach(shell: Any, home: str | Path | None = None) -> VeraSession:
    """Give a shell a Vera. Reuses the one already attached, if any."""
    existing = getattr(shell, "vera", None)
    if isinstance(existing, VeraSession):
        return existing
    session = VeraSession(home)
    shell.vera = session
    return session


def _home_for(shell: Any) -> Path:
    """Her codex lives beside the shell's own config, not in a temp dir.

    A shell whose config home is part of a test gets its codex there too, so a
    test never writes into the real home.
    """
    config_home = getattr(shell, "config_home", None)
    if config_home:
        return Path(config_home) / "vera"
    return DEFAULT_HOME


def _through(shell: Any, session: VeraSession, verb: str, **kwargs: Any) -> int:
    """Run one verb through the bridge and show which trace it produced.

    The trace line is printed on every path, including failure, because the
    point of the contract is that the shell and the core agree on what
    happened — not that the happy path looks tidy.
    """
    result = session.bridge.call(verb, **kwargs)
    shell.write(result.text)
    shell.write(f"  trace   {result.trace.trace_id} {result.trace.status} "
                f"{result.trace.elapsed_ms:.2f}ms")
    if result.trace.status == "refused":
        return 2
    return 0 if result.ok else 1


def cmd_vera(shell: Any, args: list[str], stdin: str | None) -> int:
    session = getattr(shell, "vera", None) or attach(shell, _home_for(shell))
    if not args:
        args = ["status"]
    sub, rest = args[0], args[1:]

    if sub in ("help", "--help", "-h"):
        shell.write(USAGE)
        return 0
    if sub == "status":
        return _through(shell, session, "status")
    if sub == "tick":
        count = 1
        if rest:
            try:
                count = int(rest[0])
            except ValueError:
                shell.fail(f"vera: tick wants a number, not {rest[0]!r}")
                return 2
        return _through(shell, session, "tick", count=count)
    if sub == "look":
        return _through(shell, session, "look")
    if sub == "mood":
        return _through(shell, session, "mood")
    if sub == "hold":
        if not rest:
            shell.fail("vera: hold wants a concept to keep in mind")
            return 2
        weight = 5.0
        if len(rest) > 1:
            try:
                weight = float(rest[1])
            except ValueError:
                shell.fail(f"vera: hold wants a number, not {rest[1]!r}")
                return 2
        return _through(shell, session, "hold", concept=rest[0], weight=weight)
    if sub == "recall":
        query = " ".join(rest).strip()
        if not query:
            shell.fail("vera: recall wants words to search for")
            return 2
        return _through(shell, session, "recall", query=query)
    if sub == "why":
        return _through(shell, session, "why")
    if sub == "note":
        text = " ".join(rest).strip() or (stdin or "").strip()
        if not text:
            shell.fail("vera: note wants something to write down")
            return 2
        return _through(shell, session, "note", text=text)
    if sub == "audit":
        count = 10
        if rest:
            try:
                count = int(rest[0])
            except ValueError:
                shell.fail(f"vera: audit wants a number, not {rest[0]!r}")
                return 2
        shell.write(session.audit(count))
        return 0
    if sub == "trace":
        if not rest:
            shell.fail("vera: trace wants a trace id, e.g. vera trace t0001")
            return 2
        shell.write(session.trace(rest[0]))
        return 0

    shell.fail(f"vera: unknown subcommand {sub!r}")
    shell.write(USAGE)
    return 2


def register() -> bool:
    """Add `vera` to StitchRIP's registry. False if the host is not installed."""
    try:
        from stitchreaperos.terminal import commands as command_module
    except Exception:
        return False
    if "vera" in command_module.COMMANDS:
        return True
    command_module.command(
        "vera",
        summary="talk to Vera Bishop: status, tick, look, mood, recall, why, note, audit",
        usage="vera [status|tick N|look|mood|recall Q|why|note TEXT|audit N|trace ID|help]",
        group="vera",
        detail=USAGE,
    )(cmd_vera)
    command_module.LOOKUP.setdefault("bishop", "vera")
    return True


def install(shell: Any, home: str | Path | None = None) -> VeraSession | None:
    """Register the builtin and attach a session. Safe to call more than once."""
    if not register():
        shell.fail("vera: StitchReaperOS is not importable, so there is no shell to attach to.")
        return None
    session = attach(shell, home or _home_for(shell))
    return session
