"""Tools — recover the numbered Vera modules that survive only as text.

Eleven modules (`core/cognition/milestone.py`, `core/learning/*.py`) plus an
integration test exist nowhere as `.py`. They were pasted, fenced, into
`New Text Document (n).txt` files inside `VERA.zip` and `VPmodules.zip`. Reading
those by hand across 150 look-alike files is the exact problem this tool
removes.

It is a **quarantine**, not an import path. Output goes to `archive_extract/`,
never into `vera_bishop/`, because the recovered code was written against a
tree that no longer exists and must not quietly become part of the running
system. Recovery means: the text is where a reader can see it, with provenance
back to the archive and file it came from, and an honest record of whether it
even parses.

Duplicates are resolved by content length, not by file order, so the same
inputs always produce the same tree.

Usage:
    python3 -m vera_bishop.tools.text_modules
    python3 -m vera_bishop.tools.text_modules --check
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUTDIR = ROOT / "archive_extract" / "vera_core_v1"
PROVENANCE = "PROVENANCE.json"

#: Fenced blocks in the recovered text use CRLF, which is why a naive
#: ```python\n...``` regex finds none of them.
FENCE = re.compile(r"```[ \t]*(?:python|py)?[ \t]*\r?\n(.*?)```", re.S)
MODULE = re.compile(r"Module:\s*(\d+)")
DECLARED = re.compile(r"Vera Bishop\s*[—–-]\s*([\w./]+\.py)")

#: Below this a block is a fragment quoted in prose, not a module.
MIN_LINES = 40

#: The fence regex captures up to the closing ```, and some pastes carry the
#: closing quote of a docstring *after* the fence. That leaves one stray `"""`
#: line at the end of an otherwise complete module, which makes `compile()`
#: report "unterminated triple-quoted string literal" and the module look
#: truncated. It is a paste artifact, not code.
#:
#: It is only ever removed when it is *provable* that nothing is missing: the
#: body does not parse as it stands, the final line is exactly that quote, and
#: deleting it makes the body parse. A body that is genuinely cut off fails
#: that last test and stays truncated, which is why module 102 needed nine
#: lines of evidence and no inference.
ARTIFACT = '"""'


@dataclass
class Block:
    module: int
    path: str
    source_zip: str
    source_entry: str
    body: str

    @property
    def lines(self) -> int:
        return self.body.count("\n") + 1

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.body.encode("utf-8")).hexdigest()


def discover(root: Path) -> list[Path]:
    return sorted(
        (p for p in root.rglob("*.zip") if p.is_file() and ".git" not in p.parts),
        key=lambda p: str(p.relative_to(root)),
    )


def read_blocks(root: Path) -> list[Block]:
    blocks: list[Block] = []
    for archive_path in discover(root):
        try:
            archive = zipfile.ZipFile(archive_path)
        except Exception:
            continue  # a corrupt archive is the inventory's finding, not ours
        with archive:
            for entry in sorted(archive.namelist()):
                if not entry.lower().endswith(".txt"):
                    continue
                try:
                    text = archive.read(entry).decode("utf-8", "replace")
                except Exception:
                    continue
                fences = FENCE.findall(text)
                if not fences:
                    # Modules 107-109 were pasted whole, with no fence at all.
                    # The file is the module when it opens on its own docstring.
                    whole = text.replace("\r\n", "\n").replace("\r", "\n").strip()
                    if whole.startswith('"""'):
                        fences = [whole]
                for raw in fences:
                    body = raw.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
                    if body.count("\n") < MIN_LINES:
                        continue
                    number = MODULE.search(body)
                    declared = DECLARED.search(body)
                    if not number or not declared:
                        continue
                    blocks.append(Block(
                        module=int(number.group(1)),
                        path=declared.group(1),
                        source_zip=str(archive_path.relative_to(root)),
                        source_entry=entry,
                        body=body,
                    ))
    return blocks


def inspect(body: str, path: str) -> tuple[bool, str | None]:
    try:
        compile(body, path, "exec")
    except SyntaxError as exc:
        return False, f"{exc.msg} (line {exc.lineno})"
    return True, None


def repair(body: str, path: str) -> tuple[str, str | None]:
    """Strip one stray trailing fence quote, if doing so is what proves it stray.

    Returns `(body, note)`. `note` is `None` when nothing was removed. The
    transformation is lossless in the only sense that matters: the module then
    compiles, and its own `self_test()` — written by its author — still runs.
    """
    if inspect(body, path)[0]:
        return body, None
    stripped = body.rstrip("\n")
    if not stripped.endswith(ARTIFACT):
        return body, None
    lines = stripped.split("\n")
    if lines[-1].strip() != ARTIFACT:
        return body, None  # the quote shares a line with code; leave it alone
    candidate = "\n".join(lines[:-1]).rstrip("\n") + "\n"
    if not inspect(candidate, path)[0]:
        return body, None  # still broken, so the cut is real
    return candidate, (
        "trailing fence artifact removed: the paste appended one closing "
        f"triple quote on line {len(lines)}; without it the body compiles"
    )


def select(blocks: list[Block]) -> list[tuple[Block, int, int]]:
    """One block per module: the longest copy that parses.

    The same module appears in both `VERA.zip` and `VPmodules.zip` and under
    several `New Text Document` names, and some copies are truncated. So the
    choice is made on evidence: prefer a copy that compiles (after the one
    allowed repair), then the longest, then the archive order, which keeps the
    result independent of the filesystem.
    """
    grouped: dict[int, list[Block]] = {}
    for block in blocks:
        grouped.setdefault(block.module, []).append(block)
    chosen: list[tuple[Block, int, int]] = []
    for module in sorted(grouped):
        candidates = grouped[module]
        # Judge each copy by what would actually be written, so a long copy that
        # only needed its trailing fence quote removed is not beaten by a short
        # copy that happened to parse as pasted.
        checked = [(inspect(repair(b.body, b.path)[0], b.path)[0], b) for b in candidates]
        parsing = [b for ok, b in checked if ok]
        pool = parsing or [b for _, b in checked]
        pool.sort(key=lambda b: (-b.lines, b.source_zip, b.source_entry))
        chosen.append((pool[0], len(candidates), len(parsing)))
    return chosen


def build(root: Path) -> tuple[dict[str, str], dict]:
    """Return (relative path -> source text, provenance document)."""
    files: dict[str, str] = {}
    records = []
    for block, copies, parsing in select(read_blocks(root)):
        text, note = repair(block.body, block.path)
        parses, error = inspect(text, block.path)
        files[block.path] = text
        record = {
            "module": block.module,
            "path": block.path,
            "source_zip": block.source_zip,
            "source_entry": block.source_entry,
            "lines": text.count("\n") + 1,
            "bytes": len(text.encode("utf-8")),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "parses": parses,
            "parse_error": error,
            "copies_found": copies,
            "copies_parsing": parsing,
            "truncated": not parses,
        }
        if note:
            # Keep the paste digest too: the repair is auditable, not destructive.
            record["repaired"] = note
            record["sha256_recovered"] = block.sha256
            record["notes_recovered"] = block.lines
        records.append(record)
    doc = {
        "generated_by": "vera_bishop/tools/text_modules.py",
        "note": ("Recovered from fenced text only. Quarantined: not imported by "
                 "vera_bishop, and not proof that the code is correct."),
        "module_count": len(records),
        "total_lines": sum(r["lines"] for r in records),
        "parsing": sum(1 for r in records if r["parses"]),
        "truncated": sorted(r["module"] for r in records if r["truncated"]),
        "modules": records,
    }
    return files, doc


def render_doc(doc: dict) -> str:
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _shown(path: Path) -> str:
    """A readable path whether it is inside the repo or a test fixture."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Recover numbered Vera modules from text archives.")
    parser.add_argument("--root", default=str(ROOT))
    parser.add_argument("--out", default=str(OUTDIR))
    parser.add_argument("--check", action="store_true", help="verify the tree is current")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    out = Path(args.out).resolve()
    files, doc = build(root)
    body = render_doc(doc)

    if args.check:
        stale = []
        for rel, text in files.items():
            target = out / rel
            if not target.exists() or target.read_text(encoding="utf-8") != text:
                stale.append(rel)
        manifest = out / PROVENANCE
        if not manifest.exists() or manifest.read_text(encoding="utf-8") != body:
            stale.append(PROVENANCE)
        if stale:
            print("stale extraction:", file=sys.stderr)
            for rel in stale:
                print(f"  {rel}", file=sys.stderr)
            return 1
        print(f"{doc['module_count']} modules current in {_shown(out)}", file=sys.stderr)
        return 0

    for rel, text in files.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    (out / PROVENANCE).write_text(body, encoding="utf-8")

    print(f"recovered {doc['module_count']} modules, {doc['total_lines']:,} lines "
          f"({doc['parsing']} parse clean) into {_shown(out)}")
    for record in doc["modules"]:
        mark = "ok  " if record["parses"] else "FAIL"
        print(f"  {mark} {record['module']:>3}  {record['path']:<48} "
              f"{record['lines']:>5} lines  {record['source_entry']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
