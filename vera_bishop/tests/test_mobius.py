"""The Möbius engine, checked rather than asserted in prose."""
from __future__ import annotations

import itertools
import unittest

from vera_bishop.bark.errors import GateError
from vera_bishop.branches.cognition.mobius import (
    DUALS, ClaimStatus, Gate, GateOp, MobiusCircuit, gate, threat_circuit,
)


class TestOperatorTruthTables(unittest.TestCase):
    def test_and_or_xor(self):
        cases = [
            ((True, True), True), ((True, False), False),
            ((False, True), False), ((False, False), False),
        ]
        for values, expected in cases:
            self.assertEqual(Gate("g", GateOp.AND, tuple("ab")).evaluate(dict(zip("ab", values))), expected)
        self.assertFalse(Gate("g", GateOp.OR, ("a", "b")).evaluate({"a": False, "b": False}))
        self.assertTrue(Gate("g", GateOp.XOR, ("a", "b")).evaluate({"a": True, "b": False}))
        self.assertFalse(Gate("g", GateOp.XOR, ("a", "b")).evaluate({"a": True, "b": True}))

    def test_not_and_implies_arity_is_enforced(self):
        with self.assertRaises(GateError):
            Gate("g", GateOp.NOT, ("a", "b"))
        with self.assertRaises(GateError):
            Gate("g", GateOp.IMPLIES, ("a",))
        self.assertTrue(Gate("g", GateOp.IMPLIES, ("a", "b")).evaluate({"a": False, "b": False}))
        self.assertFalse(Gate("g", GateOp.IMPLIES, ("a", "b")).evaluate({"a": True, "b": False}))

    def test_threshold(self):
        g = Gate("g", GateOp.THRESHOLD, ("a", "b", "c"), threshold=2)
        self.assertTrue(g.evaluate({"a": True, "b": True, "c": False}))
        self.assertFalse(g.evaluate({"a": True, "b": False, "c": False}))


class TestDuality(unittest.TestCase):
    def test_dual_is_an_involution(self):
        """Two traversals return the original gate. This is the Möbius property."""
        self.assertNotIn(GateOp.IMPLIES, DUALS, "IMPLIES' dual is outside this operator set")
        self.assertNotIn(GateOp.THRESHOLD, DUALS, "THRESHOLD's dual is not a named gate here")
        for op in DUALS:
            self.assertEqual(DUALS[DUALS[op]], op, msg=f"{op} is not self-inverse under duality")

    def test_named_dual_agrees_with_the_definition(self):
        """Where an operator has a named dual, it must equal ¬F(¬x) exactly."""
        for op, dual_op in DUALS.items():
            inputs = ("a",) if op is GateOp.NOT else ("a", "b")
            g = Gate("g", op, inputs, threshold=1)
            d = Gate("g", dual_op, inputs, threshold=1)
            for values in itertools.product((False, True), repeat=len(inputs)):
                evidence = dict(zip(inputs, values))
                self.assertEqual(g.evaluate_dual(evidence), d.evaluate(evidence),
                                 msg=f"dual of {op} is not {dual_op}")

    def test_xor_is_not_self_dual(self):
        """The twist is real: XOR's dual is XNOR, so a single pass proves nothing."""
        g = Gate("g", GateOp.XOR, ("a", "b"))
        self.assertNotEqual(g.evaluate({"a": False, "b": False}),
                            g.evaluate_dual({"a": False, "b": False}))
        self.assertEqual(DUALS[GateOp.XOR], GateOp.XNOR)

    def test_dual_is_defined_for_every_operator(self):
        for op in GateOp:
            inputs = ("a",) if op is GateOp.NOT else ("a", "b")
            g = Gate("g", op, inputs, threshold=1)
            result = g.evaluate_dual({"a": True, "b": False})
            self.assertIsInstance(result, bool)


class TestCircuit(unittest.TestCase):
    def test_forward_reference_is_rejected(self):
        with self.assertRaises(GateError):
            MobiusCircuit([gate("done", "and", "later", "x"), gate("later", "or", "x")], claim="done")

    def test_missing_evidence_is_reported_not_crashed(self):
        circuit = threat_circuit()
        verdict = circuit.verify({"obstacle_seen": True}, None)
        self.assertEqual(verdict.status, ClaimStatus.PROVISIONAL)
        self.assertIn("unavailable", " ".join(verdict.notes))

    def test_agreeing_traversals_are_verified(self):
        circuit = threat_circuit()
        evidence = {"obstacle_seen": False, "contact_sharp": False,
                    "energy_ok": True, "path_visible": True}
        verdict = circuit.verify(evidence, dict(evidence))
        self.assertEqual(verdict.status, ClaimStatus.VERIFIED)
        self.assertTrue(verdict.forward)

    def test_changed_world_is_conflicted_not_resolved(self):
        circuit = threat_circuit()
        calm = {"obstacle_seen": False, "contact_sharp": False,
                "energy_ok": True, "path_visible": True}
        danger = {"obstacle_seen": True, "contact_sharp": True,
                  "energy_ok": True, "path_visible": True}
        verdict = circuit.verify(calm, danger)
        self.assertEqual(verdict.status, ClaimStatus.CONFLICTED)
        self.assertNotEqual(verdict.forward, verdict.reverse)

    def test_no_prior_evidence_is_provisional(self):
        circuit = threat_circuit()
        evidence = {"obstacle_seen": False, "contact_sharp": False,
                    "energy_ok": True, "path_visible": True}
        self.assertEqual(circuit.verify(evidence, None).status, ClaimStatus.PROVISIONAL)

    def test_low_energy_makes_way_unsafe(self):
        circuit = threat_circuit()
        weak = {"obstacle_seen": False, "contact_sharp": False,
                "energy_ok": False, "path_visible": True}
        self.assertFalse(circuit.verify(weak, weak).forward)


if __name__ == "__main__":
    unittest.main()
