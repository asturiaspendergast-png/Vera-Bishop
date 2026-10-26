"""Limbs — curriculum recall: where the authored lessons actually say it.

This is a thin, honest wrapper over :mod:`qaz_academy.retrieval`. It does not
re-implement indexing, scoring or citations; there is exactly one retriever in
the project and this calls it. That matters, because a second implementation
would mean two answers to "which lesson covers this" and no way to tell which
one a teacher should trust.

The verification level is deliberately ``UNVERIFIED``. A citation can be checked
— the tests assert that its line range contains the passage it claims — but
*relevance* is not something a lexical score can certify. Reporting it as
verified would be the same mistake as a confidence threshold: a number that looks
like a guarantee.

No confidence or abstention is computed here. That was tried and disproved in
Phase 3 of ``catalog/BLOB_INDEX_PLAN.md``: hit and miss score ranges overlap, so
any threshold would reject good answers as often as bad ones.
"""
from __future__ import annotations

import time
from typing import Any

from ...bark.contracts import Provenance, ToolOutcome, ToolStatus, Verification

_RETRIEVER: Any = None
_IMPORT_ERROR: str = ""


def _retriever():
    """Build the retriever once. None when qaz_academy is not importable."""
    global _RETRIEVER, _IMPORT_ERROR
    if _RETRIEVER is not None:
        return _RETRIEVER
    try:  # pragma: no cover - depends on how the checkout is laid out
        from qaz_academy.retrieval import Retriever, load_corpus
    except Exception as exc:  # noqa: BLE001 - any import failure means unavailable
        _IMPORT_ERROR = f"{type(exc).__name__}: {exc}"
        return None
    _RETRIEVER = Retriever(load_corpus())
    return _RETRIEVER


def available() -> bool:
    return _retriever() is not None


def lookup(question: str, top: int = 3) -> ToolOutcome:
    """Return the lesson sections that discuss *question*, with citations."""
    started = time.perf_counter()

    def stamp(detail: str, verification: Verification) -> Provenance:
        return Provenance(
            source="tool:curriculum",
            method="qaz_academy BM25F over lesson sections",
            verification=verification,
            detail=detail,
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        )

    retriever = _retriever()
    if retriever is None:
        return ToolOutcome(
            status=ToolStatus.UNAVAILABLE,
            value=None,
            detail=f"curriculum corpus unavailable ({_IMPORT_ERROR or 'not found'})",
            provenance=stamp("qaz_academy.retrieval could not be imported", Verification.UNAVAILABLE),
        )

    results = retriever.search(question, top=top)
    if not results:
        return ToolOutcome(
            status=ToolStatus.OK,
            value=[],
            detail="no lesson section matched this wording",
            provenance=stamp(
                "nothing matched; this is the only abstention the retriever makes "
                "and it is a fact about the index, not a confidence score",
                Verification.UNVERIFIED,
            ),
        )

    passages = [
        {
            "lesson_id": result.chunk.lesson_id,
            "lesson_title": result.chunk.lesson_title,
            "section": result.chunk.section,
            "track": result.chunk.track,
            "level": result.chunk.level,
            "citation": result.chunk.citation,
            "snippet": " ".join(result.chunk.text.split())[:400],
        }
        for result in results
    ]
    citations = tuple(result.chunk.citation for result in results)
    return ToolOutcome(
        status=ToolStatus.OK,
        value=passages,
        detail=f"{len(passages)} passage(s) in {passages[0]['lesson_id']} and others",
        provenance=Provenance(
            source="tool:curriculum",
            method="qaz_academy BM25F over lesson sections",
            verification=Verification.UNVERIFIED,
            detail=(
                "citations resolve to real lines; whether they answer the question "
                "is the reader's judgement, so this is not marked verified"
            ),
            citations=citations,
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        ),
    )
