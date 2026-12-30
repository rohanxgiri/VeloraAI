"""The clean-room reference must reproduce every hand-worked fixture value (no velora import)."""

import unittest
from decimal import Decimal
from fractions import Fraction

from m4qa_support import cases, money_equal, reference_result
from velora_qa import money
from velora_qa.reference_tax import excel_round, months_inclusive, interest_base, r288


class ReferenceAgainstHandValues(unittest.TestCase):
    def test_computation_cases(self):
        for case in cases():
            with self.subTest(case=case["id"]):
                result = reference_result(case)
                expected = case["expected"]
                if expected.get("eligible") is False:
                    self.assertFalse(result["eligible"])
                    self.assertEqual(result["blocking_rule"], expected["blocking_rule"])
                    continue
                for key, value in expected.items():
                    actual = result.get(key)
                    if isinstance(actual, Fraction):
                        actual = Decimal(actual.numerator) / Decimal(actual.denominator)
                    self.assertTrue(money_equal(actual, value), f"{key}: {actual} != {value}")

    def test_utility_parity_cases(self):
        for case in cases():
            if "utility_expected" not in case:
                continue
            with self.subTest(case=case["id"]):
                utility = reference_result(case)["utility"]
                for key, value in case["utility_expected"].items():
                    self.assertEqual(utility[key], Fraction(value), key)

    def test_reference_never_imports_engine(self):
        import velora_qa.reference_tax as module
        from pathlib import Path
        source = Path(module.__file__).read_text("utf-8")
        self.assertNotIn("from velora", source.replace("from velora_qa", ""))
        self.assertNotIn("import velora", source.replace("import velora_qa", ""))


class RoundingPrimitives(unittest.TestCase):
    def test_sections_288a_288b(self):
        for raw, expected in (("0", 0), ("4.99", 0), ("5", 10), ("1234.99", 1230), ("1235", 1240),
                              ("900004.99", 900000), ("900005", 900010), ("-3", 0)):
            with self.subTest(raw=raw):
                self.assertEqual(r288(Fraction(raw)), expected)

    def test_rule_119a(self):
        self.assertEqual(interest_base(Fraction("18099.99")), 18000)
        self.assertEqual(months_inclusive(__import__("datetime").date(2026, 8, 1),
                                          __import__("datetime").date(2026, 12, 31)), 5)
        self.assertEqual(months_inclusive(__import__("datetime").date(2026, 4, 1),
                                          __import__("datetime").date(2026, 4, 1)), 1)

    def test_excel_round_half_away_from_zero(self):
        self.assertEqual(excel_round(Fraction("2880.5")), 2881)
        self.assertEqual(excel_round(Fraction("2880.49")), 2880)
        self.assertEqual(excel_round(Fraction(5), -1), 10)
        self.assertEqual(excel_round(Fraction("4.99"), -1), 0)


class MoneyFormatting(unittest.TestCase):
    def test_indian_grouping_and_unknowns(self):
        self.assertEqual(money.indian_grouping(12345678), "1,23,45,678")
        self.assertEqual(money.indian_grouping(999), "999")
        self.assertEqual(money.format_inr(Decimal("1520000")), "₹15,20,000.00")
        self.assertEqual(money.format_inr(Decimal("-2140.5"), decimals=True), "-₹2,140.50")
        self.assertEqual(money.format_inr(None), "Not available")
        self.assertEqual(money.format_inr(Decimal("0")), "₹0.00")

    def test_paise_refuses_floats_and_extra_precision(self):
        with self.assertRaises(TypeError):
            money.paise(1.5)
        with self.assertRaises(TypeError):
            money.paise(True)
        with self.assertRaises(ValueError):
            money.paise("1.005")
        self.assertEqual(money.paise("12.5"), 1250)


if __name__ == "__main__":
    unittest.main()
