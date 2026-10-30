"""Safe, local text-file ingestion. Files are read as data and are never executed."""
from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from .errors import ValidationError
from .service import MAX_CONTENT_BYTES, MemoryService
from .text import content_digest

#: Discovery may report a file larger than one record so the caller can stream
#: it in chunks. Storing a single record is still capped by MAX_CONTENT_BYTES.
MAX_DISCOVERY_BYTES = 64_000_000

SUPPORTED_EXTENSIONS = {
    ".md", ".markdown", ".txt", ".rst", ".py", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".csv", ".tsv", ".log", ".xml", ".html", ".htm", ".sql", ".sh", ".bash",
    ".js", ".jsx", ".ts", ".tsx", ".css", ".c", ".h", ".cpp", ".hpp", ".java", ".kt", ".rs",
    ".go", ".swift", ".dart", ".gradle", ".properties", ".bat", ".ps1", ".ipynb", ".graphql", ".proto",
}
SUPPORTED_EXTENSIONLESS_NAMES = {
    "readme", "license", "notice", "changelog", "dockerfile", "makefile", "justfile", "procfile", "gemfile",
    "cargo.lock", "requirements.txt", "version",
}
IGNORED_DIRECTORIES = {
    ".git", ".hg", ".svn", ".venv", "venv", "env", "node_modules", "__pycache__", "dist", "build",
    "target", ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".cache", ".next",
}
SENSITIVE_NAMES = {
    "id_rsa", "id_ed25519", "id_ecdsa", "authorized_keys", "known_hosts", "credentials.json", "secrets.json",
    "service-account.json", "service_account.json",
}
SENSITIVE_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".jks", ".kdbx", ".keystore", ".sqlite", ".sqlite3", ".db"}


@dataclass(frozen=True, slots=True)
class FileCandidate:
    path: Path
    source_label: str
    relative_path: str
    size_bytes: int


def _is_allowed_text_file(path: Path) -> bool:
    name = path.name.casefold()
    return path.suffix.casefold() in SUPPORTED_EXTENSIONS or name in SUPPORTED_EXTENSIONLESS_NAMES


def _is_sensitive_name(path: Path) -> bool:
    name = path.name.casefold()
    if name in SENSITIVE_NAMES or name.startswith(".env"):
        return True
    if path.suffix.casefold() in SENSITIVE_SUFFIXES:
        return True
    return any(word in name for word in ("password", "credential", "private_key", "private-key"))


def _is_excluded(relative_path: str, patterns: tuple[str, ...]) -> bool:
    """True when a path matches a declared exclusion.

    A pattern ending in ``/`` excludes that directory and everything under it;
    anything else is matched against the whole relative path, so
    ``data/academy.json`` names one file and ``site/`` names a generated tree.
    """
    relative = relative_path.replace("\\", "/")
    for pattern in patterns:
        if pattern.endswith("/"):
            if relative == pattern[:-1] or relative.startswith(pattern):
                return True
        elif fnmatch.fnmatchcase(relative, pattern):
            return True
    return False


def discover_text_files(
    target: str | Path,
    *,
    include_hidden: bool = False,
    max_files: int = 500,
    max_file_bytes: int = MAX_CONTENT_BYTES,
    exclude: Iterable[str] = (),
) -> dict[str, Any]:
    """Find candidate UTF-8 text files without reading bodies or following symlinks.

    ``max_file_bytes`` is a discovery cap, not the per-record content cap. A
    caller that intends to stream an oversized file into parts can raise it to
    ``MAX_DISCOVERY_BYTES``; ``ingest_text_file`` still refuses a body over
    ``MAX_CONTENT_BYTES``.
    """
    original = Path(target).expanduser()
    if original.is_symlink():
        raise ValidationError("The requested ingest root is a symbolic link; choose the real path explicitly.")
    if not original.exists():
        raise ValidationError(f"Ingest path does not exist: {original}")
    root = original.resolve()
    if max_files < 1 or max_files > 5000:
        raise ValidationError("max_files must be between 1 and 5000.")
    if max_file_bytes < 1 or max_file_bytes > MAX_DISCOVERY_BYTES:
        raise ValidationError(f"max_file_bytes must be between 1 and {MAX_DISCOVERY_BYTES}.")
    patterns = tuple(
        pattern.replace("\\", "/").removeprefix("./").lstrip("/")
        for pattern in exclude
        if pattern.strip()
    )

    found: list[Path] = []
    skipped: dict[str, int] = {}

    def note(reason: str) -> None:
        skipped[reason] = skipped.get(reason, 0) + 1

    if root.is_file():
        files = [root]
        source_base = root.parent
    elif root.is_dir():
        files = []
        source_base = root.parent
        for current, directories, names in os.walk(root, topdown=True, followlinks=False):
            current_path = Path(current)
            kept_dirs = []
            for dirname in sorted(directories):
                child = current_path / dirname
                if dirname.casefold() in IGNORED_DIRECTORIES:
                    note("ignored_directory")
                elif child.is_symlink():
                    note("symlink")
                elif not include_hidden and dirname.startswith("."):
                    note("hidden_directory")
                else:
                    kept_dirs.append(dirname)
            directories[:] = kept_dirs
            for filename in sorted(names):
                files.append(current_path / filename)
    else:
        raise ValidationError("Ingest root must be a regular file or directory.")

    candidates: list[FileCandidate] = []
    for path in sorted(files, key=lambda item: str(item).casefold()):
        try:
            if path.is_symlink() or not path.is_file():
                note("symlink_or_nonfile")
                continue
            if not include_hidden and any(part.startswith(".") for part in path.relative_to(root if root.is_dir() else root.parent).parts):
                note("hidden_file")
                continue
            if _is_sensitive_name(path):
                note("sensitive_name")
                continue
            if not _is_allowed_text_file(path):
                note("unsupported_extension")
                continue
            relative = path.relative_to(root).as_posix() if root.is_dir() else path.name
            if _is_excluded(relative, patterns):
                note("excluded")
                continue
            size = path.stat().st_size
            if size > max_file_bytes:
                note("over_size_limit")
                continue
            if size == 0:
                note("empty_file")
                continue
            source_label = f"file:{root.name}/{relative}" if root.is_dir() else f"file:{path.name}"
            candidates.append(FileCandidate(path.resolve(), source_label, relative, size))
        except (OSError, ValueError):
            note("unreadable_or_outside_root")
            continue

    if len(candidates) > max_files:
        for _ in range(len(candidates) - max_files):
            note("max_files_limit")
        candidates = candidates[:max_files]
    return {
        "root_label": root.name,
        "candidates": candidates,
        "candidate_count": len(candidates),
        "skipped": skipped,
        "limits": {
            "max_files": max_files,
            "max_file_bytes": max_file_bytes,
            "include_hidden": include_hidden,
            "exclude": list(patterns),
        },
    }


def ingest_text_file(
    service: MemoryService,
    *,
    path: str | Path,
    source_label: str,
    relative_path: str,
    scope: str,
    kind: str = "source",
    sensitivity: str = "local",
    verification: str = "unverified",
    tags: list[str] | None = None,
) -> dict[str, Any]:
    """Store a single allow-listed text file. This handler repeats safety checks at read time."""
    original = Path(path).expanduser()
    if original.is_symlink():
        raise ValidationError("Symbolic links are not ingested.")
    resolved = original.resolve()
    if not resolved.is_file() or not _is_allowed_text_file(resolved) or _is_sensitive_name(resolved):
        raise ValidationError("Only allow-listed, non-sensitive text files may be ingested.")
    size_before = resolved.stat().st_size
    if size_before < 1 or size_before > MAX_CONTENT_BYTES:
        raise ValidationError(f"File size must be between 1 and {MAX_CONTENT_BYTES} bytes.")
    raw = resolved.read_bytes()
    if len(raw) > MAX_CONTENT_BYTES:
        raise ValidationError("File grew beyond the size cap while being read.")
    if b"\x00" in raw:
        raise ValidationError("NUL bytes suggest this is not a plain text file.")
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("Only UTF-8 text is accepted; this file could not be decoded without loss.") from exc
    if not content.strip():
        raise ValidationError("Whitespace-only files are not added to memory.")

    digest = content_digest(content)
    previous = service.find_source_records(source=source_label, scope=scope)
    for old in previous:
        if old["content_hash"] == digest:
            return {"created": False, "unchanged": True, "record": old, "source": source_label}

    record = service.inscribe_memory(
        content=content,
        kind=kind,
        source=source_label,
        evidence_refs=[f"sha256:{digest}"],
        verification=verification,
        scope=scope,
        sensitivity=sensitivity,
        confidence=0.5,
        tags=tags or [],
        metadata={
            "origin_type": "text_file",
            "relative_path": relative_path,
            "file_bytes": len(raw),
            "content_sha256": digest,
            "ingestion": "verbatim_utf8",
        },
    )["record"]
    prior_ids: list[str] = []
    for old in previous[:50]:
        service.link_memories(
            memory_id=record["memory_id"],
            related_id=old["memory_id"],
            relation="supersedes",
            reason="The source file content changed on re-ingestion.",
        )
        prior_ids.append(old["memory_id"])
    return {"created": True, "unchanged": False, "record": record, "source": source_label, "supersedes_ids": prior_ids}
