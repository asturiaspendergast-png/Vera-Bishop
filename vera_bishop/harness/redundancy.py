"""Harness — redundancy, reported and never removed.

Two passes, because they catch different things: **bytes** finds the same file
twice, **structure** finds the same function twice under different names. The
second is the one that predicts drift, because two implementations of one idea
start identical and do not stay that way.
"""
from __future__ import annotations

import ast
import hashlib
from dataclasses import dataclass
from pathlib import Path

MIN_STATEMENTS = 3


@dataclass(frozen=True)
class ByteGroup:
    digest: str
    size: int
    paths: tuple[str, ...]


@dataclass(frozen=True)
class BodyGroup:
    shape: str
    sites: tuple[str, ...]
    statements: int


def _digest(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    return hashlib.sha256(data).hexdigest(), len(data)


def byte_groups(paths) -> list[ByteGroup]:
    """Files whose bytes are identical. Grouped, sorted, never deleted."""
    by_size: dict[int, list[Path]] = {}
    for path in paths:
        candidate = Path(path)
        if candidate.is_file():
            by_size.setdefault(candidate.stat().st_size, []).append(candidate)

    groups: list[ByteGroup] = []
    for size, candidates in by_size.items():
        if len(candidates) < 2:
            continue
        by_digest: dict[str, list[str]] = {}
        for candidate in candidates:
            digest, _ = _digest(candidate)
            by_digest.setdefault(digest, []).append(str(candidate))
        for digest, members in by_digest.items():
            if len(members) > 1:
                groups.append(ByteGroup(digest, size, tuple(sorted(members))))
    return sorted(groups, key=lambda group: (-group.size, group.digest))


def _identifiers(node: ast.AST) -> set[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            names.add(child.id)
        elif isinstance(child, ast.arg):
            names.add(child.arg)
        elif isinstance(child, ast.Attribute):
            names.add(child.attr)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.add(child.name)
    return names


def _shape(function: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, int]:
    """The body's structure with identifiers blanked, and its statement count.

    Blanking names is the point: two implementations of one idea rarely share
    identifiers, and comparing them literally would miss exactly the case worth
    finding.
    """
    body = [
        statement
        for statement in function.body
        if not (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )
    ]
    if len(body) < MIN_STATEMENTS:
        return "", len(body)
    dump = ast.dump(ast.Module(body=body, type_ignores=[]), annotate_fields=True, include_attributes=False)
    for name in sorted(_identifiers(function), key=len, reverse=True):
        if len(name) >= 2:
            dump = dump.replace(f"'{name}'", "'x'")
    return dump, len(body)


def function_groups(paths) -> list[BodyGroup]:
    """Functions with the same shape under different names, with their sites."""
    by_shape: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    for path in paths:
        candidate = Path(path)
        if not candidate.is_file() or candidate.suffix != ".py":
            continue
        try:
            tree = ast.parse(candidate.read_text(encoding="utf-8"), filename=str(candidate))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                shape, statements = _shape(node)
                if not shape:
                    continue
                by_shape.setdefault(shape, []).append(f"{candidate}:{node.lineno} {node.name}")
                counts[shape] = statements

    return sorted(
        (
            BodyGroup(shape, tuple(sorted(sites)), counts[shape])
            for shape, sites in by_shape.items()
            if len(sites) > 1
        ),
        key=lambda group: (-len(group.sites), -group.statements),
    )


def walk(root: str | Path, suffixes: tuple[str, ...] = (".py",)) -> list[Path]:
    """Every file under ``root`` with one of ``suffixes``, ignoring build output."""
    base = Path(root)
    skip = {"__pycache__", ".git", "build", ".corpus", "node_modules"}
    return sorted(
        path
        for path in base.rglob("*")
        if path.is_file() and path.suffix in suffixes and not skip & set(path.parts)
    )
