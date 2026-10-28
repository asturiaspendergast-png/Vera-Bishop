"""Tools — point every syllabus lesson at the recovered record that holds its subject.

The syllabus cites each lesson's *own* pack, because that is the file the Codex
stores. That makes the citation true and useless: it says "this lesson exists",
not "here is the recovered material this lesson is about". This tool closes that
gap with a deterministic map from the 360 syllabus lessons to records in the
``qaz-academy`` scope of the corpus.

How a lesson is matched, in order, with no network, no model and no randomness:

1. **Section** — normalise the lesson and its unit title into subject words, do
   the same to every recovered document's heading and file name, and accept a
   document when the two share a *distinctive* word (``geometry``,
   ``probability``, ``logic`` …). The shared words are recorded, so a reviewer
   can see why the match exists. Best match wins by (most shared words, path).
2. **Family** — the corpus names its own subject domains, so a track whose
   lessons are all about one domain falls back to the document that names it
   (``languages`` → Domain 5 *Language & Communication*, ``programming`` →
   Domain 9 *Computing & IT*, and so on). This is coarse on purpose: the
   recovered corpus is domain-level material, and pretending a 40-word lesson
   title matches a 5,000-word domain overview word-for-word would be invented
   precision.
3. **Unmapped** — when neither holds, the row says so and gives the reason. It
   never guesses, and it never cites a document that is not in the corpus.

The result is a committed artefact (``qaz_academy/data/lesson_resources.json``)
so the mapping is reviewed in a diff, not recomputed silently at read time.

Exit status: 0 when the artefact matches the corpus and syllabus, 1 when it is
stale or the stored coverage is higher than what the corpus now supports, 2 when
the corpus is absent (a different failure from a stale map).

Usage:
    python -m vera_bishop.tools.catalog_map --check
    python -m vera_bishop.tools.catalog_map --rebuild
    python -m vera_bishop.tools.catalog_map --check --home /tmp/qaz_codex_full

Limits: this maps *subjects*, not paragraphs. A family row names the domain
document that contains the subject; it does not prove that document contains the
lesson's exact sentence. Section rows are only as good as the headings the
recovered documents happen to carry.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = PACKAGE_ROOT.parent

#: The same scope ``vera_bishop.tools.corpus`` ingests into.
SCOPE = "qaz-academy"
#: Only recovered Drive material is a citation target; the package's own files
#: are not "recovered", and citing them would repeat the self-citation problem.
PREFIX = "file:qaz_education/"
#: The committed artefact. Reviewable in a diff, read by ``qaz_academy``.
DEFAULT_ARTIFACT = WORKSPACE / "qaz_academy" / "data" / "lesson_resources.json"
SYLLABUS_REF = "qaz_academy/data/syllabus.json"
SCHEMA_VERSION = 1

#: The subject domain each track belongs to, named by the corpus itself. Every
#: path here is checked against the corpus before it is used; a family that is
#: missing produces unmapped rows with a reason instead of a fabricated citation.
TRACK_FAMILIES: dict[str, tuple[str, ...]] = {
    "languages": (
        "file:qaz_education/drive2_domains/05_Language_and_Communication_full_depth.md",
        "file:qaz_education/Project_QAZ_Literature_Writing_Master_Compendium_All_Files_v1.md",
    ),
    "mathematics": (
        "file:qaz_education/drive2_domains/06_Mathematics_full_depth.md",
        "file:qaz_education/drive3_math/QAZ_Mathematics_Reference.md",
    ),
    "science": (
        "file:qaz_education/drive2_domains/07_Natural_Sciences_full_depth.md",
        "file:qaz_education/Project_QAZ_Science_Master_Compendium_All_Files_v7.md",
    ),
    "programming": (
        "file:qaz_education/drive2_domains/09_Computing_and_IT_full_depth.md",
        "file:qaz_education/QAZ_Computing_IT_Curriculum_Build_v2_1.md",
    ),
}

#: Words that appear in almost every heading and lesson title. They are not
#: subject words, so a match on one of them would be noise rather than evidence.
STOPWORDS: frozenset[str] = frozenset(
    """
    about above after again against along among around because before being below
    between both cannot could does doing down during each else every from further
    have having here into itself just like made make making many more most much
    must need needs only other ought over same should since some such than that
    the their them then there these they this those through under until upon very
    was were what when where which while who whom whose will with within without
    would your yours
    academy advanced archive archives architecture basics basic blueprint book
    build building candidate chapter chapters checklist compendium concept concepts
    course courses crosswalk curricula curriculum deep depth development domain
    ebook edition education educational essential essentials evolution expanded
    expansion file files foundation foundations full gap global guide guides
    handbook index information introduction intro learner learners learning lesson
    lessons level levels library log manual mapping master material materials
    method module modules node note notes overview pack package part parts plan
    planning plans practice practical project projects queue reference references
    register report reports resource resources review reviews route schema school
    schools section sections skill skills source sources specification standard
    start started starting student students study studies subject subjects summary
    system teaching teacher teachers technology template textbook topic topics
    track tracks unit units update upgrade version whole workbook workshop working
    work works year years human infrastructure integration language translation
    """.split()
)

_TOKEN = re.compile(r"[a-z0-9]+")
_HEADING_PREFIX = re.compile(r"^(?:domain|section|part)\s+\d+\s*[—–-]\s*", re.IGNORECASE)


# --------------------------------------------------------------------- model
@dataclass(frozen=True)
class Resource:
    """One recovered document: its Codex source string and its heading."""

    source: str
    heading: str

    def as_dict(self) -> dict[str, str]:
        return {"source": self.source, "heading": self.heading}


@dataclass(frozen=True)
class Row:
    """One lesson's resolved record, with the evidence for the decision."""

    lesson: str
    unit: str
    resource: str | None
    basis: str  # "section" | "family" | "unmapped"
    matched: tuple[str, ...] = ()
    reason: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.lesson,
            "unit": self.unit,
            "resource": self.resource,
            "basis": self.basis,
            "matched": list(self.matched),
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Row":
        return cls(
            lesson=str(data["id"]),
            unit=str(data["unit"]),
            resource=(str(data["resource"]) if data.get("resource") else None),
            basis=str(data["basis"]),
            matched=tuple(str(item) for item in data.get("matched", [])),
            reason=str(data.get("reason", "")),
        )


@dataclass(frozen=True)
class Mapping:
    rows: tuple[Row, ...]
    coverage: dict[str, int] = field(default_factory=dict)

    def with_coverage(self) -> "Mapping":
        return Mapping(self.rows, coverage(self.rows))


def coverage(rows: Iterable[Row]) -> dict[str, int]:
    """Counts derived from the rows, never asserted separately."""
    rows = tuple(rows)
    return {
        "lessons": len(rows),
        "mapped": sum(1 for row in rows if row.resource),
        "section": sum(1 for row in rows if row.basis == "section"),
        "family": sum(1 for row in rows if row.basis == "family"),
        "unmapped": sum(1 for row in rows if row.basis == "unmapped"),
    }


# -------------------------------------------------------------------- tokens
def normalise(text: str) -> str:
    return _HEADING_PREFIX.sub("", text).lower()


def tokens(text: str) -> tuple[str, ...]:
    """Distinctive subject words, sorted for determinism.

    Length is tested before stemming so ``cells`` survives as ``cell`` rather
    than being dropped by a minimum-length rule.
    """
    seen: set[str] = set()
    for raw in _TOKEN.findall(normalise(text)):
        if len(raw) < 5 or raw.isdigit() or raw in STOPWORDS:
            continue
        word = raw[:-1] if len(raw) > 5 and raw.endswith("s") and not raw.endswith("ss") else raw
        if word in STOPWORDS:
            continue
        seen.add(word)
    return tuple(sorted(seen))


def _heading_tokens(resource: Resource) -> set[str]:
    path = resource.source.split("#")[0]
    stem = Path(path).name.replace("_", " ").replace("-", " ")
    return set(tokens(resource.heading)) | set(tokens(stem))


def _best_section(
    subject: set[str], resources: Sequence[Resource], index: Mapping[str, set[str]]
) -> tuple[Resource, tuple[str, ...]] | None:
    best: tuple[tuple[int, str], Resource, tuple[str, ...]] | None = None
    for resource in resources:
        shared = tuple(sorted(subject & index[resource.source]))
        if not shared:
            continue
        key = (-len(shared), resource.source)
        if best is None or key < best[0]:
            best = (key, resource, shared)
    return None if best is None else (best[1], best[2])


# ------------------------------------------------------------------ planning
def plan(
    units: Iterable[Any],
    resources: Sequence[Resource],
    families: Mapping[str, Sequence[str]] = TRACK_FAMILIES,
) -> Mapping:
    """Map every lesson in *units* to a resource from *resources*.

    Duck-typed on purpose: tests pass small stand-ins, and the real caller
    passes ``qaz_academy.syllabus.SyllabusUnit`` objects.
    """
    ordered = sorted(resources, key=lambda item: item.source)
    index = {resource.source: _heading_tokens(resource) for resource in ordered}
    known = {resource.source for resource in ordered}
    rows: list[Row] = []
    for unit in units:
        track = str(getattr(unit, "track", ""))
        family = next((path for path in families.get(track, ()) if path in known), None)
        for lesson in unit.lessons:
            subject = set(tokens(f"{lesson.title} {unit.title}"))
            match = _best_section(subject, ordered, index)
            if match is not None:
                resource, shared = match
                rows.append(Row(lesson.id, unit.id, resource.source, "section", shared))
            elif family is not None:
                rows.append(Row(lesson.id, unit.id, family, "family"))
            else:
                rows.append(
                    Row(
                        lesson.id,
                        unit.id,
                        None,
                        "unmapped",
                        (),
                        f"no recovered document shares a subject word with {lesson.title!r} "
                        f"and the corpus holds no family document for track {track!r}",
                    )
                )
    return Mapping(tuple(rows)).with_coverage()


# ------------------------------------------------------------------- storage
def _database(home: Path) -> Path:
    return home / "codex.sqlite3"


def load_resources(home: str | Path | None = None) -> tuple[Resource, ...]:
    """Recovered prose documents in the corpus scope, one per file, sorted.

    Chunked records are folded to their document: the first part holds the
    heading, and a citation should name the document, not an arbitrary slice.
    Structured registers (``.csv``/``.json``/``.txt``) are excluded: they are
    data, not lesson material, and citing a CSV heading would be misleading.
    """
    from .corpus import home_path

    database = _database(home_path(home))
    if not database.is_file():
        return ()
    try:
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            rows = connection.execute(
                "SELECT source, content FROM memories WHERE scope = ? "
                "AND source LIKE ? ORDER BY source",
                (SCOPE, PREFIX + "%"),
            ).fetchall()
    except sqlite3.Error:
        return ()
    seen: dict[str, Resource] = {}
    for source, content in rows:
        path = str(source).split("#")[0]
        if not path.endswith(".md") or path in seen:
            continue
        heading = ""
        for line in str(content).splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            heading = stripped.lstrip("#").strip() if stripped.startswith("#") else stripped
            break
        seen[path] = Resource(path, heading)
    return tuple(seen[path] for path in sorted(seen))


def payload(mapping: Mapping, resources: Sequence[Resource]) -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "source": {
            "syllabus": SYLLABUS_REF,
            "scope": SCOPE,
            "corpus_documents": len(resources),
        },
        "coverage": dict(mapping.coverage),
        "lessons": [row.as_dict() for row in mapping.rows],
    }


def render(mapping: Mapping, resources: Sequence[Resource]) -> str:
    """The exact bytes written to the artefact. Same input, same output."""
    return json.dumps(payload(mapping, resources), indent=2, ensure_ascii=False) + "\n"


def mapping_from_payload(data: Mapping[str, Any]) -> Mapping:
    if int(data.get("schema", 0)) != SCHEMA_VERSION:
        raise ValueError(f"unsupported mapping schema {data.get('schema')!r}")
    rows = tuple(Row.from_dict(item) for item in data.get("lessons", []))
    return Mapping(rows, dict(data.get("coverage", {}))).with_coverage()


def write(mapping: Mapping, resources: Sequence[Resource], path: Path) -> Path:
    """Write atomically: a crash leaves the old artefact, never half a new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(render(mapping, resources))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return path


def compare(stored: Mapping, computed: Mapping) -> list[str]:
    """Differences a reviewer needs to see, in stored lesson order."""
    messages: list[str] = []
    for key in ("lessons", "mapped", "section", "family", "unmapped"):
        was = stored.coverage.get(key, 0)
        now = computed.coverage.get(key, 0)
        if now < was:
            messages.append(f"coverage regressed: {key} {was} -> {now}")
    before = {row.lesson: row for row in stored.rows}
    after = {row.lesson: row for row in computed.rows}
    for lesson in list(before) + [item for item in after if item not in before]:
        old, new = before.get(lesson), after.get(lesson)
        if old == new:
            continue
        if old is None:
            messages.append(f"{lesson}: not in the artefact")
        elif new is None:
            messages.append(f"{lesson}: no longer in the syllabus")
        else:
            messages.append(
                f"{lesson}: {old.resource or old.basis} -> {new.resource or new.basis}"
            )
    return messages


@dataclass(frozen=True)
class CheckResult:
    status: int
    artifact: str
    coverage: dict[str, int]
    messages: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.status == 0


def check(
    artifact: str | Path | None = None,
    *,
    home: str | Path | None = None,
    units: Iterable[Any] | None = None,
    families: Mapping[str, Sequence[str]] = TRACK_FAMILIES,
) -> CheckResult:
    """Read-only: recompute the map and compare it to the committed artefact."""
    path = Path(artifact) if artifact else DEFAULT_ARTIFACT
    resources = load_resources(home)
    if not resources:
        return CheckResult(
            2,
            str(path),
            {},
            (
                "no recovered documents in the corpus; rebuild it with "
                "`python -m vera_bishop.tools.corpus --rebuild`",
            ),
        )
    if units is None:
        from qaz_academy import load_syllabus

        units = load_syllabus().units
    computed = plan(units, resources, families)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return CheckResult(1, str(path), computed.coverage, ("no mapping artefact; run --rebuild",))
    except json.JSONDecodeError as exc:
        return CheckResult(1, str(path), computed.coverage, (f"artefact is not JSON: {exc}",))
    try:
        stored = mapping_from_payload(raw)
    except (KeyError, TypeError, ValueError) as exc:
        return CheckResult(1, str(path), computed.coverage, (f"artefact is malformed: {exc}",))
    differences = compare(stored, computed)
    if differences:
        return CheckResult(1, str(path), computed.coverage, tuple(differences[:8]))
    return CheckResult(0, str(path), computed.coverage)


def rebuild(
    artifact: str | Path | None = None,
    *,
    home: str | Path | None = None,
    units: Iterable[Any] | None = None,
    families: Mapping[str, Sequence[str]] = TRACK_FAMILIES,
) -> CheckResult:
    """Regenerate the artefact, then verify it by re-running the check."""
    path = Path(artifact) if artifact else DEFAULT_ARTIFACT
    resources = load_resources(home)
    if not resources:
        return CheckResult(2, str(path), {}, ("no recovered documents in the corpus; nothing written",))
    if units is None:
        from qaz_academy import load_syllabus

        units = load_syllabus().units
    mapping = plan(units, resources, families)
    write(mapping, resources, path)
    return check(path, home=home, units=units, families=families)


# ---------------------------------------------------------------------- CLI
def _line(report: CheckResult) -> None:
    print(f"mapping   {report.artifact}")
    if report.coverage:
        numbers = report.coverage
        print(
            f"  coverage {numbers.get('mapped', 0)}/{numbers.get('lessons', 0)} lessons · "
            f"{numbers.get('section', 0)} section-level · "
            f"{numbers.get('family', 0)} family-level · "
            f"{numbers.get('unmapped', 0)} unmapped"
        )
    if report.ok:
        print("  state   ok: every lesson resolves to the same recovered record")
    elif report.status == 2:
        for message in report.messages:
            print(f"  absent  {message}", file=sys.stderr)
    else:
        print("  stale", file=sys.stderr)
        for message in report.messages:
            print(f"  change  {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vera-catalog-map",
        description="Map every syllabus lesson to the recovered record that holds its subject.",
    )
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="verify the artefact (default)")
    action.add_argument("--rebuild", action="store_true", help="regenerate the artefact, then verify")
    parser.add_argument("--artifact", type=Path, default=None, help=f"artefact path (default: {DEFAULT_ARTIFACT})")
    parser.add_argument("--home", default=None, help="corpus directory (default: the durable corpus home)")
    args = parser.parse_args(argv)

    report = rebuild(args.artifact, home=args.home) if args.rebuild else check(args.artifact, home=args.home)
    _line(report)
    return report.status


if __name__ == "__main__":
    raise SystemExit(main())
