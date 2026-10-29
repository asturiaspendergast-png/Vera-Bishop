"""Bark — one write policy for every JSON store.

Six modules had the same `save` body, copied: mkdir, `json.dumps(indent=1,
sort_keys=True, ensure_ascii=False)`, write to `<name>.tmp`, `os.replace`. Copied
code does not stay identical — one copy gains a `default=`, another forgets the
rename — and the on-disk format is a promise, so it is stated once here.

Two rules:

- **serialise before touching the file** — a payload that cannot be dumped must
  leave the previous file intact and no temporary behind;
- **rename, never truncate** — `os.replace` is atomic on the same filesystem, so
  a reader never sees half a store.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Mapping


def write_json(payload: Mapping[str, Any], target: str | Path) -> Path:
    """Write ``payload`` to ``target`` atomically, in the estate's one format."""
    path = Path(target)
    text = json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
    return path


def read_json(source: str | Path) -> Any:
    """Read a store this module wrote. Malformed input raises; it is never repaired."""
    return json.loads(Path(source).read_text(encoding="utf-8"))
