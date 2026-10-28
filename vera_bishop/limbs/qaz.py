"""Limbs — QAZ at the StitchRIP prompt.

The persona repository (``split_repos/qaz-persona``) holds QAZ's behaviour: her
voice, the two boundaries, the tutor ladder, the prerequisites walker and the
ROE-first simulator. This limb is the wiring the terminal needs and nothing
more:

* ``qaz`` is a builtin in the same registry ``vera`` uses, so the student talks
  to her in the shell that already exists;
* her memory is the codex, read through :class:`ScopedSearch`, which holds the
  allow-list ``qaz-persona`` plus ``qaz-academy`` and refuses ``vera-bishop``
  before any query — the persona cannot even ask for Vera's;
* her citations are resolved against what was actually ingested: the lesson
  pack record, and the ``#part-NNNN-of-NNNN`` record of ``academy.json`` that
  contains the lesson id, with that part's stored character offsets.

Two things this file deliberately does not do. It does not enable the lab: the
owner has not asked for it to be on, so ``qaz lab enable`` is a typed act and
the default is off. And it does not invent a lesson: with no ingested records
there is no track, and the turn carries no citation.
"""
from __future__ import annotations

import importlib
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from ..branches.memory.codex_bridge import CodexBridge
from ..vendor.veracodex.errors import VeraCodexError

QAZ_SCOPE = "qaz-persona"
VERA_SCOPE = "vera-bishop"

#: QAZ Academy's published curriculum: QAZ's own teaching corpus, ingested into
#: its own scope with ``tools/ingest --scope qaz-academy``. She belongs to the
#: persona; she teaches from the academy. Both are hers to read, and neither is
#: Vera's. Writes stay an explicit host act.
ACADEMY_SCOPE = "qaz-academy"

#: Every scope this persona may read. ``vera-bishop`` is deliberately absent:
#: the refusal is an allow-list, so adding a scope is a code change, not a typo
#: in a query.
QAZ_SCOPES: tuple[str, ...] = (QAZ_SCOPE, ACADEMY_SCOPE)

USAGE = """\
qaz                       opening and the question she always asks first
qaz say TEXT              one student turn through the tutor policy
qaz next                  the next lesson on the derived track, with its citation
qaz track [N]             the ordered prerequisite track (N steps, default 8)
qaz done LESSON_ID        record a lesson complete; that is what shortens the track
qaz cite LESSON_ID        where that lesson actually is in ingested memory
qaz status                attempts, track position, lab state, memory scope
qaz lab                   the lab's state; it is off until enabled
qaz lab enable | off      the owner's switch (off by default)
qaz lab roe ID TARGET BY ACTIONS...
qaz lab list|read PATH|scan
"""


class ScopeRefused(PermissionError):
    """A read was attempted against a memory scope this persona does not own."""


@dataclass
class ScopedSearch:
    """One persona, a fixed set of scopes, and no way to widen it at call time.

    ``readable`` is the allow-list: ``qaz-persona`` and ``qaz-academy`` for QAZ.
    ``search`` takes no required scope, and a scope argument is checked against
    the allow-list before any query runs, so a caller cannot reach across to
    Vera by passing a string. ``vera-bishop`` is refused by construction, not by
    convention.
    """

    bridge: CodexBridge
    scope: str = QAZ_SCOPE
    readable: tuple[str, ...] = QAZ_SCOPES
    queries: list[tuple[str, str]] = field(default_factory=list)

    def assert_scope(self, requested: str) -> str:
        if requested not in self.readable:
            raise ScopeRefused(
                f"this persona may read {', '.join(self.readable)} "
                f"and may not read {requested!r}"
            )
        return requested

    def search(self, query: str, *, scope: str | None = None, limit: int = 5) -> list[dict[str, Any]]:
        """Search one readable scope, or every readable scope when none is named.

        The unnamed form is what a tutor needs: ask about algorithms and the
        answer may be in the academy corpus or in a persona note. It still
        cannot reach Vera, because the readable set is fixed at construction.
        """
        if not query.strip():
            return []
        targets = [scope] if scope is not None else list(self.readable)
        hits: list[tuple[float, dict[str, Any]]] = []
        for target in targets:
            resolved = self.assert_scope(target)
            self.queries.append((query, resolved))
            try:
                result = self.bridge.service.recall_memory(
                    query=query, limit=limit, scope=resolved
                )
            except VeraCodexError:
                continue
            for hit in result.get("results", []):
                score = float(hit.get("retrieval", {}).get("score", 0.0))
                hits.append((score, hit))
        hits.sort(key=lambda item: (-item[0], str(item[1].get("memory_id", ""))))
        return [hit for _, hit in hits[:limit]]

    def records(self, *, scope: str | None = None, limit: int = 10_000) -> list[dict[str, Any]]:
        """Records in one readable scope, for evidence walks. Still allow-listed."""
        target = self.assert_scope(scope or ACADEMY_SCOPE)
        try:
            loaded = self.bridge.service._load_records(scope=target)
        except VeraCodexError:
            return []
        return [record.to_dict() for record in loaded][:limit]

    def sources(self, *, scope: str | None = None) -> tuple[str, ...]:
        return tuple(str(record.get("source", "")) for record in self.records(scope=scope))

    def remember(self, content: str, *, kind: str = "semantic", source: str = "qaz", tags: Iterable[str] = ()) -> str:
        """Write a persona record. There is no scope argument: it is her own."""
        self.assert_scope(self.scope)
        return self.bridge.remember(
            content=content, kind=kind, source=source, tags=tuple(tags)
        )


# --------------------------------------------------------------------- persona
def _persona_home() -> Path | None:
    """Find the persona checkout without pretending it is installed.

    ``QAZ_PERSONA_HOME`` is explicit. Otherwise the repository layout is used:
    ``split_repos/qaz-persona`` beside ``vera_bishop``. That directory is not
    part of the main checkout's history (it is its own repository), so an
    absent directory is a normal state, not a broken install.
    """
    explicit = os.environ.get("QAZ_PERSONA_HOME")
    candidates = [Path(explicit).expanduser()] if explicit else []
    candidates.append(Path(__file__).resolve().parents[2] / "split_repos" / "qaz-persona")
    for candidate in candidates:
        if (candidate / "qaz_persona" / "__init__.py").is_file():
            return candidate
    return None


_PERSONA: Mapping[str, Any] | None = None


def persona() -> Mapping[str, Any]:
    """Import the persona package, or explain precisely why it is unavailable."""
    global _PERSONA
    if _PERSONA is not None:
        return _PERSONA
    home = _persona_home()
    if home is None:
        raise RuntimeError(
            "the qaz-persona checkout is not present; set QAZ_PERSONA_HOME to it "
            "(expected split_repos/qaz-persona beside vera_bishop)"
        )
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    module = importlib.import_module("qaz_persona")
    _PERSONA = {
        "module": module,
        "home": home,
        "academy_module": importlib.import_module("qaz_persona.academy"),
        "identity": importlib.import_module("qaz_persona.identity"),
        "lab": importlib.import_module("qaz_persona.lab"),
        "session": importlib.import_module("qaz_persona.session"),
        "tutor": importlib.import_module("qaz_persona.tutor"),
    }
    return _PERSONA


def _academy_path(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    root = Path(__file__).resolve().parents[2]
    return root / "qaz_academy" / "data" / "academy.json"


def _spans_from(records: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    """Map a lesson pack path to the record that actually stores it.

    A one-record pack has no character span; a chunk of ``academy.json`` does,
    and carries ``part``/``parts`` as well. Both shapes are kept as they are, so
    a citation never claims an offset the codex did not store.
    """
    spans: dict[str, Mapping[str, Any]] = {}
    for record in records:
        source = str(record.get("source", ""))
        path = source.split(":", 1)[-1].split("#", 1)[0]
        if "#part-" in source:
            continue
        if not path:
            continue
        spans.setdefault(
            path,
            {
                "source": source,
                "memory_id": record.get("memory_id"),
                "char_start": record.get("metadata", {}).get("char_start"),
                "char_end": record.get("metadata", {}).get("char_end"),
            },
        )
    return spans


@dataclass
class QazAtThePrompt:
    """The object a shell holds: persona session plus a scope-locked memory."""

    memory: ScopedSearch
    session: Any
    academy: Any
    index: Any
    records: list[dict[str, Any]] = field(default_factory=list)
    completed: set[str] = field(default_factory=set)
    _lab_notes: list[str] = field(default_factory=list)

    #: The tag and the sentence a completion record carries. One is for a human
    #: reading her memory, the other for the code that derives the track.
    COMPLETION_TAG = "completed"

    @classmethod
    def _completed_from(cls, records: Iterable[Mapping[str, Any]], academy: Any) -> set[str]:
        """Lesson ids the record set explicitly marks complete.

        Only an explicit completion record counts; an ingested lesson pack is
        availability, not mastery. Ids that are not in the curriculum are
        ignored rather than allowed to break a track after a curriculum change.
        """
        known = set(academy.lessons)
        found: set[str] = set()
        for record in records:
            for tag in record.get("tags", []) or []:
                text = str(tag)
                if text.startswith(cls.COMPLETION_TAG + ":"):
                    candidate = text.split(":", 1)[1].strip()
                    if candidate in known:
                        found.add(candidate)
        return found

    @classmethod
    def open(
        cls,
        *,
        codex_home: str | Path | None = None,
        student: str = "student",
        academy_path: str | Path | None = None,
        completed: Iterable[str] = (),
    ) -> "QazAtThePrompt":
        parts = persona()
        bridge = CodexBridge(codex_home, scope=QAZ_SCOPE)
        memory = ScopedSearch(bridge=bridge, scope=QAZ_SCOPE)
        records = memory.records(scope=ACADEMY_SCOPE)
        academy_module = parts["academy_module"]
        # Prefer the document as it was actually ingested: its parts are the
        # evidence the citations point at. The file on disk is the fallback for
        # a checkout whose corpus has not been ingested yet. A stale or partial
        # ingest fails closed inside ``from_records`` rather than half-loading.
        try:
            academy = academy_module.Academy.from_records(records)
        except academy_module.CurriculumError:
            academy = academy_module.Academy.from_path(_academy_path(academy_path))
        index = parts["academy_module"].LessonIndex.for_session(
            academy,
            sources=[str(record.get("source", "")) for record in records],
            spans=_spans_from(records),
            completed=completed,
        )
        session = parts["session"].QazSession(
            student=student, memory=memory, curriculum=index
        )
        completed_records = memory.records(scope=QAZ_SCOPE)
        return cls(
            memory=memory,
            session=session,
            academy=academy,
            index=index,
            records=records,
            completed=cls._completed_from(completed_records, academy),
        )

    # --------------------------------------------------------------- progress
    def derived(self, limit: int | None = None) -> Any:
        """The track as the record set leaves it: proven steps removed."""
        return self.academy.personal_track(completed=sorted(self.completed), limit=limit)

    def mark_done(self, lesson_id: str) -> str:
        """Record that the student finished a lesson, in QAZ's own scope.

        This is the only thing that removes a prerequisite from the track. The
        record is written before the in-memory set changes, so a re-opened
        session derives the same track from the stored sentence.
        """
        try:
            lesson = self.academy.get(lesson_id)
        except Exception as exc:
            return f"refused: {exc}"
        self.memory.remember(
            f"completed {lesson.id} — {lesson.title}",
            source="qaz:progress",
            tags=[f"{self.COMPLETION_TAG}:{lesson.id}", "progress"],
        )
        self.completed.add(lesson.id)
        return f"recorded {lesson.id} complete ({len(self.completed)} so far)."

    # -------------------------------------------------------------- the verbs
    def opening(self) -> str:
        return f"{self.session.opening()}\n  scope   {QAZ_SCOPE}"

    def say(self, text: str) -> str:
        lesson = self.index.find(text)
        if lesson is None:
            derived = self.derived(limit=1)
            if derived.steps:
                lesson = self.index.ref_for(derived.steps[0].lesson)
        turn = self.session.say(text, lesson=lesson)
        lines = [turn.text]
        if turn.citation:
            lines.append(f"  cite    {turn.citation}")
        lines.append(f"  move    {turn.move.value}" + (" (refused)" if not turn.allowed else ""))
        return "\n".join(lines)

    def next_lesson(self) -> str:
        derived = self.derived(limit=1)
        if not derived.steps:
            return "no lesson left on the derived track; every lesson in it is proved complete."
        ref = self.index.ref_for(derived.steps[0].lesson)
        located = self.locate(ref.lesson_id)
        return (
            f"{ref.lesson_id}  {ref.title}\n"
            f"  cite    {ref.citation}\n"
            f"  record  {located}"
        )

    def track(self, limit: int = 8) -> str:
        derived = self.derived()
        if not derived.steps:
            return "the track is empty: every lesson in it is proved complete."
        lines = [
            f"personal track — {derived.track}, {len(derived.steps)} step(s), "
            f"evidence={derived.evidence}"
        ]
        for step in list(derived.steps)[:limit]:
            skipped = f"  (met: {', '.join(step.skipped_prereqs)})" if step.skipped_prereqs else ""
            lines.append(f"  {step.order}. {step.lesson.id}  {step.lesson.title}{skipped}")
        if len(derived.steps) > limit:
            lines.append(f"  … {len(derived.steps) - limit} more")
        return "\n".join(lines)

    def cite(self, lesson_id: str) -> str:
        return self.locate(lesson_id)

    def status(self) -> str:
        state = self.session.status()
        lines = [
            "QAZ — tutor, QAZ Academy programming",
            f"  scope    {QAZ_SCOPE}  ->  {ACADEMY_SCOPE}"
            f"  ({len(self.records)} record(s) readable)",
            f"  turns    {state['turns']}   attempts {state['attempts']}",
            f"  track    {state['track']}  next {self._next_id()}",
            f"  lab      {'enabled' if state['lab_enabled'] else 'disabled (default)'}"
            f"   roe {state['roe'] or 'none'}",
        ]
        return "\n".join(lines)

    def locate(self, lesson_id: str) -> str:
        """Where a lesson id is in ingested memory, in the stored words.

        The pack record is one record, or a chunk of ``academy.json``. Both are
        named by the label the codex wrote; a part also names its offsets. If
        neither is present the answer is that it is not ingested, not a guess.
        """
        try:
            lesson = self.academy.get(lesson_id)
        except Exception as exc:
            return f"{lesson_id}: {exc}"
        lines: list[str] = []
        for record in self.records:
            source = str(record.get("source", ""))
            if source.split(":", 1)[-1] == lesson.path:
                lines.append(
                    f"{source}  ({len(str(record.get('content', '')))} chars, verbatim)"
                )
        needle = f'"{lesson_id}"'
        for record in self.records:
            source = str(record.get("source", ""))
            if "#part-" not in source:
                continue
            if not source.split(":", 1)[-1].split("#", 1)[0].endswith("data/academy.json"):
                continue
            content = str(record.get("content", ""))
            offset = content.find(needle)
            if offset < 0:
                continue
            meta = record.get("metadata", {})
            start = int(meta.get("char_start", 0)) + offset
            lines.append(
                f"{source}  char {start}..{start + len(needle)} "
                f"of part {meta.get('part')}/{meta.get('parts')}"
            )
        if not lines:
            return f"{lesson_id}: not in the ingested record set (no citation)."
        return "\n".join(lines)

    def _next_id(self) -> str:
        derived = self.derived(limit=1)
        return derived.steps[0].lesson.id if derived.steps else "—"

    # -------------------------------------------------------------------- lab
    def lab(self, args: list[str]) -> tuple[str, int]:
        parts = persona()
        if not args or args[0] == "status":
            enabled = self.session.lab_enabled
            roe = self.session.roe
            return (
                "lab: " + ("enabled" if enabled else "disabled by default")
                + f"   roe {roe.engagement_id if roe else 'none'}"
                + "\n  simulator only: list/read/scan over lab:// fixtures; no host, no network",
                0,
            )
        verb = args[0]
        if verb == "enable":
            self.session.enable_lab(enabled=True)
            return (
                "lab enabled for this session. Attach an ROE before any action; "
                "every action is logged and nothing leaves the simulator.",
                0,
            )
        if verb == "off":
            self.session.enable_lab(enabled=False)
            return "lab disabled.", 0
        if verb == "roe":
            if len(args) < 5:
                return "usage: qaz lab roe ID lab://target AUTHORISED_BY ACTION [ACTION...]", 2
            engagement = parts["lab"].RulesOfEngagement(
                engagement_id=args[1],
                target=args[2],
                authorized_by=args[3],
                allowed_actions=frozenset(action.casefold() for action in args[4:]),
            )
            try:
                engagement.validated()
            except parts["lab"].LabRefused as exc:
                return f"ROE refused: {exc}", 2
            self.session.attach_roe(engagement)
            return f"ROE {engagement.engagement_id} attached to {engagement.target}; lab still off unless enabled.", 0
        if verb in ("open", "start"):
            try:
                lab = self.session.open_lab(confirmed=True)
            except PermissionError as exc:
                return f"refused: {exc}", 2
            except parts["lab"].LabRefused as exc:
                return f"refused: {exc}", 2
            return f"lab open: {lab.roe.engagement_id}, {lab.remaining} action(s) in budget", 0
        if verb in ("list", "read", "scan"):
            if self.session.lab is None:
                try:
                    self.session.open_lab(confirmed=True)
                except (PermissionError, parts["lab"].LabRefused) as exc:
                    return f"refused: {exc}", 2
            result = self.session.lab_action(verb, args[1] if len(args) > 1 else "")
            if not result.allowed:
                return f"refused: {result.reason}", 2
            return result.output, 0
        return f"qaz lab: unknown action {verb!r}\n{USAGE}", 2


# ------------------------------------------------------------------- the shell
def _home_for(shell: Any) -> Path:
    config_home = getattr(shell, "config_home", None)
    base = Path(config_home) if config_home else Path.home() / ".vera_codex"
    return base / "qaz"


def attach(shell: Any, *, codex_home: str | Path | None = None) -> QazAtThePrompt:
    existing = getattr(shell, "qaz", None)
    if isinstance(existing, QazAtThePrompt):
        return existing
    session = QazAtThePrompt.open(codex_home=codex_home if codex_home else _home_for(shell))
    shell.qaz = session
    return session


def cmd_qaz(shell: Any, args: list[str], stdin: str | None) -> int:
    try:
        session = getattr(shell, "qaz", None) or attach(shell)
    except RuntimeError as exc:
        shell.fail(f"qaz: {exc}")
        return 2
    if not args:
        shell.write(session.opening())
        return 0
    sub, rest = args[0], args[1:]
    if sub in ("help", "--help", "-h"):
        shell.write(USAGE)
        return 0
    if sub in ("status", "whoami"):
        shell.write(session.status())
        return 0
    if sub == "next":
        shell.write(session.next_lesson())
        return 0
    if sub == "track":
        limit = 8
        if rest:
            try:
                limit = int(rest[0])
            except ValueError:
                shell.fail(f"qaz: track wants a number, not {rest[0]!r}")
                return 2
        shell.write(session.track(limit))
        return 0
    if sub == "cite":
        if not rest:
            shell.fail("qaz: cite wants a lesson id, e.g. qaz cite PROG-L0-01-01")
            return 2
        shell.write(session.cite(rest[0]))
        return 0
    if sub in ("done", "complete"):
        if not rest:
            shell.fail("qaz: done wants a lesson id, e.g. qaz done PROG-L0-01-01")
            return 2
        text = session.mark_done(rest[0])
        shell.write(text)
        return 2 if text.startswith("refused:") else 0
    if sub == "lab":
        text, status = session.lab(rest)
        shell.write(text)
        return status
    if sub == "say":
        text = " ".join(rest).strip() or (stdin or "").strip()
    else:
        text = " ".join(args).strip()
    if not text:
        shell.fail("qaz: say something the student would say")
        return 2
    shell.write(session.say(text))
    return 0


def register() -> bool:
    """Add `qaz` to StitchRIP's registry. False if the host is not installed."""
    try:
        from stitchreaperos.terminal import commands as command_module
    except Exception:
        return False
    if "qaz" in command_module.COMMANDS:
        return True
    groups = getattr(command_module, "GROUPS", ())
    if all(key != "qaz" for key, _ in groups):  # help must be able to list the group
        command_module.GROUPS = (*groups, ("qaz", "the teaching persona"))
    command_module.command(
        "qaz",
        summary="talk to QAZ: the QAZ Academy tutor, with her track and citation",
        usage="qaz [say TEXT|next|track N|done LESSON|cite LESSON|status|lab ...]",
        group="qaz",
        detail=USAGE,
    )(cmd_qaz)
    command_module.LOOKUP.setdefault("tutor", "qaz")
    return True


def install(shell: Any, home: str | Path | None = None) -> QazAtThePrompt | None:
    """Register the builtin and attach a session. Safe to call more than once."""
    if not register():
        shell.fail("qaz: StitchReaperOS is not importable, so there is no shell to attach to.")
        return None
    return attach(shell, codex_home=home)


__all__ = [
    "QAZ_SCOPE",
    "VERA_SCOPE",
    "QazAtThePrompt",
    "ScopeRefused",
    "ScopedSearch",
    "attach",
    "cmd_qaz",
    "install",
    "persona",
    "register",
]
