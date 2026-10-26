"""Text normalization and content-integrity helpers; originals are never normalized in storage."""
from __future__ import annotations

import hashlib
import re

_TOKEN_RE = re.compile(r"[^\W_]+", flags=re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(text)]


def content_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="strict")).hexdigest()


def query_digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="strict")).hexdigest()


def unique_terms(text: str) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for term in tokenize(text):
        if term not in seen:
            seen.add(term)
            result.append(term)
    return result
