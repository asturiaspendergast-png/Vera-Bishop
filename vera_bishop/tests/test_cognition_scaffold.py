"""The completed cognition scaffold (068, 070–079), one behaviour at a time.

These are not import tests. Each class exercises the rule the recovered module
was for; the separate wiring test at the bottom proves the modules are reachable
through the package registration and through the real tick.
"""
from __future__ import annotations

import importlib
import tempfile
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace

from vera_bishop import build
from vera_bishop.branches.cognition import (
    COGNITIVE_MODULES,
    MODULE_EXPORTS,
    BoundedWorkingMemory,
    CausalGraph,
    CausalModel,
    CausalStatus,
    CognitiveCellField,
    ConceptNetwork,
    EvidencePolarity,
    HypothesisSet,
    MetaCognition,
    Planner,
    Predictor,
    Reasoner,
    Rule,
    ScaffoldCognition,
    TemporalRelation,
    ThoughtLatticeAdapter,
    WorkingItem,
    default_rules,
)
from vera_bishop.branches.cognition.lattice import ThoughtLattice
from vera_bishop.root.manifest import TREE, verify
from vera_bishop.sandbox.world import default_world


class TestCausalModel(unittest.TestCase):
    def test_a_proposal_is_directional_and_bounded(self):
        model = CausalModel()
        relationship = model.relate("rain", "wet_ground", strength=9.0, confidence=-4.0)
        self.assertEqual(relationship.cause, "rain")
        self.assertEqual(relationship.effect, "wet_ground")
        self.assertEqual(relationship.strength, 1.0)
        self.assertEqual(relationship.confidence, 0.0)
        self.assertIsNone(model.get("wet_ground", "rain"))
        with self.assertRaises(ValueError):
            model.relate("same", "same")

    def test_evidence_raises_a_proposal_and_opposition_contests_it(self):
        model = CausalModel()
        supported = model.observe("rain", "wet_ground", confidence=0.9, timestamp=1)
        self.assertEqual(supported.observations, 1)
        self.assertIs(supported.status, CausalStatus.SUPPORTED)
        self.assertGreater(supported.strength, 0.0)
        self.assertTrue(model.supports_prediction("rain", "wet_ground"))

        contested = model.observe(
            "rain", "wet_ground",
            polarity=EvidencePolarity.OPPOSES, confidence=0.9, timestamp=2,
        )
        self.assertEqual(contested.observations, 2)
        self.assertIs(contested.status, CausalStatus.CONTESTED)
        self.assertEqual(len(model.conflicts()), 1)

    def test_temporal_order_is_not_causation(self):
        self.assertIs(CausalModel.infer_temporal_relation(1.0, 2.0),
                      TemporalRelation.BEFORE)
        self.assertIs(CausalModel.infer_temporal_relation(1.0, 1.0005,
                                                          tolerance_seconds=0.001),
                      TemporalRelation.SIMULTANEOUS)
        self.assertIs(CausalModel.infer_temporal_relation(3.0, 2.0),
                      TemporalRelation.AFTER)

    def test_round_trip_and_capacity(self):
        model = CausalModel(max_relationships=1)
        model.observe("rain", "wet_ground", confidence=0.8, timestamp=4)
        model.observe("sun", "dry_ground", confidence=0.8, timestamp=5)
        self.assertLessEqual(len(model.relationships()), 1)
        restored = CausalModel.from_dict(model.to_dict())
        self.assertEqual([r.to_dict() for r in restored.relationships()],
                         [r.to_dict() for r in model.relationships()])

        graph = CausalGraph(CausalModel())
        graph.add("rain", "wet_ground", strength=0.7)
        self.assertEqual(graph.edges()[0][:2], ("rain", "wet_ground"))
        self.assertEqual(CausalGraph.from_dict(graph.to_dict()).neighbours("rain"),
                         [("wet_ground", 0.7)])


class TestCellularField(unittest.TestCase):
    def test_a_seeded_cell_decays_and_reaches_its_neighbours(self):
        field = CognitiveCellField(5, 5)
        field.seed(2, 2, activation=1.0, label="cat", salience=0.8)
        before = field.cell(2, 2).activation
        field.step()
        self.assertLess(field.cell(2, 2).activation, before)
        self.assertGreater(field.cell(1, 2).activation, 0.0)
        self.assertEqual(field.active(1)[0]["label"], "cat")

    def test_two_fields_with_the_same_seed_are_identical(self):
        first, second = CognitiveCellField(5, 5), CognitiveCellField(5, 5)
        for field in (first, second):
            field.seed(0, 0, activation=0.9, label="tea")
            field.step()
        self.assertEqual(first.to_dict(), second.to_dict())
        restored = CognitiveCellField.from_dict(first.to_dict())
        self.assertEqual(restored.to_dict(), first.to_dict())

    def test_bad_dimensions_are_rejected(self):
        with self.assertRaises(ValueError):
            CognitiveCellField(0, 3)
        field = CognitiveCellField(3, 3)
        with self.assertRaises(IndexError):
            field.cell(3, 0)


class TestConceptNetwork(unittest.TestCase):
    def test_co_occurrence_links_both_ways_and_activates(self):
        network = ConceptNetwork()
        network.observe(["cat", "lamp"], strength=0.6)
        self.assertEqual(network.neighbours("cat"), [("lamp", 0.6)])
        self.assertEqual(network.neighbours("lamp"), [("cat", 0.6)])
        network.activate("cat", 0.4)
        network.spread()
        self.assertGreater(network.nodes["lamp"].activation, 0.0)
        self.assertLessEqual(network.nodes["cat"].activation, 1.0)

    def test_it_is_bounded_and_round_trips(self):
        network = ConceptNetwork(max_concepts=2)
        network.link("a", "b")
        network.link("b", "c", symmetric=True)
        self.assertLessEqual(len(network), 2)
        restored = ConceptNetwork.from_dict(network.to_dict())
        self.assertEqual(restored.to_dict(), network.to_dict())
        with self.assertRaises(ValueError):
            network.link("a", "a")


class TestHypotheses(unittest.TestCase):
    def test_support_raises_and_contradiction_lowers_confidence(self):
        hypotheses = HypothesisSet()
        item = hypotheses.add("the kettle is hot", confidence=0.5)
        item.support("steam", weight=0.5)
        self.assertAlmostEqual(item.confidence, 0.75)
        item.support("steam", weight=0.5)
        self.assertAlmostEqual(item.confidence, 0.875)
        item.contradict("cold handle", weight=0.5)
        self.assertAlmostEqual(item.confidence, 0.4375)
        self.assertEqual(hypotheses.best().statement, "the kettle is hot")

    def test_rank_prune_and_round_trip(self):
        hypotheses = HypothesisSet()
        hypotheses.add("weak", confidence=0.1)
        hypotheses.add("strong", confidence=0.9)
        self.assertEqual([h.statement for h in hypotheses.rank()], ["strong", "weak"])
        removed = hypotheses.prune(minimum_confidence=0.5)
        self.assertEqual([h.statement for h in removed], ["weak"])
        restored = HypothesisSet.from_dict(hypotheses.to_dict())
        self.assertEqual(restored.to_dict(), hypotheses.to_dict())


class TestMetacognition(unittest.TestCase):
    def test_verdicts_are_explicit(self):
        review = MetaCognition()
        self.assertEqual(review.review("x", 0.9, ["a", "b"]).verdict, "accept")
        self.assertEqual(review.review("x", 0.9, []).verdict, "verify")
        self.assertEqual(review.review("x", 0.1, ["a"]).verdict, "reject")
        held = review.review("x", 0.6, ["a"])
        self.assertEqual(held.verdict, "hold")
        self.assertFalse(held.needs_verification)

    def test_invalid_thresholds_are_rejected(self):
        with self.assertRaises(ValueError):
            MetaCognition(verification_threshold=0.9, accept_threshold=0.5)


class TestPlanning(unittest.TestCase):
    def test_a_plan_advances_one_step_at_a_time(self):
        planner = Planner()
        plan = planner.build("find tea", ["look", "walk"])
        self.assertEqual(plan.current.name, "look")
        planner.advance(plan)
        self.assertEqual(plan.current.name, "walk")
        planner.advance(plan)
        self.assertEqual(plan.status, "complete")
        self.assertIsNone(planner.advance(plan))
        self.assertEqual(plan.progress, 1.0)

    def test_default_plan_abandon_and_round_trip(self):
        planner = Planner()
        plan = planner.build("rest")
        self.assertEqual(len(plan.steps), 1)
        planner.abandon(plan)
        self.assertEqual(plan.status, "abandoned")
        self.assertEqual(plan.steps[0].status, "skipped")
        self.assertEqual(planner.build("rest").to_dict()["goal"], "rest")
        with self.assertRaises(ValueError):
            planner.build("too many", [str(i) for i in range(13)])


class TestPrediction(unittest.TestCase):
    def test_it_learns_a_level_and_a_trend_without_mutating_on_predict(self):
        predictor = Predictor()
        self.assertIsNone(predictor.predict().value)
        first = predictor.observe(0.50)
        self.assertEqual(first.samples, 1)
        self.assertEqual(first.value, 0.50)
        second = predictor.observe(0.60)
        self.assertEqual(second.samples, 2)
        self.assertGreater(second.trend, 0.0)
        self.assertGreater(second.value, 0.50)
        samples = predictor.samples
        explicit = predictor.predict({"energy": 0.20})
        self.assertAlmostEqual(explicit.value, 0.20 + predictor.trend)
        self.assertEqual(predictor.samples, samples)

    def test_two_predictors_are_deterministic_and_round_trip(self):
        first, second = Predictor(), Predictor()
        for value in (0.4, 0.5, 0.45, 0.6):
            first.observe(value)
            second.observe(value)
        self.assertEqual(first.to_dict(), second.to_dict())
        self.assertEqual(Predictor.from_dict(first.to_dict()).to_dict(), first.to_dict())
        with self.assertRaises(ValueError):
            first.observe(float("nan"))


class TestReasoning(unittest.TestCase):
    def test_explicit_rules_derive_and_chain(self):
        reasoner = Reasoner([
            Rule("p_to_q", ("p",), "q", 0.5),
            Rule("q_to_r", ("q",), "r", 0.5),
        ])
        known = reasoner.derive(["p"])
        self.assertAlmostEqual(known["q"], 0.5)
        self.assertAlmostEqual(known["r"], 0.25)
        inference = reasoner.infer(["p"])
        # The strongest derived fact wins (q at 0.5); the chain still reached r.
        self.assertEqual(inference.conclusion, "q")
        self.assertIn("r", inference.evidence)
        self.assertEqual(inference.fired, ("p_to_q", "q_to_r"))

    def test_default_rules_conflicts_and_serialisation(self):
        reasoner = Reasoner(default_rules())
        result = reasoner.infer(["energy_ok", "verified", "not threat_seen"])
        self.assertIn(result.conclusion, {"can_explore", "claim_trusted"})
        conflict = reasoner.infer(["x", "not x"])
        self.assertTrue(conflict.conflicts)
        blueprint = reasoner.to_dict()
        self.assertEqual(Reasoner.from_dict(blueprint).to_dict(), blueprint)
        with self.assertRaises(ValueError):
            reasoner.add_rule(Rule("energy_explore", ("energy_ok",), "can_explore"))


class TestThoughtLatticeAdapter(unittest.TestCase):
    def test_it_speaks_both_lattice_vocabularies(self):
        adapter = ThoughtLatticeAdapter(ThoughtLattice(size=8))
        adapter.seed("cat", 0.8)
        self.assertEqual(adapter.active(1)[0][0], "cat")
        adapter.step()
        self.assertIsNotNone(adapter.snapshot()["tick"])

        class LegacyLattice:
            def __init__(self):
                self.seeded = None
                self.ticked = False

            def seed_concept(self, concept, weight=1.0):
                self.seeded = (concept, weight)
                return (0, 0)

            def active_concepts(self, top_n=5):
                return [("legacy", 0.4)][:top_n]

            def tick(self):
                self.ticked = True

        legacy = LegacyLattice()
        adapter = ThoughtLatticeAdapter(legacy)
        adapter.seed("old", 0.5)
        self.assertEqual(legacy.seeded, ("old", 0.5))
        self.assertEqual(adapter.active(2), [("legacy", 0.4)])
        adapter.step()
        self.assertTrue(legacy.ticked)


class TestWorkingMemory(unittest.TestCase):
    def test_activation_ages_in_ticks_and_eviction_is_visible(self):
        item = WorkingItem("cat", salience=1.0, relevance=0.5, created_at=0.0)
        self.assertAlmostEqual(item.activation(0.0), 1.0)
        self.assertAlmostEqual(item.activation(1.0), 0.5)
        memory = BoundedWorkingMemory(capacity=2)
        memory.note(WorkingItem("a", salience=1.0, created_at=0), now=0)
        memory.note(WorkingItem("b", salience=0.5, created_at=0), now=0)
        evicted = memory.note(WorkingItem("c", salience=1.0, created_at=0), now=0)
        self.assertEqual([item.label for item in evicted], ["b"])
        self.assertEqual(len(memory), 2)
        memory.note(WorkingItem("a", salience=0.2, created_at=1), now=1)
        self.assertEqual([item.label for item in memory.items].count("a"), 1)

    def test_round_trip_and_validation(self):
        memory = BoundedWorkingMemory(capacity=3)
        memory.note(WorkingItem("tea", emotional_weight=0.5, created_at=7), now=7)
        restored = BoundedWorkingMemory.from_dict(memory.to_dict())
        self.assertEqual(restored.to_dict(), memory.to_dict())
        with self.assertRaises(ValueError):
            BoundedWorkingMemory(capacity=0)


class TestScaffoldPackageAndWiring(unittest.TestCase):
    def test_every_number_has_an_importable_export_path(self):
        self.assertEqual(set(MODULE_EXPORTS), set(range(68, 80)))
        for number, (module, names) in MODULE_EXPORTS.items():
            with self.subTest(number=number):
                loaded = importlib.import_module(f"vera_bishop.{module}")
                for name in names:
                    self.assertTrue(hasattr(loaded, name), f"{module}.{name}")
        self.assertEqual(len(COGNITIVE_MODULES), 12)
        for module in COGNITIVE_MODULES:
            importlib.import_module(f"vera_bishop.branches.{module}")

    def test_the_manifest_and_registration_agree(self):
        report = verify()
        self.assertEqual(report["broken"], [])
        declared = {node.module for node in TREE}
        for module, _ in MODULE_EXPORTS.values():
            self.assertIn(module, declared)
        self.assertIn("branches.cognition.scaffold", declared)

    def test_the_scaffold_is_in_the_real_tick(self):
        home = tempfile.mkdtemp(prefix="vera-scaffold-loop-")
        try:
            vera = build(home, world=default_world())
            for _ in range(4):
                report = vera.tick()
            frame = report.mobius["scaffold"]
            self.assertEqual(frame["tick"], report.tick)
            self.assertIsNotNone(frame["dominant"])
            self.assertTrue(frame["working"])
            self.assertGreaterEqual(frame["prediction"]["samples"], 1)
            self.assertIn("hypothesis", frame)
            self.assertIn("review", frame)
            self.assertIn("inference", frame)
            state = vera.state()["scaffold"]
            self.assertEqual(state["last"]["tick"], vera.tick_count)
            self.assertGreater(state["concepts"], 0)
            self.assertGreater(state["field_cells"], 0)
        finally:
            shutil.rmtree(home, ignore_errors=True)

    def test_the_scaffold_is_deterministic_for_the_same_inputs(self):
        def run():
            engine = ScaffoldCognition(lattice=ThoughtLattice(size=8))
            frames = []
            for tick in (1, 2, 3):
                frames.append(engine.observe(
                    tick,
                    ["tea", "kettle"],
                    outcome="burn" if tick == 2 else None,
                    energy=0.5 + tick * 0.05,
                    verdict=SimpleNamespace(status=SimpleNamespace(value="verified")),
                    intent=SimpleNamespace(target="tea"),
                    harm=1.0 if tick == 2 else 0.0,
                ).to_dict())
            return frames

        self.assertEqual(run(), run())
