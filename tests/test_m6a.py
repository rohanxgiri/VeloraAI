"""M6A official ITR JSON export: gates, metadata, rounding, provenance and access boundaries.

All taxpayer data is synthetic. A synthetic software registration and a synthetic capability
registry exercise the complete export path. Neither is an ITD-issued identifier or a real
utility result, and every file they produce is labelled as synthetic test output.
"""

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sqlalchemy import text, update
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

import test_tax
from test_return import ReturnHarness
from velora import official_export
from velora.official_capability import registry_status, utility_verified
from velora.official_metadata import SoftwareRegistration, registration_status
from velora.official_models import OfficialExportRow
from velora.official_rounding import represent
from velora.return_fixtures import PAN, return_details

SCHEMA_DIR = Path(os.environ.get("VELORA_ITR_SCHEMA_DIR", ""))
EXPORT_DAY = date(2026, 7, 1)  # Before the fixtures' planned filing date of 10 July 2026.
SYNTHETIC_ID = "SW00000001"  # Test-only value. It is not an ITD-assigned identifier.


def registration(**changes) -> dict:
    return {"software_id": SYNTHETIC_ID, "json_created_by": SYNTHETIC_ID, "software_version": "m6a-test",
            "eri_registration_reference": "SYNTHETIC-NOT-ISSUED", "registered_entity": "Synthetic test organisation",
            "attested_by": "Synthetic test fixture", "attested_on": "2026-12-30", "environment": "SYNTHETIC_TEST"} | changes


def registry(verified=("ITR1_SALARY_INTEREST", "ITR4_44AD", "ITR4_44ADA"), environment="SYNTHETIC_TEST") -> dict:
    base = json.loads((Path(official_export.__file__).parents[1] / "docs" /
                       "official-export-capabilities-ay2026-27.json").read_text())
    base["environment"] = environment
    for key in verified:
        base["scenarios"][key] |= {"export": "ENABLED", "utility_round_trip": {
            "status": "VERIFIED", "utility": "SYNTHETIC TEST DOUBLE", "assessment_year": "2026-27",
            "performed_on": "2026-12-30", "evidence_sha256": "0" * 64}}
    return base


def schema_available() -> bool:
    return (SCHEMA_DIR / "ITR-1.json").exists() and (SCHEMA_DIR / "ITR-4.json").exists()


@unittest.skipUnless(schema_available(), "Set VELORA_ITR_SCHEMA_DIR to the pinned AY 2026-27 schemas")
class OfficialExportApiTests(ReturnHarness, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.config = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(official_export, "today", return_value=EXPORT_DAY))

    def configure(self, *, reg=None, reg_file=True, cap=None):
        env = {}
        if reg_file:
            (self.config / "registration.json").write_text(json.dumps(reg or registration()))
            env["VELORA_ITD_SOFTWARE_REGISTRATION"] = str(self.config / "registration.json")
        if cap is not None:
            (self.config / "registry.json").write_text(json.dumps(cap))
            env["VELORA_OFFICIAL_CAPABILITY_REGISTRY"] = str(self.config / "registry.json")
        self.enterContext(patch.dict(os.environ, env))

    def decide(self, loc, action, version, **fields):
        response = self.api.post(loc + "/reviews", headers=self.ca, json={
            "expected_review_version": version, "action": action, "reason": "Reviewed this synthetic return"} | fields)
        self.assertEqual(response.status_code, 200, response.text[:800])
        return response.json()

    def finalize(self, case, details, sources):
        self.record(case, details, sources=sources)
        draft = self.draft(case)
        self.assertNotEqual(draft["status"], "BLOCKED", draft["validation"]["findings"])
        loc = f"{case}/return/drafts/{draft['id']}"
        version = 0
        for finding in draft["validation"]["findings"]:
            if finding["severity"] == "REVIEW":
                self.decide(loc, "ACKNOWLEDGE_FINDING", version, finding_id=finding["id"])
                version += 1
        self.decide(loc, "APPROVE", version)
        final = self.decide(loc, "FINALIZE", version + 1)
        self.assertEqual(final["status"], "FINALIZED")
        return loc, final

    def itr1_final(self, *, credits=False, **changes):
        case, doc, _ = self.itr1(credits=credits)
        details = return_details() | {"aadhaar_applicable": False} | changes
        if credits:
            event = self.api.get(case + "/return/credit-events", headers=self.ca).raise_for_status().json()["items"][0]
            details["credits"] = [{"group_id": event["id"], "schedule": "SALARY_TDS", "name": "Synthetic Employer",
                                   "income_offered": "1200000"}]
        loc, _ = self.finalize(case, details, [self.source(doc)])
        return case, doc, loc

    def itr4_final(self, scheme):
        case, doc, _ = self.itr4(scheme)
        loc, _ = self.finalize(case, return_details(scheme) | {"aadhaar_applicable": False}, [self.source(doc)])
        return case, doc, loc

    def evaluation(self, loc):
        response = self.api.get(loc + "/official", headers=self.ca)
        self.assertEqual(response.status_code, 200, response.text[:800])
        return response.json()

    def confirm(self, loc, headers=None, status=200, **changes):
        statement = self.api.get(loc + "/official/taxpayer-confirmation", headers=self.client).raise_for_status().json()
        payload = {"draft_version": statement["draft_version"], "body_sha256": statement["body_sha256"],
                   "statement_version": statement["statement_version"], "accepted": True} | changes
        response = self.api.post(loc + "/official/taxpayer-confirmation", headers=headers or self.client, json=payload)
        self.assertEqual(response.status_code, status, response.text[:800])
        return response.json()

    def export(self, loc, status=201, acknowledged=()):
        response = self.api.post(loc + "/official/exports", headers=self.ca,
                                 json={"intermediary_city": "Pune", "reason": "Export the synthetic test return",
                                       "acknowledged_warnings": list(acknowledged)})
        self.assertEqual(response.status_code, status, response.text[:1500])
        return response.json()

    def download(self, loc, export_id, status=200):
        response = self.api.get(f"{loc}/official/exports/{export_id}", headers=self.ca)
        self.assertEqual(response.status_code, status, response.text[:800])
        return response

    def audit_events(self, case):
        return [row["event"] for row in self.api.get(case + "/audit?limit=100", headers=self.ca).json()["items"]]

    def save_artifacts(self, loc, scenario):
        """Write synthetic verification artifacts when VELORA_M6A_ARTIFACT_DIR is set."""
        target = os.environ.get("VELORA_M6A_ARTIFACT_DIR")
        if not target:
            return
        out = Path(target)
        out.mkdir(parents=True, exist_ok=True)
        candidate = self.api.get(loc + "/official/candidate", headers=self.ca)
        self.assertEqual(candidate.status_code, 200, candidate.text[:300])
        (out / f"{scenario}.candidate.json").write_bytes(candidate.content)
        draft = self.api.get(loc, headers=self.ca).json()
        fields = {key: {"label": item["label"], "state": item["state"],
                        "origin": item["provenance"]["origin"], "evidence_groups": item["provenance"]["evidence_groups"]}
                  for key, item in draft["fields"].items()}
        (out / f"{scenario}.fields.json").write_text(json.dumps(fields, indent=1))
        (out / f"{scenario}.evaluation.json").write_text(json.dumps(self.evaluation(loc), indent=1))

    def independent_check(self, document):
        from velora_qa.schema_check import check_document
        result = check_document(document, SCHEMA_DIR)
        self.assertEqual(result["schema_errors"], [])
        self.assertEqual([r for r in result["rules"] if r["status"] == "FAIL"], [])
        return result

    def test_default_release_configuration_keeps_export_blocked(self):
        case, _, loc = self.itr1_final()
        result = self.evaluation(loc)
        self.assertTrue(result["levels"]["internal_draft_available"])
        self.assertTrue(result["levels"]["schema_valid_official_representation"], result["gates"])
        self.assertFalse(result["levels"]["official_utility_compatibility_verified"])
        self.assertFalse(result["levels"]["export_available"])
        self.assertEqual(result["levels"]["government_filing"], "UNSUPPORTED")
        for blocker in ("TAXPAYER_CONFIRMATION", "SOFTWARE_REGISTRATION", "UTILITY_COMPATIBILITY_VERIFIED",
                        "SCENARIO_EXPORT_ENABLED"):
            self.assertIn(blocker, result["blockers"])
        self.assertEqual(result["rounding"]["status"], "EXACT")
        self.assertNotIn("MISSING", result["coverage"]["counts"])
        self.assertGreater(result["coverage"]["counts"]["ZERO_BY_DECLARATION"], 30)
        refused = self.api.post(loc + "/official/exports", headers=self.ca,
                                json={"intermediary_city": "Pune", "reason": "Attempt a blocked export"})
        self.assertEqual(refused.status_code, 409)
        self.assertFalse(refused.json()["detail"]["official_itr_json"])
        official = self.api.get(loc + "/export?format=official", headers=self.ca)
        self.assertEqual(official.status_code, 409)
        self.assertFalse(official.json()["detail"]["official_itr_json"])
        capability = self.api.get(loc + "/export-capabilities", headers=self.ca).json()
        self.assertEqual(capability["official_export_status"], "BLOCKED_UNVERIFIED")
        self.assertIn("OFFICIAL_EXPORT_REFUSED", self.audit_events(case))
        self.assertFalse(self.api.get(case + "/return/readiness", headers=self.ca).json()["official_export_allowed"])

    def test_itr1_synthetic_export_round_trips_through_the_independent_checker(self):
        self.configure(cap=registry())
        case, _, loc = self.itr1_final(credits=True)
        before = self.evaluation(loc)
        self.assertEqual(before["blockers"], ["TAXPAYER_CONFIRMATION"])
        self.save_artifacts(loc, "ITR1_SALARY_INTEREST")
        candidate = self.api.get(loc + "/official/candidate", headers=self.ca)
        self.assertEqual(candidate.status_code, 200, candidate.text[:500])
        self.assertIn("NOT-FOR-FILING", candidate.headers["content-disposition"])
        self.assertNotIn("CreationInfo", candidate.json()["ITR"]["ITR1"])
        confirmed = self.confirm(loc)
        self.assertIsNotNone(confirmed["confirmation_id"])
        self.assertEqual(self.confirm(loc)["confirmation_id"], confirmed["confirmation_id"])
        created = self.export(loc)
        self.assertEqual(created["environment"], "SYNTHETIC_TEST")
        self.assertEqual(self.export(loc, 200)["id"], created["id"])
        response = self.download(loc, created["id"])
        self.assertIn("SYNTHETIC-TEST-ONLY", response.headers["content-disposition"])
        self.assertEqual(response.headers["X-Velora-Export-Sha256"], created["sha256"])
        self.assertEqual(response.headers["X-Velora-Government-Filing"], "unsupported")
        document = response.json()
        body = document["ITR"]["ITR1"]
        self.assertEqual(body["CreationInfo"], {"SWVersionNo": "m6a-test", "SWCreatedBy": SYNTHETIC_ID,
                                                "JSONCreatedBy": SYNTHETIC_ID, "JSONCreationDate": "2026-07-01",
                                                "IntermediaryCity": "Pune", "Digest": "-"})
        self.assertEqual(body["Form_ITR1"]["AssessmentYear"], "2026")
        self.independent_check(document)
        # Semantic comparison with the approved computation rather than byte equality.
        draft = self.api.get(loc, headers=self.ca).json()
        computation = draft["computation"]
        self.assertEqual(body["ITR1_IncomeDeductions"]["TotalIncome"],
                         int(Decimal(computation["income"]["total_taxable_income"])))
        self.assertEqual(body["TaxPaid"]["TaxesPaid"]["TDS"], 20000)
        self.assertEqual(body["TDSonSalaries"]["TotalTDSonSalaries"], 20000)
        self.assertEqual(body["Refund"]["RefundDue"], int(Decimal(computation["settlement"]["refund"])))
        self.assertEqual(body["PersonalInfo"]["PAN"], PAN)
        self.assertEqual(body["ITR1_IncomeDeductions"]["UsrDeductUndChapVIA"]["Section80D"], 0)
        self.assertEqual(body["ITR1_IncomeDeductions"]["IncomeOthSrc"], 0)
        listed = self.api.get(loc + "/official/exports", headers=self.ca).json()["items"]
        self.assertTrue(listed[0]["current"])
        self.assertNotIn("content", listed[0])
        self.assertTrue(self.api.get(case + "/return/readiness", headers=self.ca).json()["official_export_allowed"])
        self.assertEqual(self.api.get(loc + "/export?format=official", headers=self.ca).content, response.content)
        events = self.audit_events(case)
        for event in ("OFFICIAL_TAXPAYER_CONFIRMATION_RECORDED", "OFFICIAL_EXPORT_CREATED", "OFFICIAL_EXPORT_DOWNLOADED",
                      "OFFICIAL_CANDIDATE_DOWNLOADED"):
            self.assertIn(event, events)
        official_rows = [row for row in self.api.get(case + "/audit?limit=100", headers=self.ca).json()["items"]
                         if row["event"].startswith("OFFICIAL_")]
        audit_text = json.dumps(official_rows)
        self.assertNotIn(PAN, audit_text)
        self.assertNotIn("SIM-001234567", audit_text)
        with Session(self.api.app.state.engine) as session:
            with self.assertRaises(DatabaseError):
                session.execute(update(OfficialExportRow).values(content="{}"))
                session.commit()
            session.rollback()
            with self.assertRaises(DatabaseError):
                session.execute(text("DELETE FROM official_export_confirmations"))
                session.commit()

    def presumptive_export(self, scheme):
        self.configure(cap=registry())
        _, _, loc = self.itr4_final(scheme)
        self.save_artifacts(loc, "ITR4_" + scheme)
        self.confirm(loc)
        warnings = self.evaluation(loc)["warnings"]
        self.assertEqual([item["id"] for item in warnings], ["BALANCE_PAYABLE_SECTION_140A"])
        refused = self.export(loc, 409)["detail"]
        self.assertIn("BALANCE_PAYABLE_SECTION_140A", refused["message"])
        created = self.export(loc, acknowledged=["BALANCE_PAYABLE_SECTION_140A"])
        self.assertEqual(created["scenario"], "ITR4_" + scheme)
        document = self.download(loc, created["id"]).json()
        self.independent_check(document)
        body = document["ITR"]["ITR4"]
        computed = self.api.get(loc, headers=self.ca).json()["computation"]
        schedule = body["ScheduleBP"]["PersumptiveInc" + scheme]
        total = schedule["GrsTotalTrnOver" if scheme == "44AD" else "GrsReceipt"]
        self.assertEqual(total, int(Decimal(computed["presumptive"]["verified_receipts"])))
        self.assertEqual(body["IncomeDeductions"]["IncomeFromBusinessProf"],
                         int(Decimal(computed["presumptive"]["declared_presumptive_income"])))
        self.assertEqual(body["IncomeDeductions"]["GrossSalary"], 0)
        self.assertEqual(body["IncomeDeductions"]["TotalIncomeChargeableUnHP"], 0)
        self.assertEqual(body["TaxComputation"]["GrossTaxLiability"],
                         int(Decimal(computed["tax"]["tax_before_credits_and_interest"])))
        self.assertEqual(body["PersonalInfo"]["Status"], "I")
        self.assertEqual(body["TaxPaid"]["BalTaxPayable"], int(Decimal(computed["settlement"]["tax_payable"])))
        return body

    def test_itr4_section_44ad_export(self):
        body = self.presumptive_export("44AD")
        schedule = body["ScheduleBP"]["PersumptiveInc44AD"]
        self.assertEqual(schedule["GrsTotalTrnOverInCash"], 800000)
        self.assertEqual(schedule["PersumptiveInc44AD6Per"] + schedule["PersumptiveInc44AD8Per"],
                         schedule["TotPersumptiveInc44AD"])

    def test_itr4_section_44ada_export(self):
        body = self.presumptive_export("44ADA")
        self.assertEqual(body["ScheduleBP"]["PersumptiveInc44ADA"]["GrsTotalTrnOverInCash44ADA"], 375000)

    def test_aadhaar_applicability_without_a_collected_number_blocks_export(self):
        self.configure(cap=registry())
        case, doc, _ = self.itr1()
        loc, _ = self.finalize(case, return_details(), [self.source(doc)])
        result = self.evaluation(loc)
        self.assertFalse(result["levels"]["schema_valid_official_representation"])
        self.assertIn("REQUIRED_FIELDS_COMPLETE", result["blockers"])
        self.assertIn("AADHAAR_NUMBER_NOT_COLLECTED", result["findings"])
        missing = [item for item in result["coverage"]["items"] if item["state"] == "MISSING"]
        self.assertEqual([item["path"] for item in missing], ["/ITR/ITR1/PersonalInfo/AadhaarCardNo"])
        statement = self.api.get(loc + "/official/taxpayer-confirmation", headers=self.client).json()
        self.assertFalse(statement["confirmation_available"])
        self.assertIsNone(statement["body_sha256"])
        self.assertEqual(self.api.get(loc + "/official/candidate", headers=self.ca).status_code, 409)
        self.export(loc, 409)

    def test_evidence_change_supersedes_an_export(self):
        self.configure(cap=registry())
        case, doc, loc = self.itr1_final()
        self.confirm(loc)
        created = self.export(loc)
        correction = self.api.patch(f"{case}/documents/{doc['id']}/fields", headers=self.ca, json={
            "expected_revision": doc["revision"], "decisions": [{"field": "gross_salary", "action": "CORRECT",
                         "value": "1265000", "reason": "Synthetic employer corrected the amount"}]})
        self.assertEqual(correction.status_code, 200, correction.text)
        refused = self.download(loc, created["id"], 409).json()["detail"]
        self.assertFalse(refused["current"])
        self.assertIn("DRAFT_CURRENT", refused["blockers"])
        self.assertTrue(refused["checks"]["content_intact"])
        self.assertEqual(self.api.get(loc + "/export?format=official", headers=self.ca).status_code, 409)
        self.assertFalse(self.api.get(loc + "/official/exports", headers=self.ca).json()["items"][0]["current"])
        self.assertFalse(self.api.get(case + "/return/readiness", headers=self.ca).json()["official_export_allowed"])
        self.assertIn("OFFICIAL_EXPORT_DOWNLOAD_REFUSED", self.audit_events(case))
        self.export(loc, 409)

    def test_role_and_cross_client_boundaries(self):
        self.configure(cap=registry())
        case, doc, _ = self.itr4("44AD")
        self.record(case, return_details("44AD") | {"aadhaar_applicable": False}, sources=[self.source(doc)])
        draft = self.draft(case)
        unfinalized = f"{case}/return/drafts/{draft['id']}"
        self.assertEqual(self.api.get(unfinalized + "/official/taxpayer-confirmation", headers=self.client).status_code, 403)
        _, _, loc = self.itr1_final()
        for headers in (self.client, self.other_client):
            self.assertIn(self.api.get(loc + "/official", headers=headers).status_code, {403, 404})
            self.assertIn(self.api.get(loc + "/official/candidate", headers=headers).status_code, {403, 404})
            response = self.api.post(loc + "/official/exports", headers=headers,
                                     json={"intermediary_city": "Pune", "reason": "Unauthorized export attempt"})
            self.assertIn(response.status_code, {403, 404})
        self.assertEqual(self.api.get(loc + "/official", headers=self.other_ca).status_code, 404)
        self.assertEqual(self.api.get(loc + "/official/taxpayer-confirmation", headers=self.other_client).status_code, 404)
        self.confirm(loc, headers=self.ca, status=403)
        self.confirm(loc, headers=self.other_client, status=404)
        self.confirm(loc, status=409, body_sha256="0" * 64)
        self.confirm(loc, status=409, draft_version=99)
        self.confirm(loc, status=422, accepted=False)
        self.export(loc, 409)
        evaluation = self.evaluation(loc)
        self.assertEqual(evaluation["blockers"], ["TAXPAYER_CONFIRMATION"])
        public = json.dumps(evaluation)
        self.assertNotIn(PAN, public)
        self.assertNotIn("SIM-001234567", public)
        self.assertNotIn("SYNTHETIC-NOT-ISSUED", public)

    def test_invalid_metadata_environment_and_city_are_refused(self):
        _, _, loc = self.itr1_final()
        self.configure(reg=registration(software_id="SW90002627"), cap=registry())
        self.assertFalse(registration_status()["valid"])
        self.assertIn("SOFTWARE_REGISTRATION", self.evaluation(loc)["blockers"])
        self.configure(reg=registration(software_id="SW123"), cap=registry())
        self.assertEqual(registration_status()["problem"], "INVALID_REGISTRATION")
        self.configure(reg=registration(), cap=registry(environment="PRODUCTION"))
        self.assertIn("REGISTRY_ENVIRONMENT", self.evaluation(loc)["blockers"])
        self.configure(reg=registration(), cap=registry(verified=()))
        blockers = self.evaluation(loc)["blockers"]
        self.assertIn("UTILITY_COMPATIBILITY_VERIFIED", blockers)
        self.assertIn("SCENARIO_EXPORT_ENABLED", blockers)
        self.configure(cap=registry())
        bad_city = self.api.post(loc + "/official/exports", headers=self.ca,
                                 json={"intermediary_city": "Pune 411001", "reason": "Invalid city characters"})
        self.assertEqual(bad_city.status_code, 422)

    def test_release_configuration_change_supersedes_an_export(self):
        self.configure(cap=registry())
        _, _, loc = self.itr1_final()
        self.confirm(loc)
        created = self.export(loc)
        self.configure(reg=registration(software_version="m6a-test2"), cap=registry())
        refused = self.download(loc, created["id"], 409).json()["detail"]
        self.assertFalse(refused["checks"]["release_configuration_unchanged"])
        self.assertFalse(refused["checks"]["regenerates_identically"])
        self.assertNotEqual(self.export(loc)["id"], created["id"])

    def test_export_after_the_planned_filing_date_is_refused(self):
        self.configure(cap=registry())
        _, _, loc = self.itr1_final()
        self.confirm(loc)
        with patch.object(official_export, "today", return_value=date(2026, 7, 11)):
            result = self.evaluation(loc)
            self.assertIn("FILING_WINDOW", result["blockers"])
            self.export(loc, 409)

    def test_unsupported_scenario_in_the_registry_stays_closed(self):
        cap = registry()
        del cap["scenarios"]["ITR4_44ADA"]
        self.configure(cap=cap)
        _, _, loc = self.itr4_final("44ADA")
        self.assertIn("SUPPORTED_SCENARIO", self.evaluation(loc)["blockers"])


class RoundingRepresentationTests(unittest.TestCase):
    @staticmethod
    def result(slab, cess, gross, tds, payable="0.00", refund="0.00", rebate="0.00", income=None, regime="NEW"):
        return {"regime": regime, "income": {"total_taxable_income": income},
                "tax": {"tax_before_rebate": slab, "rebate_87a": rebate, "rebate_marginal_relief_87a": "0.00",
                        "surcharge": "0.00", "health_and_education_cess": cess, "tax_before_credits_and_interest": gross},
                "settlement": {"credits": {"tds": tds, "tcs": "0.00", "advance_tax": "0.00", "self_assessment_tax": "0.00"},
                               "interest_234a": "0.00", "interest_234b": "0.00", "interest_234c": "0.00",
                               "fee_234f": "0.00", "tax_payable": payable, "refund": refund}}

    def test_d1_statutory_and_utility_balances_conflict_and_stay_blocked(self):
        outcome = represent(self.result("72015.00", "2880.60", "74895.60", "74891.00"))
        self.assertEqual(outcome["status"], "ROUNDING_CONFLICT")
        self.assertFalse(outcome["exportable"])
        comparison = outcome["comparison"]
        self.assertEqual(comparison["statutory_section_288b"]["BalTaxPayable"], 0)
        self.assertEqual(comparison["official"]["BalTaxPayable"], 10)
        self.assertEqual(comparison["literal_rule_105_106"]["BalTaxPayable"], 5)
        self.assertEqual(comparison["statutory"]["gross_tax_liability"], "74895.60")

    def test_rounded_fields_are_consistent_when_the_settlement_agrees(self):
        outcome = represent(self.result("72015.00", "2880.60", "74895.60", "70000.00", payable="4900.00"))
        self.assertEqual(outcome["status"], "UTILITY_ROUNDED_CONSISTENT")
        self.assertTrue(outcome["exportable"])
        self.assertEqual(outcome["fields"]["EducationCess"], 2881)
        self.assertEqual(outcome["fields"]["BalTaxPayable"], 4900)
        self.assertEqual(outcome["comparison"]["statutory"]["health_and_education_cess"], "2880.60")

    def test_paise_in_slab_tax_are_not_rounded_without_authority(self):
        outcome = represent(self.result("70588.50", "2823.54", "73412.04", "73412.00"))
        self.assertEqual(outcome["status"], "SLAB_TAX_ROUNDING_UNVERIFIED")
        self.assertIsNone(outcome["fields"])
        self.assertFalse(outcome["exportable"])

    def test_itr4_workbook_layer_rounding_divergence_blocks_a_whole_rupee_result(self):
        # Total income 8,12,350: statute 20,000 + 10% of 12,350 = 21,235. The ITR-4 workbook rounds
        # each 5% layer separately: ROUND(20,617.5) + ROUND(617.5) = 21,236.
        computation = self.result("21235.00", "0.00", "0.00", "0.00", rebate="21235.00", income="812350.00")
        outcome = represent(computation, "ITR-4")
        self.assertEqual(outcome["status"], "UTILITY_SLAB_ROUNDING_DIVERGENCE")
        self.assertFalse(outcome["exportable"])
        self.assertEqual(outcome["comparison"]["utility_slab_tax"], {"statutory": 21235, "itr4_workbook_layers": 21236})
        self.assertEqual(represent(computation, "ITR-1")["status"], "EXACT")
        self.assertEqual(represent(computation | {"regime": "OLD"}, "ITR-4")["status"], "EXACT")

    def test_itr4_layers_agree_with_the_statute_for_round_incomes(self):
        # 12,50,000 under the new regime: both give 20,000 + 40,000 + 7,500 = 67,500.
        outcome = represent(self.result("67500.00", "2000.00", "52000.00", "52000.00", rebate="17500.00",
                                        income="1250000.00"), "ITR-4")
        self.assertEqual(outcome["status"], "EXACT")
        self.assertEqual(outcome["comparison"]["utility_slab_tax"]["itr4_workbook_layers"], 67500)

    def test_whole_rupee_computation_is_exact(self):
        outcome = represent(self.result("52000.00", "2080.00", "54080.00", "54080.00"))
        self.assertEqual(outcome["status"], "EXACT")
        self.assertEqual(outcome["fields"]["GrossTaxLiability"], 54080)


class MetadataTests(unittest.TestCase):
    def test_registration_rejects_borrowed_and_malformed_identifiers(self):
        for software_id in ("SW90002627", "SW90002526", "SW90002425", "SW90002324", "SW1234567", "XX12345678"):
            with self.subTest(software_id=software_id), self.assertRaises(ValueError):
                SoftwareRegistration.model_validate(registration(software_id=software_id))
        self.assertEqual(SoftwareRegistration.model_validate(registration()).digest_policy, "SCHEMA_PLACEHOLDER")

    def test_default_configuration_has_no_registration_and_no_verified_scenario(self):
        with patch.dict(os.environ, {"VELORA_ITD_SOFTWARE_REGISTRATION": "", "VELORA_OFFICIAL_CAPABILITY_REGISTRY": ""}):
            self.assertEqual(registration_status()["problem"], "NOT_CONFIGURED")
            status = registry_status()
            self.assertEqual(status["environment"], "PRODUCTION")
            for entry in status["scenarios"].values():
                self.assertEqual(entry["export"], "DISABLED")
                self.assertEqual(entry["utility_round_trip"]["status"], "NOT_PERFORMED")
                self.assertFalse(utility_verified(entry))


@unittest.skipUnless(schema_available(), "Set VELORA_ITR_SCHEMA_DIR to the pinned AY 2026-27 schemas")
class IndependentFixtureTests(unittest.TestCase):
    """Run the builder on the independent QA fixtures and compare with the independent checker."""

    EXPECTED_BLOCKED = {"NEW-03": "SLAB_TAX_ROUNDING_UNVERIFIED", "NEW-04": "SLAB_TAX_ROUNDING_UNVERIFIED",
                        "ROUND-PARITY-D1": "ROUNDING_CONFLICT", "ROUND-288A-01": "REQUIRED_VALUE_MISSING"}

    def test_complete_documents_pass_the_independent_schema_and_rule_checks(self):
        from m4qa_codex_bridge import build
        from m4qa_support import cases
        from velora import return_mapping
        from velora.official_metadata import creation_info
        from velora_qa.schema_check import check_document
        schemas = {form: json.loads((SCHEMA_DIR / f"{form}.json").read_bytes()) for form in ("ITR-1", "ITR-4")}
        identity = SoftwareRegistration.model_validate(registration())
        captured = {}
        compose = return_mapping.compose

        def capture(**inputs):
            record, projection = compose(**inputs)
            captured.update(projection=projection, declarations=inputs["computation"]["declarations"]["declarations"])
            return record

        complete = 0
        for case in cases():
            if case["form"] != "ITR-1" or case["id"] == "WINDOW-01":
                continue
            with self.subTest(case=case["id"]), patch.object(return_mapping, "compose_draft", side_effect=capture):
                try:
                    record, _ = build(case, details_changes={"aadhaar_applicable": False})
                except ValueError:
                    continue
                if any(item["severity"] == "BLOCKING" for item in record["validation"]["findings"]):
                    continue
                built = official_export.build_official(
                    record=record, projection=captured["projection"], declarations=captured["declarations"],
                    schema=schemas[case["form"]], metadata=creation_info(identity, EXPORT_DAY, "Pune"))
                if case["id"] in self.EXPECTED_BLOCKED:
                    self.assertIn(self.EXPECTED_BLOCKED[case["id"]], {item["id"] for item in built["blockers"]})
                    self.assertFalse(built["complete"])
                    continue
                self.assertTrue(built["complete"], built["blockers"])
                independent = check_document(built["document"], SCHEMA_DIR)
                self.assertEqual(independent["schema_errors"], [])
                self.assertEqual(independent["rule_failures"], 0)
                complete += 1
        self.assertGreaterEqual(complete, 12)


ROOT = Path(__file__).resolve().parents[1]
WORKBOOKS = ("ITR1_AY_26-27_V1.2.xlsm", "ITR4_AY_26-27_V1.2.xlsm")


@unittest.skipUnless(all((SCHEMA_DIR / name).is_file() for name in WORKBOOKS) if str(SCHEMA_DIR) else False,
                     "Place the pinned v1.2 Excel utilities in VELORA_ITR_SCHEMA_DIR")
class StaticUtilityAnalysisTests(unittest.TestCase):
    """The committed static utility evidence must be reproducible from the pinned workbooks."""

    def test_static_analysis_reproduces_the_committed_evidence(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("m6a_static", ROOT / "scripts" / "m6a_static_utility_analysis.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        committed = json.loads((ROOT / "docs" / "benchmarks" / "m6a-utility-static-analysis.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as folder:
            target = Path(folder) / "analysis.json"
            module.main(str(SCHEMA_DIR), str(ROOT / "docs" / "m6a_samples"), str(target))
            regenerated = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(regenerated, committed)
        for form in ("ITR-1", "ITR-4"):
            identity = committed["workbooks"][form]["identity"]
            self.assertEqual(identity["active_values"]["SWCreatedBy"], ["SW90002627"])
            self.assertFalse(identity["import_reads_creation_info"])
        for scenario in committed["scenarios"].values():
            self.assertTrue(scenario["formula_replay"]["all_agree"])

    def test_workbook_slab_rounding_matches_the_production_divergence_check(self):
        import importlib.util
        from velora.official_rounding import itr4_utility_slab_tax
        spec = importlib.util.spec_from_file_location("m6a_static", ROOT / "scripts" / "m6a_static_utility_analysis.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for income in (812_350, 1_212_350, 1_250_000, 1_652_370, 2_412_390, 3_750_000):
            self.assertEqual(module.itr4_formula_slab(income), int(itr4_utility_slab_tax(income)), income)
