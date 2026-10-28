"""A validator is only load-bearing if it refuses."""
from __future__ import annotations

import unittest

from vera_bishop.bark.errors import DataContractError
from vera_bishop.bark.validation import (
    require_mapping,
    require_nonempty_string,
    require_sequence,
    require_type,
    validate_range,
    validate_unit_interval,
)


class TestRequireType(unittest.TestCase):
    def test_passes_the_value_through_unchanged(self):
        self.assertEqual(require_type(7, int), 7)
        self.assertEqual(require_type("x", str, "label"), "x")

    def test_accepts_a_tuple_of_acceptable_types(self):
        self.assertEqual(require_type(1.5, (int, float)), 1.5)
        self.assertEqual(require_type(3, (int, float)), 3)

    def test_refuses_and_names_the_offender(self):
        with self.assertRaises(DataContractError) as caught:
            require_type("nope", int, "count")
        self.assertIn("count", str(caught.exception))
        self.assertEqual(caught.exception.context["name"], "count")
        self.assertEqual(caught.exception.context["expected"], "int")
        self.assertEqual(caught.exception.context["got"], "str")

    def test_describes_a_tuple_of_types_in_the_message(self):
        with self.assertRaises(DataContractError) as caught:
            require_type(None, (int, float))
        self.assertIn("int or float", str(caught.exception))


class TestRequireNonemptyString(unittest.TestCase):
    def test_accepts_text_with_content(self):
        self.assertEqual(require_nonempty_string("  hi  "), "  hi  ")

    def test_refuses_whitespace_only(self):
        with self.assertRaises(DataContractError) as caught:
            require_nonempty_string("   \n\t ", "subject")
        self.assertEqual(caught.exception.context["name"], "subject")

    def test_refuses_a_non_string(self):
        with self.assertRaises(DataContractError):
            require_nonempty_string(42)


class TestValidateRange(unittest.TestCase):
    def test_returns_a_float(self):
        self.assertIsInstance(validate_range(2, 0, 10), float)
        self.assertEqual(validate_range(2.5, 0.0, 3.0), 2.5)

    def test_refuses_bool_because_a_flag_is_not_a_measurement(self):
        with self.assertRaises(DataContractError):
            validate_range(True, 0, 1)

    def test_refuses_non_numeric(self):
        with self.assertRaises(DataContractError):
            validate_range("0.5", 0, 1)

    def test_refuses_infinity_and_nan(self):
        for bad in (float("inf"), float("-inf"), float("nan")):
            with self.assertRaises(DataContractError):
                validate_range(bad)

    def test_enforces_floor_and_ceiling(self):
        with self.assertRaises(DataContractError) as low:
            validate_range(-0.1, 0.0, 1.0, "salience")
        self.assertEqual(low.exception.context["minimum"], 0.0)
        with self.assertRaises(DataContractError) as high:
            validate_range(1.1, 0.0, 1.0, "salience")
        self.assertEqual(high.exception.context["maximum"], 1.0)

    def test_bounds_are_optional(self):
        self.assertEqual(validate_range(-100.0), -100.0)
        self.assertEqual(validate_range(1e9), 1e9)

    def test_boundaries_are_inclusive(self):
        self.assertEqual(validate_range(0.0, 0.0, 1.0), 0.0)
        self.assertEqual(validate_range(1.0, 0.0, 1.0), 1.0)


class TestValidateUnitInterval(unittest.TestCase):
    def test_accepts_the_interval(self):
        for value in (0.0, 0.25, 0.5, 1.0):
            self.assertEqual(validate_unit_interval(value), value)

    def test_refuses_outside_the_interval(self):
        for value in (-0.01, 1.01, 2):
            with self.assertRaises(DataContractError):
                validate_unit_interval(value, "confidence")


class TestRequireMapping(unittest.TestCase):
    def test_accepts_a_dict_and_returns_it(self):
        data = {"a": 1}
        self.assertIs(require_mapping(data), data)

    def test_refuses_a_list(self):
        with self.assertRaises(DataContractError):
            require_mapping([("a", 1)])


class TestRequireSequence(unittest.TestCase):
    def test_accepts_a_list_and_a_tuple(self):
        self.assertEqual(require_sequence([1, 2]), [1, 2])
        self.assertEqual(require_sequence((1, 2)), (1, 2))

    def test_refuses_a_bare_string_or_bytes(self):
        for bad in ("abc", b"abc", bytearray(b"abc")):
            with self.assertRaises(DataContractError) as caught:
                require_sequence(bad, "items")
            self.assertEqual(caught.exception.context["name"], "items")

    def test_refuses_a_number(self):
        with self.assertRaises(DataContractError):
            require_sequence(3)


class TestTaxonomy(unittest.TestCase):
    def test_every_failure_is_the_one_error_family(self):
        """Callers catch DataContractError, never a bare TypeError/ValueError."""
        for call in (
            lambda: require_type(1, str),
            lambda: require_nonempty_string(""),
            lambda: validate_range("x"),
            lambda: validate_unit_interval(2),
            lambda: require_mapping(1),
            lambda: require_sequence(1),
        ):
            with self.assertRaises(DataContractError):
                call()


if __name__ == "__main__":
    unittest.main()
