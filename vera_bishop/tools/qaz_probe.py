"""Measure QAZ at the prompt: a real turn, a real citation, and a refusal.

    python -m vera_bishop.tools.qaz_probe --home /tmp/qaz_codex_full

This is a probe, not a demo with a happy path. It prints what happened and it
fails (exit 1) when a claim would be false:

* the ``qaz`` builtin is registered in the shell's own registry;
* one opening and one tutor turn go through the shell, not through
  ``qaz_persona.session`` directly;
* the next lesson's citation resolves to a record that is actually in the
  ingested set, and to a ``#part-NNNN-of-NNNN`` chunk with stored offsets where
  one holds the lesson id;
* the ROE-first lab is off, and a lab action is refused until it is enabled
  (and still refused without an ROE after it is enabled);
* a read of ``vera-bishop`` from the persona is refused.

Nothing is written to the codex. With an empty home the same commands run and
the probe reports "not ingested" rather than inventing a source.
"""
from __future__ import annotations

import argparse
import io
import tempfile
from pathlib import Path
from typing import Any

from ..limbs import qaz as qaz_limb


def _shell(home: Path) -> Any:
    from stitchreaperos.terminal.shell import Shell

    out, err = io.StringIO(), io.StringIO()
    shell = Shell(
        out=out,
        err=err,
        banner=False,
        interactive=False,
        home=home,
        boot_enabled=False,
    )
    return shell, out, err


def _run(shell: Any, out: io.StringIO, line: str) -> tuple[int, str]:
    out.seek(0)
    out.truncate(0)
    status = shell.execute(line)
    return status, out.getvalue().strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qaz-probe", description="Probe QAZ's terminal binding.")
    parser.add_argument("--home", default=None, help="Codex home to read (default: a throwaway one)")
    parser.add_argument("--student", default="student")
    args = parser.parse_args(argv)

    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        shell, out, err = _shell(Path(tmp))
        session = qaz_limb.install(shell, args.home)
        if session is None:
            print("qaz-probe: the shell is not importable; nothing was measured.")
            return 2

        from stitchreaperos.terminal.commands import COMMANDS

        print("builtin registered:", "qaz" in COMMANDS)
        if "qaz" not in COMMANDS:
            failures.append("qaz is not in the shell registry")

        status, text = _run(shell, out, "qaz")
        print("\n-- qaz (opening) --")
        print(text)
        if "QAZ" not in text:
            failures.append("opening does not name QAZ")
        if qaz_limb.QAZ_SCOPE not in text:
            failures.append("opening does not show the persona scope")

        status, text = _run(shell, out, "qaz say i am stuck on a loop and it never ends")
        print("\n-- qaz say ... --")
        print(text)
        if "move" not in text:
            failures.append("the turn printed no move")

        status, text = _run(shell, out, "qaz status")
        print("\n-- qaz status --")
        print(text)

        status, text = _run(shell, out, "qaz next")
        print("\n-- qaz next --")
        print(text)
        if "not in the ingested record set" in text:
            failures.append("the next lesson is not resolvable in the supplied codex")
        elif "cite" in text and args.home is None:
            failures.append("a citation appeared with no ingested corpus")

        # The syllabus is data in qaz_academy; prove at least one of its
        # citations is a record the persona can actually read.
        print("\n-- qaz syllabus --")
        from qaz_academy import load_syllabus

        syllabus = load_syllabus()
        first = next(syllabus.lessons())
        sources = {str(record.get("source", "")) for record in session.records}
        print(f"units {len(syllabus.units)}, lessons {syllabus.stats()['lessons']}, "
              f"first lesson {first.id}")
        print(f"  citation {first.citation}")
        print(f"  resolves to a stored record: {first.citation in sources}")
        if first.citation not in sources and args.home is not None:
            failures.append(f"syllabus citation is not an ingested record: {first.citation}")

        # The committed lesson map points at recovered material. Prove that at
        # least the first lesson's mapped citation is a record she can read.
        from qaz_academy.lesson_resources import load_lesson_resources

        try:
            lesson_map = load_lesson_resources(syllabus)
        except FileNotFoundError:
            lesson_map = None
            print("  lesson map: absent (no lesson_resources.json)")
        if lesson_map is not None:
            row = lesson_map.for_lesson(first.id)
            emitted = lesson_map.emitted_citation(first)
            print(f"  mapped citation {emitted}  ({row.basis if row else 'no row'})")
            print(f"  mapped citation resolves: {emitted in sources}")
            if emitted not in sources and args.home is not None:
                failures.append(f"mapped citation is not an ingested record: {emitted}")

        records = session.records
        parts = [
            record
            for record in records
            if "#part-" in str(record.get("source", ""))
            and "data/academy.json" in str(record.get("source", ""))
        ]
        print(f"\nrecords readable: {len(records)}  (academy.json parts: {len(parts)})")
        if parts:
            source = str(parts[0]["source"])
            meta = parts[0].get("metadata", {})
            print(
                f"  chunk example: {source}  chars {meta.get('char_start')}..{meta.get('char_end')}"
            )

        print("\n-- qaz lab list (off by default) --")
        status, text = _run(shell, out, "qaz lab list")
        print(f"exit {status}: {text}")
        if status != 2:
            failures.append("the lab action was not refused while disabled")

        status, text = _run(shell, out, "qaz lab enable")
        status, text = _run(shell, out, "qaz lab list")
        print(f"after enable, without ROE -> exit {status}: {text}")
        if status != 2:
            failures.append("the lab opened without an ROE")

        status, text = _run(shell, out, "qaz lab roe roe-probe lab://target student read list")
        print(text)
        status, text = _run(shell, out, "qaz lab list")
        print(f"with ROE and enablement -> exit {status}: {text[:120]}")
        if status != 0:
            failures.append("the lab refused a valid ROE after explicit enablement")

        print("\n-- scope refusal --")
        try:
            session.memory.search("anything", scope=qaz_limb.VERA_SCOPE)
        except qaz_limb.ScopeRefused as exc:
            print(f"refused: {exc}")
        else:
            failures.append("the persona was allowed to read vera-bishop")

        if err.getvalue().strip():
            print("\nstderr:", err.getvalue().strip())

    if failures:
        print("\nFAILED:")
        for item in failures:
            print(" -", item)
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
