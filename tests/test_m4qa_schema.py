"""Return compatibility tooling: strict draft-04 validator, cross-field rules and Codex's mapping.

Schema-dependent tests skip when the pinned official files are not available. Set
VELORA_ITR_SCHEMA_DIR to a directory containing ITR-1.json and ITR-4.json (v1.1).
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from velora_qa.schema_check import SchemaUnavailable, check_document, load_pinned
from velora_qa.schema_check.__main__ import main as cli
from velora_qa.schema_check.draft4 import UnsupportedSchema, Validator, assemble
from velora_qa.schema_check.rules import check_return
from velora_qa.schema_check.samples import itr1_late01, itr4_44ad01, mutate

_REPO = Path(__file__).resolve().parents[1]  # merged layout: velora/ sits beside tests/
MAIN = Path(os.environ.get("VELORA_MAIN_TREE", _REPO if (_REPO / "velora").is_dir() else _REPO.parent / "VeloraAi"))
SCHEMA_DIR = Path(os.environ.get("VELORA_ITR_SCHEMA_DIR", MAIN / ".velora-dev" / "m3" / "official"))


def schemas():
    try:
        return {form: load_pinned(SCHEMA_DIR, form) for form in ("ITR-1", "ITR-4")}
    except SchemaUnavailable as exc:
        raise unittest.SkipTest(str(exc))


def statuses(document) -> dict:
    out = {}
    for item in check_return(document):
        out.setdefault(item.rule, set()).add(item.status)
    return out


class ValidatorUnits(unittest.TestCase):
    def test_unknown_keywords_are_refused(self):
        with self.assertRaises(UnsupportedSchema):
            Validator({"type": "object", "properties": {"a": {"oneOf": [{"type": "string"}]}}})
        with self.assertRaises(UnsupportedSchema):
            Validator({"type": "integer", "exclusiveMinimum": 3})

    def test_draft4_semantics(self):
        v = Validator({"type": "object", "additionalProperties": False, "required": ["n"], "properties": {
            "n": {"type": "integer", "minimum": 0, "maximum": 10, "exclusiveMaximum": True, "pattern": "[1-9]"},
            "s": {"type": "string", "pattern": "ITR-1", "maxLength": 6},
            "e": {"enum": [1, "1"]}, "m": {"type": "number", "multipleOf": 0.01}}})
        self.assertEqual(v.errors({"n": 3}), [])
        self.assertEqual({i.keyword for i in v.errors({"n": True})}, {"type"})
        self.assertEqual({i.keyword for i in v.errors({"n": 10})}, {"maximum"})
        self.assertEqual({i.keyword for i in v.errors({"n": 1, "x": 1})}, {"additionalProperties"})
        self.assertEqual({i.keyword for i in v.errors({})}, {"required"})
        self.assertEqual(v.errors({"n": 1, "s": "xITR-1"}), [])  # draft-04 patterns are unanchored
        self.assertEqual({i.keyword for i in v.errors({"n": 1, "e": True})}, {"enum"})
        self.assertEqual({i.keyword for i in v.errors({"n": 1, "m": 0.125})}, {"multipleOf"})
        self.assertEqual(v.errors({"n": 1, "m": 33.33}), [])
        advisory = [i for i in v.validate({"n": 0}) if i.severity == "ADVISORY"]
        self.assertEqual([i.keyword for i in advisory], ["pattern"])

    def test_assemble_skips_unknown_values(self):
        doc = assemble({"/ITR/ITR1/A/0/B": 1, "/ITR/ITR1/A/1/B": 2, "/ITR/ITR1/C": None, "/ITR/ITR1/D": 0})
        self.assertEqual(doc, {"ITR": {"ITR1": {"A": [{"B": 1}, {"B": 2}], "D": 0}}})


class OfficialSchemaConformance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = schemas()

    def agree(self, form, document):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed for the cross-check")
        mine = {(i.path.rstrip("/"), i.keyword) for i in Validator(self.schemas[form]).errors(document)}
        theirs = set()
        for error in jsonschema.Draft4Validator(self.schemas[form]).iter_errors(document):
            path = "/" + "/".join(map(str, error.absolute_path))
            if error.validator == "required":
                missing = error.message.split("'")[1]
                path = path.rstrip("/") + "/" + missing
            if error.validator == "additionalProperties":
                extra = error.message.split("'")[1]
                path = path.rstrip("/") + "/" + extra
            theirs.add((path.rstrip("/"), error.validator))
        self.assertEqual(mine, theirs)
        return mine

    def test_complete_synthetic_returns_conform(self):
        self.assertEqual(self.agree("ITR-1", itr1_late01()), set())
        self.assertEqual(self.agree("ITR-4", itr4_44ad01()), set())

    def test_validator_matches_jsonschema_on_mutations(self):
        r1, r4 = "ITR/ITR1/", "ITR/ITR4/"
        cases = [
            ("ITR-1", itr1_late01(), r1 + "Form_ITR1/AssessmentYear", "2025"),
            ("ITR-1", itr1_late01(), r1 + "FilingStatus/ItrFilingDueDate", "2026-08-31"),
            ("ITR-1", itr1_late01(), r1 + "ITR1_TaxComputation/EducationCess", 2880.6),
            ("ITR-1", itr1_late01(), r1 + "ITR1_TaxComputation/Rebate87A", 60001),
            ("ITR-1", itr1_late01(), r1 + "PersonalInfo/PAN", "ZZZPZ999Z"),
            ("ITR-1", itr1_late01(), r1 + "PersonalInfo/Address/PinCode", "411001"),
            ("ITR-1", itr1_late01(), r1 + "PersonalInfo/EmployerCategory", "PRIVATE"),
            ("ITR-1", itr1_late01(), r1 + "Verification", ...),
            ("ITR-1", itr1_late01(), r1 + "ITR1_IncomeDeductions/DeductionUs16ia", 75001),
            ("ITR-1", itr1_late01(), r1 + "TDSonSalaries/TDSonSalary/0/EmployerOrDeductorOrCollectDetl/TAN", "ABCD12345E"),
            ("ITR-1", itr1_late01(), r1 + "Unexpected", 1),
            ("ITR-4", itr4_44ad01(), r4 + "ScheduleBP/PersumptiveInc44AD/GrsTotalTrnOver", 30000010),
            ("ITR-4", itr4_44ad01(), r4 + "ScheduleBP/NatOfBus44AD/0/CodeAD", "99999"),
            ("ITR-4", itr4_44ad01(), r4 + "PersonalInfo/Status", "C"),
            ("ITR-4", itr4_44ad01(), r4 + "Verification/Capacity", "X"),
        ]
        for form, base, path, value in cases:
            with self.subTest(path=path):
                found = self.agree(form, mutate(base, path, value))
                self.assertTrue(found, "mutation should be rejected")

    def test_check_document_and_cli(self):
        report = check_document(itr1_late01(), SCHEMA_DIR)
        self.assertTrue(report["conforms_to_schema"])
        self.assertEqual(report["rule_failures"], 0)
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp, "good.json"), Path(tmp, "bad.json")
            good.write_text(json.dumps(itr4_44ad01()), "utf-8")
            bad.write_text(json.dumps(mutate(itr4_44ad01(), "ITR/ITR4/TaxPaid/BalTaxPayable", 11330)), "utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(cli([str(good), "--schema-dir", str(SCHEMA_DIR)]), 0)
                self.assertEqual(cli([str(bad), "--schema-dir", str(SCHEMA_DIR)]), 1)
            text = out.getvalue()
            self.assertIn("DERIVED-BALANCE", text)
            self.assertNotIn("ZZZPZ9999Z", text)  # reports paths and rules, never values

    def test_hash_pinning(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "ITR-1.json").write_text("{}", "utf-8")
            with self.assertRaises(SchemaUnavailable):
                load_pinned(tmp, "ITR-1")


class CrossFieldRules(unittest.TestCase):
    def test_samples_pass_every_evaluated_rule(self):
        for document in (itr1_late01(), itr4_44ad01()):
            results = check_return(document)
            self.assertFalse([r for r in results if r.status in {"FAIL", "UNSUPPORTED"}], results)
            self.assertGreater(sum(r.status == "PASS" for r in results), 30)

    def test_itr1_mutations(self):
        r = "ITR/ITR1/"
        expectations = [
            ({r + "ITR1_IncomeDeductions/TotalIncome": 1300010}, "ITR1-VR24"),
            ({r + "ITR1_TaxComputation/EducationCess": 3001}, "ITR1-VR26"),
            ({r + "ITR1_TaxComputation/EducationCess": 3001}, "UTILITY-CESS"),
            ({r + "FilingStatus/OptOutNewTaxRegime": "Y"}, "ITR1-VR151"),
            ({r + "TaxPaid/BalTaxPayable": 10}, "ITR1-VR105/106"),
            ({r + "TaxPaid/TaxesPaid/TDS": 60001}, "ITR1-VR103"),
            ({r + "TaxPayments/TaxPayment/0/DateDep": "2026-03-31"}, "ITR1-VR108-111"),
            ({r + "ITR1_IncomeDeductions/Salary": 1374999}, "ITR1-VR59"),
            ({r + "ITR1_TaxComputation/IntrstPay/LateFilingFee234F": 1000}, "DERIVED-234F-AMOUNT"),
            ({r + "PersonalInfo/EmployerCategory": "NA"}, "ITR1-VR210"),
            ({r + "ITR1_IncomeDeductions/DeductUndChapVIA/Section80C": 150000,
              r + "ITR1_IncomeDeductions/DeductUndChapVIA/TotalChapVIADeductions": 150000}, "ITR1-VR146"),
            ({r + "PersonalInfo/DOB": "1966-04-01", r + "FilingStatus/OptOutNewTaxRegime": "Y",
              r + "ITR1_IncomeDeductions/DeductUndChapVIA/Section80TTA": 1000,
              r + "ITR1_IncomeDeductions/DeductUndChapVIA/TotalChapVIADeductions": 1000}, "ITR1-VR13"),
            ({r + "PersonalInfo/DOB": "1966-04-02", r + "FilingStatus/OptOutNewTaxRegime": "Y",
              r + "ITR1_IncomeDeductions/DeductUndChapVIA/Section80TTB": 1000,
              r + "ITR1_IncomeDeductions/DeductUndChapVIA/TotalChapVIADeductions": 1000}, "ITR1-VR15"),
            ({r + "ITR1_TaxComputation/Rebate87A": 1}, "DERIVED-87A-NEW"),
        ]
        for changes, rule in expectations:
            with self.subTest(rule=rule):
                document = itr1_late01()
                for path, value in changes.items():
                    document = mutate(document, path, value)
                self.assertIn("FAIL", statuses(document).get(rule, set()), rule)

    def test_itr4_mutations(self):
        bp = "ITR/ITR4/ScheduleBP/PersumptiveInc44AD/"
        expectations = [
            ({bp + "PersumptiveInc44AD6Per": 1439999, bp + "PersumptiveInc44AD8Per": 80001}, "ITR4-VR5"),
            ({bp + "PersumptiveInc44AD6Per": 1440001, bp + "PersumptiveInc44AD8Per": 79999}, "ITR4-VR6"),
            ({bp + "TotPersumptiveInc44AD": 1520001}, "ITR4-VR7"),
            ({bp + "TotPersumptiveInc44AD": 25000001}, "ITR4-VR8"),
            ({bp + "GrsTotalTrnOverInCash": 1500000, bp + "GrsTrnOverBank": 23500000}, "ITR4-VR237"),
            ({bp + "GrsTrnOverAnyOthMode": 1}, "ITR4-VR239"),
            ({"ITR/ITR4/ScheduleBP/FinanclPartclrOfBusiness/CashInHand": ...}, "ITR4-VR139"),
            ({"ITR/ITR4/PersonalInfo/Status": "H", "ITR/ITR4/TaxComputation/Rebate87A": 1}, "ITR4-VR50"),
            ({"ITR/ITR4/FilingStatus/F10IEACurrAYOldRegime": "Y"}, "ITR4-VR228/353"),
        ]
        for changes, rule in expectations:
            with self.subTest(rule=rule):
                document = itr4_44ad01()
                for path, value in changes.items():
                    document = mutate(document, path, value)
                self.assertIn("FAIL", statuses(document).get(rule, set()), rule)

    def test_absent_inputs_are_not_evaluated_and_scope_is_flagged(self):
        document = mutate(itr1_late01(), "ITR/ITR1/ITR1_TaxComputation/EducationCess", ...)
        self.assertEqual(statuses(document)["ITR1-VR26"], {"NOT_EVALUATED"})
        document = mutate(itr1_late01(), "ITR/ITR1/Schedule80G", {"TotalEligibleDonation": 0})
        self.assertIn("UNSUPPORTED", statuses(document)["VELORA-SCOPE"])


class CodexMappingCompatibility(unittest.TestCase):
    """Run Codex's compose_draft on QA fixtures and inspect the assembled official projection."""

    KNOWN_GAPS = {"CreationInfo", "Form_ITR1", "Form_ITR4", "IncomeOthSrc", "GrossSalary", "NetSalary", "DeductionUs16",
                  "IncomeFromSal", "TotalIncomeChargeableUnHP"}

    @classmethod
    def setUpClass(cls):
        cls.schemas = schemas()
        from m4qa_codex_bridge import available, build
        if not available():
            raise unittest.SkipTest("velora.return_mapping or the official schemas are unavailable")
        from m4qa_support import cases
        cls.build = staticmethod(build)
        cls.cases = {c["id"]: c for c in cases()}

    def project(self, case_id, **business):
        record, projection = self.build(self.cases[case_id], business_changes=business or None)
        document = assemble(projection)
        issues = Validator(self.schemas[record["form"]]).errors(document)
        return record, projection, document, issues

    def test_supported_drafts_have_only_known_required_gaps(self):
        for case_id, business in (("NEW-06", {}), ("INTEREST-REFUND-01", {}), ("44ADA-01", {}),
                                  ("44AD-01", {"profit_at_6_percent": "1440000", "profit_at_8_percent": "80000"})):
            with self.subTest(case=case_id):
                record, _, document, issues = self.project(case_id, **business)
                self.assertFalse([i for i in issues if i.keyword != "required"], "populated fields violate the schema")
                gaps = {i.path.split("/")[3] if i.path.count("/") == 3 else i.path.split("/")[-1] for i in issues
                        if "ChapVIA/" not in i.path}
                self.assertLessEqual(gaps, self.KNOWN_GAPS, f"new required gaps: {gaps - self.KNOWN_GAPS}")
                self.assertFalse([r for r in check_return(document) if r.status == "FAIL"])
                self.assertNotIn("BLOCKING", {f["severity"] for f in record["validation"]["findings"]})

    def test_d1_paise_fields_are_dropped_not_rounded(self):
        record, projection, _, issues = self.project("ROUND-PARITY-D1")
        dropped = {path.rsplit("/", 1)[1] for path, value in projection.items() if value is None}
        self.assertTrue({"EducationCess", "GrossTaxLiability", "NetTaxLiability", "TotTaxPlusIntrstPay"} <= dropped)
        self.assertIn(("fractional_official_values", "REVIEW"),
                      {(f["id"], f["severity"]) for f in record["validation"]["findings"]})
        self.assertEqual(projection["/ITR/ITR1/TaxPaid/BalTaxPayable"], 0)  # utility rounding would give 10

    def test_d2_rule_agrees_with_the_upstream_computation_gate(self):
        with self.assertRaisesRegex(ValueError, "PROFIT_EXCEEDS_RECEIPTS"):
            self.project("44AD-06", profit_at_6_percent="1500000", profit_at_8_percent="0")
        document = mutate(itr4_44ad01(), "ITR/ITR4/ScheduleBP/PersumptiveInc44AD/TotPersumptiveInc44AD", 31000000)
        self.assertIn("FAIL", statuses(document)["ITR4-VR8"])


if __name__ == "__main__":
    unittest.main()
