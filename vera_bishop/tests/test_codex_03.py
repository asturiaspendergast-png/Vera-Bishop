"""Tests — the vendored Codex Möbius upgrade (0.1.0 → 0.3.0).

The engine under ``vera_bishop/vendor/veracodex`` is Tom's own Codex Möbius.
The 0.3.0 release adds three things Vera can use: concept-expanded retrieval, an
explicit claim/evidence graph, and a typed artifact library. It also drops this
project's chunked, byte-capped file reader, so the upgrade kept that one file
and took the rest.

Every test below therefore pins one of two claims: the new capability works
through the paths Vera actually uses, or the local correction survived the copy.
"""
from __future__ import annotations

import inspect
import tempfile
import unittest
from pathlib import Path

import vera_bishop.vendor.veracodex as veracodex
from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.limbs.qaz import ScopedSearch, ScopeRefused
from vera_bishop.vendor.veracodex import (
    CodexLibrary,
    EvidenceGraph,
    LexicalRetriever,
    MemoryService,
)
from vera_bishop.vendor.veracodex.errors import ValidationError
from vera_bishop.vendor.veracodex.ingestion import MAX_DISCOVERY_BYTES
from vera_bishop.vendor.veracodex.service import MAX_CONTENT_BYTES

# Contains expansion aliases for "recall" but never the word itself, so a plain
# lexical search cannot find it and a concept-expanded one can.
ALIAS_ONLY = "The archive keeps every record; persistence survives a restart."
ALIAS_TERMS = ("archive", "record", "persistence", "restart")


class CodexUpgradeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.service = MemoryService(self.home)

    def _inscribe(self, content: str, *, kind: str = "semantic") -> str:
        return self.service.inscribe_memory(
            content=content,
            kind=kind,
            source="test",
            scope="test",
            sensitivity="local",
            verification="direct_observation",
            confidence=0.6,
        )["record"]["memory_id"]

    # ------------------------------------------------------------- the version
    def test_version_is_the_upgraded_release(self):
        self.assertEqual(veracodex.__version__, "0.3.0")
        for name in ("EvidenceGraph", "CodexLibrary", "ConceptExpandedRetriever"):
            self.assertIn(name, veracodex.__all__)
            self.assertTrue(hasattr(veracodex, name), name)

    # -------------------------------------------------- concept-expanded recall
    def test_concept_expansion_retrieves_what_lexical_search_misses(self):
        self._inscribe(ALIAS_ONLY)
        self._inscribe("The kettle sits on the bench.")

        expanded = self.service.recall_memory(query="recall", limit=5, scope="test")
        plain_service = MemoryService(self.home)
        plain_service.retriever = LexicalRetriever()
        plain = plain_service.recall_memory(query="recall", limit=5, scope="test")

        self.assertEqual(plain["match_count"], 0, "the fixture must need an alias to match")
        self.assertGreaterEqual(expanded["match_count"], 1)
        hit = expanded["results"][0]
        self.assertEqual(hit["content"], ALIAS_ONLY)
        self.assertEqual(hit["retrieval"]["matched_terms"], [],
                         "no original query term appears in the record")
        for term in ALIAS_TERMS:
            self.assertIn(term, hit["retrieval"]["expanded_terms"])

    def test_expansion_is_disclosed_and_the_plain_ranker_is_kept(self):
        expanded = self.service.recall_memory(query="recall", limit=3, scope="test")
        self.assertEqual(expanded["query_expansion"]["original_terms"], ["recall"])
        self.assertTrue(expanded["query_expansion"]["expanded_terms"])
        self.assertIn("no embedding model", expanded["retrieval_mode"])
        # The baseline is still here on purpose: it is what makes the A/B honest.
        self.assertEqual(LexicalRetriever().expand_query("recall")["expanded_terms"], [])

    # ------------------------------------------------------- claim/evidence graph
    def test_evidence_never_moves_a_claim_status_by_itself(self):
        graph = EvidenceGraph(self.service)
        claim_id = graph.create_claim(statement="The orbit is stable.", scope="test")["claim"]["claim_id"]
        support = self._inscribe("Three observations agree the orbit is stable.", kind="episodic")
        against = self._inscribe("One observation shows the orbit drifting.", kind="episodic")

        graph.link_evidence(claim_id=claim_id, evidence_id=support, stance="supporting", reason="three agree")
        graph.link_evidence(claim_id=claim_id, evidence_id=against, stance="contradicting", reason="one drifts")

        claim = graph.get_claim(claim_id)
        self.assertEqual(claim["status"], "unresolved")
        self.assertEqual((claim["support_count"], claim["contradiction_count"]), (1, 1))
        self.assertEqual(claim["evidence_balance_label"], "mixed evidence")
        self.assertEqual({item["stance"] for item in claim["evidence"]},
                         {"supporting", "contradicting"})

    def test_status_change_needs_a_reason_and_snapshots_the_prior_state(self):
        graph = EvidenceGraph(self.service)
        claim_id = graph.create_claim(statement="The orbit is stable.", scope="test")["claim"]["claim_id"]
        with self.assertRaises(ValidationError):
            graph.set_status(claim_id=claim_id, status="contested", reason="   ")
        with self.assertRaises(ValidationError):
            graph.set_status(claim_id=claim_id, status="certain", reason="invented status")

        result = graph.set_status(claim_id=claim_id, status="contested", reason="two sources disagree")
        self.assertEqual(result["previous_status"], "unresolved")
        self.assertEqual(result["claim"]["status"], "contested")
        self.assertEqual(result["claim"]["revision"], 2, "the prior state is kept as a revision")

    # --------------------------------------------------------------- artifact library
    def test_artifact_body_is_immutable_while_lifecycle_still_moves(self):
        library = CodexLibrary(self.service)
        artifact_id = library.create_artifact(
            artifact_type="papyrus",
            title="Source capture",
            content="Original wording.",
            scope="test",
        )["artifact"]["artifact_id"]

        with self.assertRaises(ValidationError) as caught:
            self.service.revise_memory(memory_id=artifact_id, reason="edit", content="Changed wording.")
        self.assertIn("immutable_body", str(caught.exception))

        moved = library.set_status(artifact_id=artifact_id, status="archived", reason="superseded")
        self.assertEqual((moved["previous_status"], moved["status"]), ("active", "archived"))

    # ------------------------------------------- the local correction that was kept
    def test_the_chunked_reader_survived_the_upgrade(self):
        self.assertEqual(MAX_DISCOVERY_BYTES, 64_000_000)
        self.assertGreater(MAX_DISCOVERY_BYTES, MAX_CONTENT_BYTES,
                           "discovery must be able to report a file larger than one record")
        signature = inspect.signature(CodexBridge.ingest_folder)
        for name in ("chunk_over_cap", "chunk_chars", "max_chunked_bytes", "max_parts"):
            self.assertIn(name, signature.parameters)

    # -------------------------------------------------------- the scope contract holds
    def test_persona_cannot_read_vera_scope_through_the_new_retriever(self):
        bridge = CodexBridge(self.home)
        search = ScopedSearch(bridge=bridge)
        with self.assertRaises(ScopeRefused):
            search.search("kettle", scope="vera-bishop")
        self.assertEqual(search.queries, [], "a refused scope must not run a query")


if __name__ == "__main__":
    unittest.main()
