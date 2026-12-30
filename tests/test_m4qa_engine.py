"""Independent validation of the M3 engine against hand-worked AY 2026-27 values.

Read-only with respect to the engine: nothing here patches or monkeypatches velora. Known
discrepancies are marked ``expectedFailure`` so that a fix is reported as an unexpected success.
"""

import hashlib
import random
import unittest
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from m4qa_support import (ENGINE_UNOBSERVABLE, base_declarations, cases, engine_result, money_equal,
                          reference_result)

ENGINE_FILES = ("tax_rules.py", "tax_payments.py", "tax_presumptive.py", "tax_eligibility.py", "tax_case.py")


def engine_fingerprint() -> dict:
    import velora
    root = Path(velora.__file__).parent
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest()[:16] for name in ENGINE_FILES}


def as_decimal(value):
    if isinstance(value, Fraction):
        return Decimal(value.numerator) / Decimal(value.denominator)
    return value


class EngineAgainstHandValues(unittest.TestCase):
    def check(self, case):
        result = engine_result(case)
        expected = case["expected"]
        if expected.get("eligible") is False:
            self.assertIsNone(result["computation"], "a blocked case must not produce a computation")
            self.assertEqual(result["eligibility"], "STATUTORILY_INELIGIBLE")
            self.assertIn(expected["blocking_rule"], result["issues"])
            return
        if expected.get("payable", 0) is None:
            self.assertIsNone(result.get("payable"))
            return
        self.assertEqual(result["eligibility"], "STATUTORILY_ELIGIBLE", result["issues"])
        self.assertEqual(result["computation"]["status"], "COMPLETE_PREVIEW", result["issues"])
        for key, value in expected.items():
            if key in ENGINE_UNOBSERVABLE:
                continue
            self.assertTrue(money_equal(result.get(key), value), f"{key}: engine {result.get(key)} != {value}")

    def test_supported_cases(self):
        for case in cases():
            if case.get("discrepancy") == "D2":
                continue
            with self.subTest(case=case["id"]):
                self.check(case)

    @unittest.expectedFailure
    def test_d2_44ad_profit_above_turnover_is_rejected(self):
        self.check(next(c for c in cases() if c["id"] == "44AD-06"))

    @unittest.expectedFailure
    def test_d2_44ada_profit_above_receipts_is_rejected(self):
        self.check(next(c for c in cases() if c["id"] == "44ADA-04"))

    def test_d1_engine_follows_statute_not_utility_rounding(self):
        case = next(c for c in cases() if c["id"] == "ROUND-PARITY-D1")
        engine, reference = engine_result(case), reference_result(case)
        self.assertEqual(Decimal(engine["payable"]), 0)
        self.assertEqual(reference["utility"]["BalTaxPayable"], 10)
        # A return mapped directly from the engine would report BalTaxPayable 0 where the official
        # utility derives 10 from the same integer fields. M4 needs an explicit mapping policy.


class EligibilityAndRegime(unittest.TestCase):
    def test_eligibility_cases(self):
        from velora.tax_eligibility import eligibility
        for case in cases("eligibility_cases"):
            with self.subTest(case=case["id"]):
                changes = dict(case["changes"])
                year = changes.pop("assessment_year", "2026-27")
                d = base_declarations(case["form"], **changes)
                result = eligibility(year, case["form"], d, Decimal(700000))
                keys = {item["key"] for item in result["reasons"]}
                if "expected_status" in case:
                    self.assertEqual(result["status"], case["expected_status"], keys)
                if "expected_not_blocked_by" in case:
                    self.assertNotIn(case["expected_not_blocked_by"], keys)

    def test_regime_cases(self):
        from velora.tax_case import regime_option
        for case in cases("regime_cases"):
            with self.subTest(case=case["id"]):
                self.assertEqual(regime_option(case["regime"], base_declarations("ITR-1", **case["changes"])),
                                 case["expected"])


class DifferentialSweep(unittest.TestCase):
    """Engine and clean-room reference must agree on every component across boundary grids."""

    KEYS = ("total_income", "tax_on_total_income", "rebate_87a", "marginal_relief_87a", "cess",
            "tax_before_credits", "interest_234a", "interest_234b", "interest_234c", "fee_234f", "payable", "refund")

    def compare(self, case):
        engine, reference = engine_result(case), reference_result(case)
        self.assertEqual(engine["eligible"], reference["eligible"], (case, engine["issues"]))
        if not reference["eligible"]:
            return False
        for key in self.KEYS:
            self.assertTrue(money_equal(engine.get(key), as_decimal(reference.get(key))),
                            f"{key}: engine {engine.get(key)} reference {reference.get(key)} for {case}")
        return True

    def test_salary_boundaries(self):
        edges = [0, 75_000, 250_000, 300_000, 400_000, 475_000, 500_000, 550_000, 800_000, 875_000, 1_000_000,
                 1_050_000, 1_200_000, 1_275_000, 1_345_580, 1_345_590, 1_600_000, 1_675_000, 2_000_000,
                 2_400_000, 2_475_000, 5_000_000, 5_075_000, 5_075_010]
        count = 0
        for edge in edges:
            for delta in ("-10", "-5", "-0.01", "0", "0.99", "4.99", "5", "10"):
                salary = Decimal(edge) + Decimal(delta)
                if salary < 0:
                    continue
                for regime in ("NEW", "OLD"):
                    for age in ("UNDER_60", "60_TO_79", "80_PLUS"):
                        case = {"id": "sweep", "form": "ITR-1", "regime": regime, "age": age, "salary": str(salary)}
                        with self.subTest(salary=str(salary), regime=regime, age=age):
                            count += bool(self.compare(case))
        self.assertGreater(count, 900, "most sweep points must be computable, not just jointly blocked")

    def test_credit_and_interest_grid(self):
        rng = random.Random(20261230)
        for _ in range(300):
            salary = rng.randrange(800_000, 3_000_000, 5)
            tds = rng.randrange(0, 400_000)
            advance = []
            if rng.random() < .5:
                for on in ("2025-06-14", "2025-09-15", "2025-12-15", "2026-03-15", "2026-03-31"):
                    if rng.random() < .5:
                        advance.append([on, str(rng.randrange(1, 60_000))])
            filing = rng.choice(["2026-04-01", "2026-07-31", "2026-08-01", "2026-10-15", "2026-12-31"])
            case = {"id": "grid", "form": "ITR-1", "regime": "NEW", "salary": str(salary), "tds": str(tds),
                    "advance": advance, "filing_date": filing}
            with self.subTest(case=case):
                self.compare(case)

    def test_presumptive_grid(self):
        rng = random.Random(44)
        computed = 0
        for _ in range(200):
            scheme = rng.choice(["44AD", "44ADA"])
            cap = 30_000_000 if scheme == "44AD" else 7_500_000
            cash = rng.randrange(0, cap // 10)
            bank = rng.randrange(100_000, cap)
            late = rng.randrange(0, cap // 20)
            receipts = [[str(cash), "CASH", "2026-01-10"], [str(bank), "ECS", "2026-02-10"],
                        [str(late), "ECS", "2026-08-31"]]
            total = cash + bank + late
            minimum = (Fraction(bank * 6 + (total - bank) * 8, 100) if scheme == "44AD" else Fraction(total, 2))
            declared = int(minimum) + 1 + rng.randrange(0, 50_000)
            declared = min(declared, total)
            case = {"id": "pgrid", "form": "ITR-4", "regime": "NEW", "scheme": scheme, "receipts": receipts,
                    "declared_profit": str(declared), "filing_date": "2026-08-20",
                    "advance": [["2026-03-15", str(rng.randrange(0, 300_000))]]}
            with self.subTest(case=case):
                computed += bool(self.compare(case))
        self.assertGreater(computed, 100)


class EngineFingerprint(unittest.TestCase):
    def test_fingerprint_is_recorded(self):
        prints = engine_fingerprint()
        self.assertEqual(len(prints), len(ENGINE_FILES))
        print("\n[m4qa] engine fingerprint:", prints)


if __name__ == "__main__":
    unittest.main()
