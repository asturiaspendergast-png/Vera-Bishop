"""Tools — keep the split repository's copy of this package honest.

``split_repos/vera-bishop`` carries a copy of this package. The copy is a plain
mirror, not a submodule, so nothing in Git keeps the two equal: the only thing
that stops drift is running the copy again, which is a memory, and memory fails.

    python -m vera_bishop.tools.mirror_check          # check: read-only, exit 1 on drift
    python -m vera_bishop.tools.mirror_check --apply  # mirror this package, then re-check

Both modes compare tracked source files by SHA-256. They ignore ``__pycache__``,
``*.pyc`` and generated state at its real paths: the Godot editor's ``.godot``
directory and the session boot frames under ``os/assets/boot``. Exit status is 0
when the trees match, 1 when they differ (every differing, missing and extra path
is printed), and 2 when there is no mirror to compare against or the destination
is not safe to write. Stage a new source file before syncing it; ``--apply``
copies tracked source, not local work-in-progress. Review drift before using
``--apply``; it is a copy operation, not a substitute for reviewing source changes.

This lives inside the package rather than in ``scripts/`` on purpose: the package
is what gets mirrored, so both repositories carry the checker and the split
repository can run the same command against its own copy. ``tests/test_mirror.py``
runs the check in the normal suite, so drift fails a test instead of waiting for
someone to remember.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

#: This package. ``parents[1]`` because this file is ``vera_bishop/tools/…``.
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
#: The split repository, which carries a copy at ``vera-bishop/vera_bishop``.
MIRROR_ROOT = PACKAGE_ROOT.parent / "split_repos" / "vera-bishop"
MIRROR_PACKAGE = MIRROR_ROOT / "vera_bishop"

#: Generated state is not source. These paths are exact on purpose: a directory
#: with the same name elsewhere could be real source and must not disappear.
GENERATED_DIRECTORIES = frozenset({
    Path("limbs/godot_project/.godot"),
    Path("limbs/godot_project/os/assets/boot"),
})
IGNORED_DIRECTORY_NAMES = frozenset({"__pycache__"})
IGNORED_SUFFIXES = frozenset({".pyc"})


class MirrorError(RuntimeError):
    """The mirror cannot be checked or written safely."""


def _is_ignored(relative: Path) -> bool:
    if any(part in IGNORED_DIRECTORY_NAMES for part in relative.parts):
        return True
    if relative.suffix in IGNORED_SUFFIXES:
        return True
    return any(
        relative == directory or directory in relative.parents
        for directory in GENERATED_DIRECTORIES
    )


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def files_under(root: Path) -> dict[str, str]:
    """Every comparable file under ``root`` as ``{relative posix path: sha256}``."""
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if _is_ignored(relative):
            continue
        files[relative.as_posix()] = _digest(path)
    return files


def tracked_files_under(root: Path) -> dict[str, str] | None:
    """Tracked source under ``root``; ``None`` when it is not a Git checkout.

    The source side uses the index so untracked work-in-progress is never copied
    into the split repository. The mirror side still walks the filesystem, so an
    extra untracked file there is reported and removed by ``apply``.
    """
    root = Path(root)
    try:
        probe = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        return None

    try:
        listed = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--", "."],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise MirrorError(f"cannot list tracked files under {root}: {exc}") from exc
    if listed.returncode != 0:
        raise MirrorError(f"cannot list tracked files under {root}")

    files: dict[str, str] = {}
    for raw in listed.stdout.split(b"\0"):
        name = os.fsdecode(raw)
        if not name:
            continue
        relative = Path(name)
        if _is_ignored(relative):
            continue
        path = root / relative
        if path.is_file():
            files[relative.as_posix()] = _digest(path)
    return files


@dataclass(frozen=True)
class MirrorReport:
    """The result of comparing one package tree against another."""

    source: str
    mirror: str
    available: bool
    compared: int = 0
    differing: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    extra: tuple[str, ...] = ()
    reason: str = ""

    @property
    def clean(self) -> bool:
        return self.available and not (self.differing or self.missing or self.extra)

    def rows(self) -> list[str]:
        rows = [f"  differs   {path}" for path in self.differing]
        rows += [f"  missing   {path}   (in this package, not in the mirror)" for path in self.missing]
        rows += [f"  extra     {path}   (in the mirror, not in this package)" for path in self.extra]
        return rows

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "mirror": self.mirror,
            "available": self.available,
            "clean": self.clean,
            "compared": self.compared,
            "differing": list(self.differing),
            "missing": list(self.missing),
            "extra": list(self.extra),
            "reason": self.reason,
        }


def _compare_maps(
    source: Path,
    mirror: Path,
    source_files: dict[str, str],
    mirror_files: dict[str, str],
) -> MirrorReport:
    differing = tuple(sorted(
        path for path in source_files.keys() & mirror_files.keys()
        if source_files[path] != mirror_files[path]
    ))
    missing = tuple(sorted(source_files.keys() - mirror_files.keys()))
    extra = tuple(sorted(mirror_files.keys() - source_files.keys()))
    return MirrorReport(
        str(source), str(mirror), available=True,
        compared=len(source_files),
        differing=differing,
        missing=missing,
        extra=extra,
    )


def compare(source: Path, mirror: Path) -> MirrorReport:
    """Compare two package trees by content. Never writes anything."""
    source = Path(source)
    mirror = Path(mirror)
    if not mirror.is_dir():
        return MirrorReport(str(source), str(mirror), available=False,
                            reason=f"no mirror checkout at {mirror}")
    if not source.is_dir():
        return MirrorReport(str(source), str(mirror), available=False,
                            reason=f"no package at {source}")
    return _compare_maps(source, mirror, files_under(source), files_under(mirror))


def _tracked_source(root: Path = PACKAGE_ROOT) -> dict[str, str]:
    tracked = tracked_files_under(root)
    return files_under(root) if tracked is None else tracked


def check(mirror: Path | None = None, *, source: Path | None = None) -> MirrorReport:
    """Compare tracked source with the split repository's copy.

    ``source`` overrides the package being read; the default is this package. It
    exists so a temporary checkout can be checked without changing the module's
    paths, and is what the tracked-source regression test uses.
    """
    target = Path(mirror) if mirror is not None else MIRROR_PACKAGE
    package = Path(source) if source is not None else PACKAGE_ROOT
    if not target.is_dir():
        return MirrorReport(str(package), str(target), available=False,
                            reason=f"no mirror checkout at {target}")
    if not package.is_dir():
        return MirrorReport(str(package), str(target), available=False,
                            reason=f"no package at {package}")
    try:
        source_files = _tracked_source(package)
    except MirrorError as exc:
        return MirrorReport(str(package), str(target), available=False, reason=str(exc))
    return _compare_maps(package, target, source_files, files_under(target))


def apply(mirror: Path | None = None, *, source: Path | None = None
          ) -> tuple[MirrorReport, MirrorReport]:
    """Copy tracked source over the mirror, then re-check.

    Returns ``(before, after)``. Refuses to write unless the mirror's parent is a
    Git checkout, so a mistyped path cannot become an accidental copy target.
    ``source`` overrides the package being copied; the default is this package.
    """
    target = Path(mirror) if mirror is not None else MIRROR_PACKAGE
    package = Path(source) if source is not None else PACKAGE_ROOT
    before = check(target, source=package)
    if not before.available:
        return before, before
    if not (target.parent / ".git").exists():
        raise MirrorError(
            f"refusing to write {target}: {target.parent} is not a Git checkout"
        )
    source_files = _tracked_source(package)
    for path in source_files:
        destination = target / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(package / path, destination)
    for path in before.extra:
        stale = target / path
        if stale.is_file():
            stale.unlink()
    for directory in sorted(
        (item for item in target.rglob("*") if item.is_dir()),
        key=lambda item: len(item.parts),
        reverse=True,
    ):
        if directory.name in IGNORED_DIRECTORY_NAMES:
            continue
        if not any(directory.iterdir()):
            directory.rmdir()
    return before, check(target, source=package)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vera-mirror",
        description="Check (or restore) the split repository's copy of this package.",
    )
    parser.add_argument("--apply", action="store_true",
                        help="copy this package over the mirror, then re-check")
    parser.add_argument("--mirror", help="path to the mirrored package "
                                         "(default: split_repos/vera-bishop/vera_bishop)")
    parser.add_argument("--json", action="store_true", help="print the raw report")
    args = parser.parse_args(argv)

    target = Path(args.mirror) if args.mirror else MIRROR_PACKAGE
    copied: dict[str, int] | None = None
    if args.apply:
        try:
            before, report = apply(target)
        except MirrorError as exc:
            print(f"vera-mirror: {exc}", file=sys.stderr)
            return 2
        if not before.available:
            print(f"vera-mirror: {before.reason}", file=sys.stderr)
            return 2
        copied = {"copied": len(before.differing) + len(before.missing),
                  "removed": len(before.extra)}
    else:
        report = check(target)

    if args.json:
        payload: dict[str, object] = report.as_dict()
        if copied is not None:
            payload["applied"] = copied
        print(json.dumps(payload, indent=2, sort_keys=True))
    elif not report.available:
        print(f"vera-mirror: {report.reason}", file=sys.stderr)
    elif report.clean:
        prefix = ""
        if copied is not None:
            prefix = (f"copied {copied['copied']} file(s), "
                      f"removed {copied['removed']}  →  ")
        print(f"{prefix}mirror is clean: {report.compared} files identical")
        print(f"  {report.source}")
        print(f"  {report.mirror}")
    else:
        print(f"mirror drift: {report.source}", file=sys.stderr)
        print(f"         vs   {report.mirror}", file=sys.stderr)
        for row in report.rows():
            print(row, file=sys.stderr)
        print("review the source differences and sync them deliberately; "
              "do not use --apply blindly", file=sys.stderr)

    if not report.available:
        return 2
    return 0 if report.clean else 1


if __name__ == "__main__":
    raise SystemExit(main())
