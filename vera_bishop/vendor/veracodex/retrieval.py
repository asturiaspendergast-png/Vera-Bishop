"""Offline concept-expanded retrieval with transparent BM25-style scoring.

This is an original, deterministic lexical/concept hybrid. It does not claim to be
neural semantic search: concept groups are curated locally, visible, and auditable.
"""
from __future__ import annotations

import math
from collections import Counter
from typing import Iterable

from .domain import MemoryRecord, SearchHit
from .errors import ValidationError
from .text import tokenize


# Original, deliberately small local concept map. It is a routing aid, not a
# general-language ontology, and should be expanded only with tests and provenance.
CONCEPT_GROUPS: tuple[tuple[str, ...], ...] = (
    ("memory", "memories", "remember", "remembered", "forget", "forgetting", "recall", "retrieve", "retrieval", "archive", "stored", "notes", "record", "persistent", "persistence", "restart", "resume", "checkpoint"),
    ("evidence", "proof", "source", "citation", "provenance", "reference", "support", "supports", "substantiation", "witness", "observation"),
    ("contradiction", "contradictory", "contradicts", "conflict", "disagreement", "contested", "opposing", "counterevidence", "refute", "refutation"),
    ("learning", "learned", "training", "practice", "study", "knowledge", "skill", "teach", "lesson", "mastery"),
    ("function", "operation", "spell", "capability", "procedure", "tool", "handler", "invoke", "command", "routine"),
    ("moebius", "möbius", "cycle", "loop", "continuity", "checkpoint", "orientation", "iteration", "recurrence", "traversal", "reverse"),
    ("budget", "mana", "resource", "compute", "storage", "bandwidth", "cost", "quota", "limit", "allowance"),
    ("relation", "graph", "link", "network", "association", "connection", "topology", "atlas", "edge", "node", "dependency"),
    ("semantic", "meaning", "concept", "conceptual", "context", "intent", "topic", "related", "similarity", "relevance"),
    ("version", "revision", "history", "change", "snapshot", "chronicle", "lineage", "edition", "provenance"),
    ("privacy", "private", "restricted", "sensitive", "confidential", "permission", "ward", "access", "protection"),
    ("interface", "visual", "explorer", "dashboard", "diagram", "display", "view", "visualization", "render", "screen"),
)


class LexicalRetriever:
    """Baseline BM25-style lexical retriever retained for transparent comparison."""

    def __init__(self, *, k1: float = 1.2, b: float = 0.75, phrase_bonus: float = 2.0):
        self.k1 = float(k1)
        self.b = float(b)
        self.phrase_bonus = float(phrase_bonus)

    def expand_query(self, query: str) -> dict[str, object]:
        original = list(dict.fromkeys(tokenize(query)))
        return {"original_terms": original, "expanded_terms": [], "concept_groups": []}

    def search(
        self,
        records: Iterable[MemoryRecord],
        query: str,
        *,
        limit: int = 10,
        orientation: str = "forward",
    ) -> list[SearchHit]:
        return self._search(records, query, limit=limit, orientation=orientation, expanded_weight=0.0)

    def _search(
        self,
        records: Iterable[MemoryRecord],
        query: str,
        *,
        limit: int,
        orientation: str,
        expanded_weight: float,
    ) -> list[SearchHit]:
        if not query or not query.strip():
            raise ValidationError("A non-empty search query is required.")
        query_terms = list(dict.fromkeys(tokenize(query)))
        if not query_terms:
            raise ValidationError("The query has no searchable terms.")
        if len(query_terms) > 64:
            raise ValidationError("Queries may contain at most 64 unique search terms.")
        if orientation not in {"forward", "reverse"}:
            raise ValidationError("orientation must be 'forward' or 'reverse'.")
        limit = max(1, min(int(limit), 100))
        ordered = list(records)
        if not ordered:
            return []

        expansion = self.expand_query(query)
        original_terms = list(expansion["original_terms"])
        expanded_terms = list(expansion["expanded_terms"])
        weights = {term: 1.0 for term in original_terms}
        for term in expanded_terms:
            weights.setdefault(term, expanded_weight)
        scoring_terms = list(weights)

        tokenized: list[list[str]] = [tokenize(record.content) + tokenize(" ".join(record.tags)) for record in ordered]
        lengths = [len(doc) for doc in tokenized]
        avgdl = sum(lengths) / max(1, len(lengths))
        document_frequency: Counter[str] = Counter()
        term_counts: list[Counter[str]] = []
        for tokens in tokenized:
            counts = Counter(tokens)
            term_counts.append(counts)
            document_frequency.update(set(counts))

        hits: list[tuple[float, int, SearchHit]] = []
        for index, (record, terms, counts) in enumerate(zip(ordered, tokenized, term_counts)):
            matched_original: list[str] = []
            matched_expanded: list[str] = []
            score = 0.0
            doc_len = lengths[index]
            tag_terms = set(tokenize(" ".join(record.tags)))
            for term in scoring_terms:
                tf = counts.get(term, 0)
                if not tf:
                    continue
                if term in original_terms:
                    matched_original.append(term)
                else:
                    matched_expanded.append(term)
                df = document_frequency[term]
                idf = math.log(1.0 + (len(ordered) - df + 0.5) / (df + 0.5))
                denominator = tf + self.k1 * (1.0 - self.b + self.b * doc_len / max(avgdl, 1.0))
                term_weight = 1.0 if term in original_terms else expanded_weight
                score += term_weight * idf * (tf * (self.k1 + 1.0)) / max(denominator, 1e-12)
                if term in tag_terms:
                    score += 0.35 * term_weight
            exact = query.strip().casefold() in record.content.casefold()
            if exact:
                score += self.phrase_bonus
            if score <= 0.0:
                continue
            hit = SearchHit(
                record=record,
                score=score,
                matched_terms=tuple(matched_original),
                exact_phrase=exact,
                expanded_terms=tuple(matched_expanded),
            )
            # Preserve the caller-supplied record order; MemoryService supplies ASC/DESC per orientation.
            tie_index = index
            hits.append((score, tie_index, hit))

        hits.sort(key=lambda item: (-item[0], item[1], item[2].record.memory_id))
        return [item[2] for item in hits[:limit]]


class ConceptExpandedRetriever(LexicalRetriever):
    """Hybrid retrieval: original query terms plus lower-weight concept aliases."""

    def __init__(self, *, k1: float = 1.2, b: float = 0.75, phrase_bonus: float = 2.0, expanded_weight: float = 0.32, max_expansions: int = 24):
        super().__init__(k1=k1, b=b, phrase_bonus=phrase_bonus)
        if not 0.0 < float(expanded_weight) <= 1.0:
            raise ValidationError("expanded_weight must be in (0, 1].")
        self.expanded_weight = float(expanded_weight)
        self.max_expansions = max(1, min(int(max_expansions), 64))

    def expand_query(self, query: str) -> dict[str, object]:
        original = list(dict.fromkeys(tokenize(query)))
        if len(original) > 64:
            raise ValidationError("Queries may contain at most 64 unique search terms.")
        original_set = set(original)
        expansions: list[str] = []
        matched_groups: list[list[str]] = []
        for group in CONCEPT_GROUPS:
            token_group = list(dict.fromkeys(tokenize(" ".join(group))))
            overlap = original_set.intersection(token_group)
            if not overlap:
                continue
            matched_groups.append(sorted(overlap))
            for term in token_group:
                if term not in original_set and term not in expansions:
                    expansions.append(term)
                    if len(expansions) >= self.max_expansions:
                        break
            if len(expansions) >= self.max_expansions:
                break
        return {"original_terms": original, "expanded_terms": expansions, "concept_groups": matched_groups}

    def search(
        self,
        records: Iterable[MemoryRecord],
        query: str,
        *,
        limit: int = 10,
        orientation: str = "forward",
    ) -> list[SearchHit]:
        return self._search(records, query, limit=limit, orientation=orientation, expanded_weight=self.expanded_weight)
