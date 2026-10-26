import unittest

import vera_bishop.limbs.tools.algebra as algebra
from vera_bishop.bark.contracts import ToolStatus, Verification
from vera_bishop.limbs.tools.arithmetic import evaluate as arithmetic
from vera_bishop.limbs.tools.arithmetic import validate as validate_arithmetic
from vera_bishop.limbs.tools.units import convert as units
from vera_bishop.limbs.tools.units import parse_conversion

HAS_SYMPY = algebra.available()


class TestArithmetic(unittest.TestCase):
    def test_exact_fraction_is_not_a_float_approximation(self):
        outcome = arithmetic("7/8 + 3/8")
        self.assertIs(outcome.status, ToolStatus.OK)
        self.assertEqual(outcome.value, "1.25")
        self.assertIn("5/4", outcome.detail)

    def test_decimal_arithmetic_uses_the_typed_decimal(self):
        # The classic float trap: 0.1 + 0.2 must be a tenth of a thing, not
        # 0.30000000000000004.
        outcome = arithmetic("0.1 + 0.2")
        self.assertEqual(outcome.value, "0.3")
        self.assertIn("3/10", outcome.detail)

    def test_caret_is_read_as_exponent(self):
        self.assertEqual(arithmetic("2^10").value, "1024")

    def test_unicode_operators_are_accepted(self):
        self.assertEqual(arithmetic("6 × 7").value, "42")
        self.assertEqual(arithmetic("9 ÷ 2").value, "4.5")
        self.assertEqual(arithmetic("10 − 12").value, "-2")

    def test_python_precedence_is_documented_behaviour(self):
        self.assertEqual(arithmetic("-2**2").value, "-4")

    def test_an_ok_outcome_is_verified_with_a_named_check(self):
        outcome = arithmetic("12 * 12")
        self.assertIs(outcome.provenance.verification, Verification.VERIFIED)
        self.assertIn("exact rationals agree", outcome.provenance.detail)
        self.assertTrue(outcome.provenance.method)
        self.assertEqual(outcome.provenance.source, "tool:arithmetic")

    def test_inverse_check_runs_for_a_single_operation(self):
        outcome = arithmetic("48 / 6")
        self.assertIn("result * right operand == left operand", outcome.provenance.detail)

    def test_division_by_zero_is_refused_not_infinite(self):
        outcome = arithmetic("10 / 0")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIsNone(outcome.value)
        self.assertIn("division by zero", outcome.detail)

    def test_variables_are_refused_because_this_is_not_algebra(self):
        # "3x" is not even valid Python, so the refusal is a parse failure. The
        # contract that matters is that nothing was evaluated.
        outcome = arithmetic("3x + 1")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIsNone(outcome.value)
        self.assertTrue(outcome.detail)

    def test_function_calls_are_refused(self):
        outcome = arithmetic("__import__('os').getcwd()")
        self.assertIs(outcome.status, ToolStatus.REFUSED)

    def test_prose_is_refused(self):
        outcome = arithmetic("how do I add fractions")
        self.assertIs(outcome.status, ToolStatus.REFUSED)

    def test_exponent_cap_stops_memory_exhaustion(self):
        outcome = arithmetic("9**9**9")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("exponent", outcome.detail)

    def test_validate_reports_why(self):
        self.assertEqual(validate_arithmetic("2+2"), (True, "pure arithmetic"))
        ok, reason = validate_arithmetic("2+x")
        self.assertFalse(ok)
        self.assertIn("not arithmetic", reason)
        ok, reason = validate_arithmetic("")
        self.assertFalse(ok)
        self.assertEqual(reason, "empty")


class TestUnits(unittest.TestCase):
    def test_length_conversion(self):
        outcome = units("12 km to m")
        self.assertIs(outcome.status, ToolStatus.OK)
        self.assertEqual(outcome.value, "12000 m")

    def test_speed_conversion_is_exact_rational(self):
        outcome = units("12 km/h to m/s")
        self.assertEqual(outcome.value, "3.33333333333 m/s")

    def test_plural_and_alias_units(self):
        self.assertEqual(units("3 hours to minutes").value, "180 min")
        self.assertEqual(units("5 lb to kg").value, "2.26796185 kg")

    def test_conversational_prefix_is_tolerated(self):
        self.assertEqual(units("what is 12 km to m").value, "12000 m")

    def test_dimension_mismatch_is_refused_and_both_dimensions_named(self):
        outcome = units("2 kg to m")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("M^1", outcome.detail)
        self.assertIn("L^1", outcome.detail)

    def test_temperature_uses_offsets_not_only_factors(self):
        self.assertEqual(units("20 c to f").value, "68 °F")
        self.assertEqual(units("0 c to f").value, "32 °F")
        self.assertEqual(units("100 c to f").value, "212 °F")

    def test_the_crossing_point_is_exact(self):
        # -40 is where the two scales meet; a factor-only converter cannot hit it.
        self.assertEqual(units("-40 c to f").value, "-40 °F")
        self.assertEqual(units("-40 f to c").value, "-40 °C")

    def test_kelvin_is_absolute(self):
        self.assertEqual(units("0 c to k").value, "273.15 K")
        self.assertEqual(units("0 k to c").value, "-273.15 °C")

    def test_body_temperature_converts_exactly(self):
        self.assertEqual(units("98.6 f to c").value, "37 °C")

    def test_affine_conversion_states_its_oracle(self):
        outcome = units("20 c to f")
        self.assertIs(outcome.provenance.verification, Verification.VERIFIED)
        self.assertIn("fixed points", outcome.provenance.detail)
        self.assertIn("round-trip", outcome.provenance.detail)

    def test_temperature_cannot_be_converted_to_a_length(self):
        outcome = units("20 c to m")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("Θ^1", outcome.detail)
        self.assertIn("L^1", outcome.detail)

    def test_unknown_unit_is_refused(self):
        outcome = units("3 blorks to m")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("unknown unit", outcome.detail)

    def test_not_a_conversion_is_refused(self):
        outcome = units("how do I add fractions")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("not a conversion", outcome.detail)

    def test_verified_outcome_states_the_round_trip(self):
        outcome = units("12 km to m")
        self.assertIs(outcome.provenance.verification, Verification.VERIFIED)
        self.assertIn("round-trip", outcome.provenance.detail)

    def test_parse_conversion_extracts_the_parts(self):
        parsed = parse_conversion("12 km/h to m/s")
        self.assertIsNotNone(parsed)
        value, source, target = parsed
        self.assertEqual(str(value), "12")
        self.assertEqual(source, "km/h")
        self.assertEqual(target, "m/s")
        self.assertIsNone(parse_conversion("no numbers here at all"))


class TestAlgebra(unittest.TestCase):
    @unittest.skipUnless(HAS_SYMPY, "sympy is not installed here")
    def test_linear_equation_is_solved_and_substituted(self):
        outcome = algebra.solve_equation("solve 2x + 3 = 11")
        self.assertIs(outcome.status, ToolStatus.OK)
        self.assertIn("x = 4", outcome.value)
        self.assertIs(outcome.provenance.verification, Verification.VERIFIED)
        self.assertIn("residues 0", outcome.provenance.detail)

    @unittest.skipUnless(HAS_SYMPY, "sympy is not installed here")
    def test_quadratic_reports_every_root(self):
        outcome = algebra.solve_equation("solve x^2 = 4")
        self.assertIs(outcome.status, ToolStatus.OK)
        self.assertIn("x = -2", outcome.value)
        self.assertIn("x = 2", outcome.value)

    @unittest.skipUnless(HAS_SYMPY, "sympy is not installed here")
    def test_implicit_multiplication_is_understood(self):
        outcome = algebra.solve_equation("3x = 12")
        self.assertIs(outcome.status, ToolStatus.OK)
        self.assertIn("x = 4", outcome.value)

    def test_expression_without_equals_is_refused(self):
        # Runs whether or not sympy is installed: shape validation comes first.
        outcome = algebra.solve_equation("2x + 3")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("not an equation", outcome.detail)

    @unittest.skipUnless(HAS_SYMPY, "sympy is not installed here")
    def test_two_unknowns_are_refused(self):
        outcome = algebra.solve_equation("2x + y = 5")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("one unknown", outcome.detail)

    def test_unsafe_tokens_are_refused(self):
        outcome = algebra.solve_equation("__import__('os') = 1")
        self.assertIs(outcome.status, ToolStatus.REFUSED)
        self.assertIn("will not evaluate", outcome.detail)

    @unittest.skipUnless(HAS_SYMPY, "sympy is not installed here")
    def test_available_reports_true_when_sympy_imports(self):
        self.assertTrue(algebra.available())

    @unittest.skipIf(HAS_SYMPY, "sympy is installed, so the missing path cannot be shown")
    def test_missing_sympy_is_unavailable_not_a_wrong_answer(self):
        outcome = algebra.solve_equation("solve 2x = 4")
        self.assertIs(outcome.status, ToolStatus.UNAVAILABLE)
        self.assertIsNone(outcome.value)
        self.assertIs(outcome.provenance.verification, Verification.UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
