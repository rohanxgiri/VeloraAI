import unittest

from test_api import ApiHarness
from velora.synthetic import make_pdf


class ReconciliationTests(ApiHarness, unittest.TestCase):
    def financial(self, path):
        return self.api.get(f"{path}/financial-profile", headers=self.ca).raise_for_status().json()

    def details(self, path):
        return self.api.get(f"{path}/reconciliation", headers=self.ca).raise_for_status().json()

    def evidence(self, path, title, lines, *, year="2026-27", approve=True):
        data = make_pdf([title, f"Assessment Year: {year}", *lines])
        doc = self.upload(path, [("synthetic-financial.pdf", data)])[0]
        if not approve:
            return doc
        url = f"{path}/documents/{doc['id']}/fields"
        detail = self.api.get(f"{path}/documents/{doc['id']}", headers=self.ca).raise_for_status().json()
        fields = detail["processing"]["fields"]
        decisions = [{"field": key, "action": "CONFIRM", "reason": "Checked the printed synthetic source"}
                     for key, value in fields.items() if value["validation_status"] == "VALID"]
        approved_fields = self.api.patch(url, headers=self.ca,
                                        json={"expected_revision": doc["revision"], "decisions": decisions})
        self.assertEqual(approved_fields.status_code, 200, approved_fields.text)
        return self.review(path, approved_fields.json())

    def test_verified_salary_deduplicates_by_tan_and_keeps_equal_distinct_employers(self):
        path = self.path(interest=False, tax_credits=False)
        self.evidence(path, "Form 16", ["TAN: ZZZT00001Z", "Gross Salary: 420000.00"])
        self.evidence(path, "Annual Information Statement", ["TAN: ZZZT00001Z", "Reported Salary: 420000.00"])
        self.evidence(path, "Form 16", ["TAN: ZZZT00002Z", "Gross Salary: 420000.00"])
        profile = self.financial(path)
        self.assertEqual(profile["totals"]["salary_income"]["value"], "840000.00")
        self.assertEqual(len(profile["totals"]["salary_income"]["provenance"]), 3)
        self.assertEqual(profile["reconciliation_status"], "RECONCILED")
        self.assertFalse(profile["tax_computation_ready"])
        report = self.details(path)
        self.assertEqual(len(report["facts"]["items"]), 2)
        self.assertTrue(any(row["code"] == "DUPLICATE_REPORTING" for row in report["conflicts"]["items"]))
        before = profile["snapshot_version"]
        self.assertEqual(self.api.post(f"{path}/reconciliation/run", headers=self.ca).json()["snapshot_version"], before)
        self.assertEqual(self.api.get(f"{path}/reconciliation", headers=self.client).status_code, 403)
        self.assertEqual(self.api.get(f"{path}/financial-profile", headers=self.other_ca).status_code, 404)

    def test_distinct_equal_tds_events_and_tax_payments_do_not_double_count(self):
        path = self.path(salary=False, interest=False)
        deductor = ["TAN: ZZZT00013Z", "Reporting Period: Q2", "TDS: 100.00"]
        self.evidence(path, "Form 16A", [*deductor, "TDS Entry Reference: DEMO-A1"])
        self.evidence(path, "Form 16A", [*deductor, "TDS Entry Reference: DEMO-B1"])
        self.evidence(path, "Form 26AS", [*deductor, "TDS Entry Reference: DEMO-A1"])
        self.evidence(path, "Form 26AS", ["Advance Tax Paid: 325.15", "Payment Date: 2025-09-15",
                                          "Challan Identification Number: DEMO-CIN-21"])
        self.evidence(path, "Form 26AS", ["Total Tax Credits: 525.15"])
        profile = self.financial(path)
        self.assertEqual(profile["totals"]["tax_credits"]["value"], "525.15")
        self.assertEqual(len(profile["totals"]["tax_credits"]["provenance"]), 4)
        self.evidence(path, "Form 16", ["TAN: ZZZT00013Z", "TDS: 200.00"])
        profile = self.financial(path)
        self.assertIsNone(profile["totals"]["tax_credits"]["value"])
        self.assertTrue(any(row["code"] == "AMBIGUOUS_REPORTING_SOURCE" for row in profile["unresolved_conflicts"]))

    def test_conflicting_ais_value_resolves_and_reopens_after_source_change(self):
        path = self.path(interest=False, tax_credits=False)
        salary = self.evidence(path, "Form 16", ["TAN: ZZZT00001Z", "Gross Salary: 1000"])
        self.evidence(path, "Annual Information Statement", ["TAN: ZZZT00001Z", "Reported Salary: 1000",
                                                             "Modified Salary: 1200", "AIS Feedback: Synthetic dispute"])
        report = self.details(path)
        self.assertIsNone(report["profile"]["totals"]["salary_income"]["value"])
        conflict = next(row for row in report["conflicts"]["items"] if row["code"] == "AMOUNT_MISMATCH")
        observation = next(row for row in report["observations"]["items"] if row["field"] == "gross_salary")
        self.assertEqual(observation["evidence"][0]["page"], 1)
        self.assertEqual(len(conflict["observation_ids"]), 3)
        before = next(note for note in self.notifications(path, self.ca) if note["key"] == conflict["key"])
        action = {"expected_version": report["profile"]["snapshot_version"], "action": "SELECT_OBSERVATION",
                  "observation_id": observation["id"], "reason": "Selected the reviewed employer certificate"}
        route = f"{path}/reconciliation/{conflict['id']}/resolve"
        self.assertEqual(self.api.post(route, json=action, headers=self.client).status_code, 403)
        resolved = self.api.post(route, json=action, headers=self.ca)
        self.assertEqual(resolved.status_code, 200, resolved.text)
        self.assertEqual(resolved.json()["totals"]["salary_income"]["value"], "1000.00")
        self.assertEqual({item["role"] for item in resolved.json()["totals"]["salary_income"]["provenance"]},
                         {"CA_SELECTED_SOURCE", "COMPETING_SOURCE"})
        historical = self.api.get(f"{path}/reconciliation", params={"version": action["expected_version"]},
                                  headers=self.ca).raise_for_status().json()
        self.assertIn(observation["id"], {item["id"] for item in historical["observations"]["items"]})
        self.assertEqual(self.api.post(route, json=action, headers=self.ca).status_code, 409)
        fixed = self.api.patch(f"{path}/documents/{salary['id']}/fields", headers=self.ca, json={
            "expected_revision": salary["revision"], "decisions": [
                {"field": "gross_salary", "action": "CORRECT", "value": "1300", "reason": "Updated synthetic value"},
            ],
        }).raise_for_status().json()
        self.assertIsNone(self.financial(path)["totals"]["salary_income"]["value"])
        self.review(path, fixed)
        report = self.details(path)
        reopened = next(row for row in report["conflicts"]["items"] if row["code"] == "AMOUNT_MISMATCH")
        self.assertEqual(reopened["key"], conflict["key"])
        self.assertEqual(reopened["status"], "OPEN")
        self.assertEqual(report["resolutions"]["items"][0]["value"], "1000.00")
        note = next(note for note in self.notifications(path, self.ca) if note["key"] == conflict["key"])
        self.assertEqual(note["id"], before["id"])
        self.assertEqual(note["status"], "OPEN")
        resolved = self.api.post(f"{path}/reconciliation/{reopened['id']}/resolve", headers=self.ca,
                     json={"expected_version": report["profile"]["snapshot_version"],
                           "action": "CORRECT_AMOUNT", "amount": "1250.10",
                           "observation_id": reopened["observation_ids"][0],
                           "reason": "Recorded separately checked synthetic adjustment"})
        self.assertEqual(resolved.status_code, 200, resolved.text)
        self.assertEqual(resolved.json()["totals"]["salary_income"]["value"], "1250.10")

    def test_period_identity_missing_and_zero(self):
        path = self.path(taxpayer_pan="ZZZPZ1234Z", salary=False, tax_credits=False)
        self.assertIsNone(self.financial(path)["totals"]["bank_interest"]["value"])
        bank = ["Bank Name: Fictional Bank", "Account Reference: DEMO-19"]
        self.evidence(path, "Interest Certificate", [*bank, "PAN: ZZZPZ1234Z", "Interest Income: 0.00"])
        self.assertEqual(self.financial(path)["totals"]["bank_interest"]["value"], "0.00")
        self.evidence(path, "Interest Certificate", [*bank, "PAN: ZZZPZ4321Z", "Interest Income: 22"])
        self.evidence(path, "Interest Certificate", [*bank, "PAN: ZZZPZ1234Z", "Interest Income: 44"],
                      year="2025-26", approve=False)
        result = self.financial(path)
        self.assertIsNone(result["totals"]["bank_interest"]["value"])
        self.assertTrue({"TAXPAYER_IDENTITY_MISMATCH", "INCORRECT_FINANCIAL_YEAR"}
                        <= {item["code"] for item in result["unresolved_conflicts"]})

    def test_bank_movements_and_missing_credits_do_not_create_facts(self):
        path = self.path(salary=False)
        self.evidence(path, "Bank Statement", ["Bank Name: Fictional Bank", "Account Reference: DEMO-19",
                                               "Closing Balance: 900.00", "Total Credits: 900.00"])
        profile = self.financial(path)
        self.assertIsNone(profile["totals"]["bank_interest"]["value"])
        self.assertIsNone(profile["totals"]["tax_credits"]["value"])
        self.assertTrue(any(row["category"] == "tax_credits" and row["code"] == "MISSING_SUPPORTING_EVIDENCE"
                            for row in profile["unresolved_conflicts"]))

    def test_verified_turnover_and_professional_receipts_stay_distinct(self):
        path = self.path(target_form="ITR-4", salary=False, interest=False, tax_credits=False, business=True,
                         presumptive_eligible=True)
        self.evidence(path, "Professional Turnover Summary", ["Business Reference: DEMO-FIRM",
                                                              "Gross Turnover: 1500.50", "Gross Professional Receipts: 2000"])
        profile = self.financial(path)
        self.assertEqual(profile["totals"]["business_turnover"]["value"], "1500.50")
        self.assertEqual(profile["totals"]["professional_receipts"]["value"], "2000.00")
        self.assertFalse(profile["tax_computation_ready"])
