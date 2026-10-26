"""Transparent lexical retrieval using a small BM25-style ranker; no model download required."""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable

from .domain import MemoryRecord, SearchHit
from .errors import ValidationError
from .text import tokenize


class LexicalRetriever:
    def __init__(self, *, k1: float = 1.2, b: float = 0.75, phrase_bonus: float = 2.0):
        self.k1 = float(k1)
        self.b = float(b)
        self.phrase_bonus = float(phrase_bonus)

    def search(
        self,
        records: Iterable[MemoryRecord],
        query: str,
        *,
        limit: int = 10,
        orientation: str = "forward",
    ) -> list[SearchHit]:
        if not query or not query.strip():
            raise ValidationError("A non-empty search query is required.")
        query_terms = list(dict.fromkeys(tokenize(query)))
        if not query_terms:
            raise ValidationError("The query has no searchable terms.")
        if len(query_terms) > 64:
            raise ValidationError("Queries may contain at most 64 unique search terms.")
        limit = max(1, min(int(limit), 100))
        ordered = list(records)
        if not ordered:
            return []

        tokenized: list[list[str]] = [tokenize(record.content) + tokenize(" ".join(record.tags)) for record in ordered]
        lengths = [len(doc) for doc in tokenized]
        avgdl = sum(lengths) / max(1, len(lengths))
        document_frequency: Counter[str] = Counter()
        term_counts: list[Counter[str]] = []
        for tokens in tokenized:
            counts = Counter(tokens)
            term_counts.append(counts)
            document_frequency.update(set(counts))

        query_folded = " ".join(query_terms)
        hits: list[tuple[float, int, SearchHit]] = []
        for index, (record, terms, counts) in enumerate(zip(ordered, tokenized, term_counts)):
            matched: list[str] = []
            score = 0.0
            doc_len = lengths[index]
            for term in query_terms:
                tf = counts.get(term, 0)
                if not tf:
                    continue
                matched.append(term)
                df = document_frequency[term]
                idf = math.log(1.0 + (len(ordered) - df + 0.5) / (df + 0.5))
                denominator = tf + self.k1 * (1.0 - self.b + self.b * doc_len / max(avgdl, 1.0))
                score += idf * (tf * (self.k1 + 1.0)) / max(denominator, 1e-12)
                if term in record.tags:
                    score += 0.5
            exact = query.strip().casefold() in record.content.casefold()
            if exact:
                score += self.phrase_bonus
            if score <= 0.0:
                continue
            hit = SearchHit(record, score, tuple(matched), exact)
            # Input order is the tie-breaker. Möbius cycles reverse that order on alternate starts.
            tie_index = index if orientation == "forward" else -index
            hits.append((score, tie_index, hit))

        hits.sort(key=lambda item: (-item[0], -item[1] if orientation == "reverse" else item[1], item[2].record.memory_id))
        return [item[2] for item in hits[:limit]]
