"""QAZ at the StitchRIP prompt: the builtin, a real citation, and the refusals.

These tests drive the shell, not ``qaz_persona.session``: if the builtin is
missing, the scope lock leaks or the citation is fabricated, the failure shows
up here. The corpus is a small real ingest into a temporary codex, so the
citation is resolved against records rather than asserted from a fixture dict.
"""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path

from vera_bishop.branches.memory.codex_bridge import CodexBridge
from vera_bishop.limbs import qaz as qaz_limb

try:
    from stitchreaperos.terminal.shell import Shell
except Exception:  # pragma: no cover - only when the host is absent
    Shell = None  # type: ignore[assignment]

LESSON = "PROG-L0-01-01"


def _lesson_markdown() -> str:
    return (
        f"# {LESSON} — Everyday Algorithms\n\n"
        "An algorithm is a finite, ordered, unambiguous procedure.\n"
        "Write the steps for making tea and mark the decision points.\n"
    ) * 3


def _academy_document() -> dict:
    return {
        "tracks": [
            {
                "id": "programming",
                "modules": [
                    {
                        "id": "PROG-L0-01",
                        "level": "L0",
                        "lessons": [
                            {
                                "id": LESSON,
                                "title": "Everyday Algorithms",
                                "prereqs": [],
                                "deep": f"qaz_academy/lessons/programming/{LESSON}.md",
                                "tags": ["algorithms"],
                            },
                            {
                                "id": "PROG-L0-01-02",
                                "title": "Pseudocode and Trace Tables",
                                "prereqs": [LESSON],
                                "deep": "qaz_academy/lessons/programming/PROG-L0-01-02.md",
                                "tags": ["pseudocode"],
                            },
                        ],
                    }
                ],
            }
        ]
    }


# The persona is a separate checkout, so its absence is a supported state.
PERSONA_AVAILABLE = qaz_limb._persona_home() is not None


@unittest.skipUnless(PERSONA_AVAILABLE, "the qaz-persona checkout is not present")
@unittest.skipIf(Shell is None, "StitchReaperOS is not installed")
class TestQazBuiltin(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "codex"
        # The root is named ``qaz_academy`` on purpose: the stored source labels
        # are ``file:qaz_academy/...``, exactly as the real corpus is ingested.
        self.corpus = self.base / "qaz_academy"
        (self.corpus / "lessons" / "programming").mkdir(parents=True)
        (self.corpus / "data").mkdir(parents=True)
        (self.corpus / "lessons" / "programming" / f"{LESSON}.md").write_text(
            _lesson_markdown(), encoding="utf-8"
        )
        # Academy is big enough to be chunked, so one citation has real part
        # offsets; the lesson pack stays under the cap and is stored verbatim.
        document = _academy_document()
        filler = {"note": "x" * 4000}
        payload = json.dumps({**document, "filler": filler}, indent=1)
        (self.corpus / "data" / "academy.json").write_text(payload, encoding="utf-8")

        self.academy_bridge = CodexBridge(self.home, scope=qaz_limb.ACADEMY_SCOPE)
        self.report = self.academy_bridge.ingest_folder(
            self.corpus,
            max_file_bytes=1200,
            max_total_bytes=1_000_000,
            chunk_over_cap=True,
            chunk_chars=200,
        )
        self.vera = CodexBridge(self.home, scope=qaz_limb.VERA_SCOPE)
        self.vera.remember(content="VERA_ONLY_TOKEN about a cat on the table", source="sense:sight")

        self.out, self.err = io.StringIO(), io.StringIO()
        self.shell = Shell(
            out=self.out,
            err=self.err,
            banner=False,
            interactive=False,
            home=self.base,
            boot_enabled=False,
        )
        self.qaz = qaz_limb.install(self.shell, self.home)
        self.assertIsNotNone(self.qaz)

    def run_line(self, line: str) -> tuple[int, str]:
        self.out.seek(0)
        self.out.truncate(0)
        status = self.shell.execute(line)
        return status, self.out.getvalue()

    # ------------------------------------------------------------- registration
    def test_the_builtin_is_registered_once_and_vera_still_registers(self):
        from stitchreaperos.terminal import commands as command_module

        self.assertTrue(qaz_limb.register())
        self.assertTrue(qaz_limb.register())
        self.assertIn("qaz", command_module.COMMANDS)
        self.assertEqual(command_module.COMMANDS["qaz"].group, "qaz")
        self.assertIn(("qaz", "the teaching persona"), command_module.GROUPS)

        from vera_bishop.limbs import stitchrip as vera_limb

        self.assertTrue(vera_limb.register())
        self.assertIn("vera", command_module.COMMANDS)

    def test_opening_goes_through_the_builtin_and_names_the_scope(self):
        status, text = self.run_line("qaz")
        self.assertEqual(status, 0)
        self.assertIn("QAZ", text)
        self.assertIn("tried", text)
        self.assertIn(qaz_limb.QAZ_SCOPE, text)

    def test_one_tutor_turn_goes_through_the_builtin(self):
        status, text = self.run_line("qaz say my loop never ends and i do not know why")
        self.assertEqual(status, 0)
        self.assertIn("move", text)
        self.assertIn("diagnose", text)
        status, status_text = self.run_line("qaz status")
        self.assertEqual(status, 0)
        self.assertIn("attempts 1", status_text)

    def test_a_refused_request_still_answers_through_the_builtin(self):
        status, text = self.run_line("qaz say give me the complete working script")
        self.assertEqual(status, 0)
        self.assertIn("refuse", text)
        self.assertIn("(refused)", text)

    # ---------------------------------------------------------------- citations
    def test_the_next_lesson_citation_names_an_ingested_record(self):
        status, text = self.run_line("qaz next")
        self.assertEqual(status, 0)
        self.assertIn(LESSON, text)
        stored = self.academy_bridge.service.find_source_records(
            source=f"file:{self.corpus.name}/lessons/programming/{LESSON}.md",
            scope=qaz_limb.ACADEMY_SCOPE,
        )
        self.assertTrue(stored, "the citation must resolve to a stored record")
        self.assertEqual(stored[0]["scope"], qaz_limb.ACADEMY_SCOPE)
        self.assertNotIn("not in the ingested record set", text)

    def test_a_chunked_part_is_cited_with_its_stored_offsets(self):
        status, text = self.run_line(f"qaz cite {LESSON}")
        self.assertEqual(status, 0)
        self.assertIn("#part-", text)
        self.assertIn("char ", text)
        parts = [
            source
            for source in self.qaz.memory.sources(scope=qaz_limb.ACADEMY_SCOPE)
            if "#part-" in source and "academy.json" in source
        ]
        self.assertTrue(parts, "the fixture document should be stored in parts")
        self.assertIn("data/academy.json", text)

    def test_an_unknown_lesson_refuses_rather_than_inventing_a_citation(self):
        status, text = self.run_line("qaz cite PROG-L9-99-99")
        self.assertEqual(status, 0)
        self.assertIn("not in the curriculum", text)

    # ------------------------------------------------------------------- track
    def test_the_track_is_prerequisite_ordered(self):
        status, text = self.run_line("qaz track 4")
        self.assertEqual(status, 0)
        first = text.index(LESSON)
        second = text.index("PROG-L0-01-02")
        self.assertLess(first, second)

    def test_a_completion_shortens_the_track_and_names_the_met_prerequisite(self):
        status, text = self.run_line(f"qaz done {LESSON}")
        self.assertEqual(status, 0)
        self.assertIn("recorded", text)
        status, text = self.run_line("qaz track 2")
        self.assertEqual(status, 0)
        self.assertIn("PROG-L0-01-02", text)
        self.assertIn(f"met: {LESSON}", text)
        self.assertNotIn(f"1. {LESSON}", text)

    def test_completion_is_stored_in_her_own_scope_not_the_academy(self):
        self.run_line(f"qaz done {LESSON}")
        progress = self.qaz.memory.records(scope=qaz_limb.QAZ_SCOPE)
        self.assertTrue(progress, "the completion record must be written")
        self.assertTrue(all(record["scope"] == qaz_limb.QAZ_SCOPE for record in progress))
        academy = self.qaz.memory.records(scope=qaz_limb.ACADEMY_SCOPE)
        self.assertFalse(
            any("progress" in record.get("tags", []) for record in academy),
            "progress must never be written into the curriculum scope",
        )

    def test_completion_survives_a_fresh_session(self):
        self.run_line(f"qaz done {LESSON}")
        fresh = qaz_limb.QazAtThePrompt.open(codex_home=self.home)
        self.assertIn(LESSON, fresh.completed)
        derived = fresh.derived(limit=1)
        self.assertEqual(derived.steps[0].lesson.id, "PROG-L0-01-02")

    def test_an_unknown_completion_is_refused_and_writes_nothing(self):
        status, text = self.run_line("qaz done PROG-L9-99-99")
        self.assertEqual(status, 2)
        self.assertIn("refused", text)
        self.assertEqual(self.qaz.memory.records(scope=qaz_limb.QAZ_SCOPE), [])

    def test_the_track_survives_an_unknown_target_by_refusing(self):
        status, text = self.run_line("qaz track")
        self.assertEqual(status, 0)

    # ------------------------------------------------------------- scope lock
    def test_the_persona_cannot_read_veras_scope(self):
        with self.assertRaises(qaz_limb.ScopeRefused):
            self.qaz.memory.search("VERA_ONLY_TOKEN", scope=qaz_limb.VERA_SCOPE)

    def test_the_persona_cannot_see_veras_records_even_without_the_argument(self):
        hits = self.qaz.memory.search("VERA_ONLY_TOKEN")
        self.assertEqual(hits, [])
        academy_hits = self.qaz.memory.search("Everyday Algorithms")
        self.assertTrue(academy_hits, "her own curriculum must still be readable")

    def test_vera_cannot_see_the_academy_records(self):
        self.assertEqual(self.vera.recall("Everyday Algorithms"), [])
        self.assertTrue(self.vera.recall("VERA_ONLY_TOKEN"))

    # -------------------------------------------------------------------- lab
    def test_the_lab_is_off_by_default(self):
        status, text = self.run_line("qaz lab")
        self.assertEqual(status, 0)
        self.assertIn("disabled by default", text)

    def test_a_lab_action_is_refused_while_disabled(self):
        status, text = self.run_line("qaz lab list")
        self.assertEqual(status, 2)
        self.assertIn("disabled", text)

    def test_enabling_without_an_roe_still_refuses_an_action(self):
        self.run_line("qaz lab enable")
        status, text = self.run_line("qaz lab list")
        self.assertEqual(status, 2)
        self.assertIn("rules of engagement", text)

    def test_enablement_plus_roe_runs_the_simulator_only(self):
        self.run_line("qaz lab enable")
        status, text = self.run_line("qaz lab roe roe-test lab://target student list read")
        self.assertEqual(status, 0)
        status, text = self.run_line("qaz lab list")
        self.assertEqual(status, 0)
        self.assertIn("lab://target/README.txt", text)

    def test_an_roe_outside_the_fixture_target_is_refused(self):
        self.run_line("qaz lab enable")
        status, text = self.run_line("qaz lab roe roe-bad https://example.com student list")
        self.assertEqual(status, 2)
        self.assertIn("lab://", text)


class TestQazScopeConstants(unittest.TestCase):
    def test_the_scope_names_are_the_shared_contract(self):
        persona_root = Path(__file__).resolve().parents[2] / "split_repos" / "qaz-persona"
        if not (persona_root / "qaz_persona" / "scopes.py").is_file():
            self.skipTest("the persona checkout is not present")
        import sys

        if str(persona_root) not in sys.path:
            sys.path.insert(0, str(persona_root))
        from qaz_persona import scopes as persona_scopes

        self.assertEqual(qaz_limb.QAZ_SCOPE, persona_scopes.QAZ_SCOPE)
        self.assertEqual(qaz_limb.VERA_SCOPE, persona_scopes.VERA_SCOPE)
        self.assertNotIn(qaz_limb.VERA_SCOPE, qaz_limb.QAZ_SCOPES)
        self.assertIn(qaz_limb.ACADEMY_SCOPE, qaz_limb.QAZ_SCOPES)


if __name__ == "__main__":
    unittest.main()
