from decimal import Decimal as D
import unittest

from test_api import ApiHarness
from velora.synthetic import make_pdf
from velora.tax_payments import settlements
from velora.tax_presumptive import business_regime_option, presumptive_income
from velora.tax_rules import income_breakdown, ordinary_tax, round10


def declarations(**changes):
    return {
        "taxpayer_type": "INDIVIDUAL", "residence": "ROR", "age": "UNDER_60", "salary": True, "interest": False,
        "ordinary_salary_pension_only": True, "business": "NONE", "house_properties": 0, "capital_gains": "NONE",
        "agricultural_income": "0", "foreign_income_assets_or_signing_authority": False,
        "carried_or_carryforward_loss": False, "company_director": False, "unlisted_equity": False,
        "section_194n": False, "deferred_esop": False, "special_rate_or_prohibited_income": False,
        "other_form_exclusion": False, "other_ordinary_income": False, "additional_exemptions_or_deductions": False,
        "deductions": [], "regime": "NEW", "old_regime_option": "AVAILABLE", "filing_due_date": "2026-07-31",
        "filing_date": "2026-07-10", "required_to_file": True,
        "credit_status": dict.fromkeys(("tds", "tcs", "advance_tax", "self_assessment_tax"), "NONE"),
        "ordinary_interest_rules_apply": True,
    } | changes


def receipt(amount, mode, received_on="2026-02-27"):
    return {"amount": str(amount), "mode": mode, "received_on": received_on}


def business_inputs(buckets, profit, **changes):
    return {"business_kind": "ELIGIBLE_BUSINESS", "history_44ad_reviewed": True,
            "claims_44ad_excluded_deduction": False, "declared_profit": str(profit),
            "receipt_buckets": buckets, "sources": [{"document_id": "test", "revision": 1}]} | changes


class TaxArithmeticTests(unittest.TestCase):
    def test_finance_act_thresholds(self):
        expected = {400000: 0, 800000: 20000, 1200000: 60000, 1600000: 120000, 2000000: 200000,
                    2400000: 300000, 2500000: 330000, 5000000: 1080000}
        for income, value in expected.items():
            with self.subTest(income=income):
                result, _ = ordinary_tax(D(income), "NEW", "UNDER_60")
                self.assertEqual(D(result["tax_before_rebate"]), value)
        self.assertEqual(ordinary_tax(D(1200000), "NEW", "UNDER_60")[1], 0)
        detail, final = ordinary_tax(D(1210000), "NEW", "UNDER_60")
        self.assertEqual(detail["rebate_marginal_relief_87a"], "51500.00")
        self.assertEqual(final, 10400)
        self.assertEqual(ordinary_tax(D(1270580), "NEW", "UNDER_60")[0]["rebate_marginal_relief_87a"], "7.00")
        self.assertEqual(ordinary_tax(D(1270590), "NEW", "UNDER_60")[0]["rebate_marginal_relief_87a"], "0.00")
        for age in ("UNDER_60", "60_TO_79", "80_PLUS"):
            self.assertEqual(ordinary_tax(D(500000), "OLD", age)[1], 0)
        self.assertEqual(ordinary_tax(D(500010), "OLD", "UNDER_60")[1], D("13002.08"))
        self.assertEqual(round10(D("1234.99")), 1230)
        self.assertEqual(round10(D("1235.01")), 1240)

    def test_deductions_and_salary_cap(self):
        claim = {"section": "80C", "eligible_amount": "180000", "sources": []}
        old, _, old_total, _ = income_breakdown(D(700000), D(0), D(0), [claim], "UNDER_60", "OLD")
        new, _, new_total, _ = income_breakdown(D(700000), D(0), D(0), [claim], "UNDER_60", "NEW")
        self.assertEqual((old["standard_deduction_16ia"], old_total), ("50000.00", D(500000)))
        self.assertEqual((new["standard_deduction_16ia"], new_total), ("75000.00", D(625000)))
        self.assertEqual(income_breakdown(D(20000), D(0), D(0), [], "UNDER_60", "NEW")[2], 0)
        interest = {"section": "80TTB", "eligible_amount": "70000", "sources": []}
        self.assertEqual(income_breakdown(D(0), D(70000), D(0), [interest], "80_PLUS", "OLD")[2], 20000)
        self.assertEqual(income_breakdown(D(0), D(70000), D(0), [interest], "UNDER_60", "OLD")[3], ["80TTB"])

    def test_interest_fee_and_incomplete_credit_inputs(self):
        d = declarations(filing_date="2026-09-01")
        credits = {"tds": D(10000), "tcs": D(2000), "advance_tax": D(0), "self_assessment_tax": D(0)}
        values, reasons = settlements(D(52000), D(950000), D(950000), "UNDER_60", "NEW", d, credits, {}, presumptive=False)
        self.assertEqual(reasons, [])
        self.assertEqual((values["interest_234a"], values["interest_234b"], values["interest_234c"],
                          values["fee_234f"], values["tax_payable"]),
                         ("800.00", "2400.00", "2020.00", "5000.00", "50220.00"))
        senior, _ = settlements(D(52000), D(950000), D(950000), "60_TO_79", "NEW", d, credits, {}, presumptive=False)
        self.assertEqual((senior["interest_234b"], senior["interest_234c"]), ("0.00", "0.00"))
        unknown = credits | {"tds": None}
        partial, reasons = settlements(D(52000), D(950000), D(950000), "UNDER_60", "NEW", d, unknown, {}, presumptive=False)
        self.assertIsNone(partial["tax_payable"])
        self.assertIn("WITHHOLDING_CREDITS_UNKNOWN", reasons)
        duplicate = {"advance_tax": [
            {"payment_date": "2026-03-12", "amount": "400", "event_reference": "same-challan"},
            {"payment_date": "2026-03-13", "amount": "400", "event_reference": "same-challan"},
        ]}
        partial, reasons = settlements(D(52000), D(950000), D(950000), "UNDER_60", "NEW", d,
                                       credits | {"advance_tax": D(800)}, duplicate, presumptive=False)
        self.assertIn("ADVANCE_TAX_EVIDENCE", reasons)
        self.assertIsNone(partial["tax_payable"])

    def test_44ad_cash_threshold_and_digital_cutoff(self):
        buckets = [receipt(1500000, "NON_ACCOUNT_PAYEE_CHEQUE_DRAFT"), receipt(28000000, "RULE_6ABBA"),
                   receipt(100000, "ECS", "2026-08-30"), receipt(200000, "ECS", "2026-08-31"),
                   receipt(200000, "OUTSTANDING", None)]
        d = declarations(filing_due_date="2026-08-31", presumptive=business_inputs(buckets, 2000000))
        value, issues = presumptive_income("44AD", d, D(30000000), None)
        self.assertEqual(issues, [])
        self.assertEqual(value["receipt_limit"], "30000000.00")
        self.assertEqual(value["qualifying_6_percent_base"], "28100000.00")
        self.assertEqual(D(value["minimum_presumptive_income"]), 1838000)
        buckets[0]["amount"] = "1500001"
        buckets[1]["amount"] = "27999999"
        self.assertIn("PRESUMPTIVE_RECEIPT_LIMIT",
                      {x["key"] for x in presumptive_income("44AD", d, D(30000000), None)[1]})
        d["presumptive"].update(disqualifying_44ad_break_ay_start=2021)
        self.assertIn("44AD_LOCKOUT", {x["key"] for x in presumptive_income("44AD", d, D(30000000), None)[1]})

    def test_44ada_limits_minimum_and_profession(self):
        buckets = [receipt(375000, "CASH"), receipt(7125000, "RULE_6ABBA")]
        d = declarations(presumptive=business_inputs(buckets, 3750000, business_kind="SPECIFIED_PROFESSION",
                                                     profession="ACCOUNTANCY"))
        value, issues = presumptive_income("44ADA", d, None, D(7500000))
        self.assertEqual(issues, [])
        self.assertEqual(D(value["minimum_presumptive_income"]), 3750000)
        d["presumptive"]["declared_profit"] = "3749999.99"
        self.assertEqual(presumptive_income("44ADA", d, None, D(7500000))[1][0]["key"], "PROFIT_BELOW_MINIMUM")
        self.assertEqual(presumptive_income("44ADA", d, None, D(7499999))[1][0]["key"], "RECEIPTS_DONT_RECONCILE")
        d["presumptive"]["profession"] = "OTHER"
        self.assertEqual(presumptive_income("44ADA", d, None, D(7500000))[1][0]["category"], "UNSUPPORTED")

    def test_10iea_regime_and_presumptive_advance_tax(self):
        election = {"prior_state": "DEFAULT_NEW", "action": "OPT_OUT_OF_NEW", "filed_on": "2026-08-31"}
        d = declarations(filing_due_date="2026-08-31", filing_date="2026-08-31", business_election=election)
        self.assertEqual(business_regime_option("OLD", d), "AVAILABLE")
        self.assertEqual(business_regime_option("NEW", d), "UNAVAILABLE")
        self.assertEqual(business_regime_option("OLD", d | {"business_election": election | {
            "filed_on": "2026-09-01"}}), "UNCONFIRMED")
        credit = {"tds": D(0), "tcs": D(0), "advance_tax": D(40000), "self_assessment_tax": D(0)}
        records = {"advance_tax": [{"payment_date": "2026-03-16", "amount": "40000"}]}
        values, reasons = settlements(D(40000), D(1600000), D(1600000), "60_TO_79", "NEW", d, credit,
                                      records, presumptive=True)
        self.assertEqual(reasons, [])
        self.assertEqual((values["interest_234b"], values["interest_234c"], values["tax_payable"]),
                         ("0.00", "400.00", "400.00"))


class TaxApiTests(ApiHarness, unittest.TestCase):
    def evidence(self, path, title, lines):
        pdf = make_pdf([title, "Assessment Year: 2026-27", *lines])
        doc = self.upload(path, [("synthetic-tax.pdf", pdf)])[0]
        url = f"{path}/documents/{doc['id']}"
        fields = self.api.get(url, headers=self.ca).raise_for_status().json()["processing"]["fields"]
        verified = self.api.patch(url + "/fields", headers=self.ca, json={
            "expected_revision": doc["revision"], "decisions": [
                {"field": key, "action": "CONFIRM", "reason": "Checked synthetic printed evidence"}
                for key, item in fields.items() if item["validation_status"] == "VALID"]})
        self.assertEqual(verified.status_code, 200, verified.text)
        return self.review(path, verified.json())

    def put(self, path, d, current=0, sources=(), status=200):
        response = self.api.put(f"{path}/tax/declarations", headers=self.ca, json={
            "expected_version": current, "declarations": d, "basis": "CA confirmed the synthetic taxpayer interview.",
            "sources": list(sources),
        })
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def compute(self, path):
        response = self.api.post(f"{path}/tax/computations", headers=self.ca)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_eligibility_missing_and_legal_but_unsupported(self):
        path = self.path(salary=False, interest=False, tax_credits=False)
        activated = self.api.post(f"{path}/tax/eligibility", headers=self.ca).raise_for_status().json()
        self.assertEqual(activated["candidate_forms"][0]["status"], "INSUFFICIENT_INFORMATION")
        self.assertEqual(self.checklist(path)["tax_information"], "NOT_APPLICABLE")
        self.assertTrue(any(n["code"] == "TAX_CA_ACTION" for n in self.notifications(path, self.ca)))
        d = declarations(salary=False, house_properties=2, form_total_income_excluding_112a="310000")
        result = self.put(path, d)
        self.assertEqual(result["candidate_forms"][0]["status"], "OUTSIDE_PROTOTYPE")
        self.assertFalse(result["readiness"]["tax_computation_ready"])
        result = self.put(path, d | {"house_properties": 3}, 1)
        self.assertEqual(result["candidate_forms"][0]["status"], "STATUTORILY_INELIGIBLE")
        result = self.put(path, d | {"house_properties": 0, "unlisted_equity": True}, 2)
        self.assertEqual(result["candidate_forms"][0]["status"], "STATUTORILY_INELIGIBLE")

    def test_approval_history_and_correction(self):
        path = self.path(interest=False, tax_credits=False)
        doc = self.evidence(path, "Form 16", ["TAN: ZZZT00001Z", "Gross Salary: 1285000.00"])
        source = {"document_id": doc["id"], "revision": doc["revision"], "page": 1}
        data = self.put(path, declarations(), sources=[source])
        self.assertEqual(data["readiness"]["stage"], "COMPUTATION_READY")
        regimes = self.api.get(path + "/tax/regimes", headers=self.ca).raise_for_status().json()
        self.assertEqual(regimes["elected_regime"], "NEW")
        self.assertEqual(regimes["comparisons"]["OLD"]["computation"]["income"]["standard_deduction_16ia"], "50000.00")
        value = self.compute(path)
        self.assertEqual(self.compute(path)["id"], value["id"])
        self.assertEqual(value["result"]["tax"]["tax_before_credits_and_interest"], "10400.00")
        self.assertEqual(value["result"]["settlement"]["tax_payable"], "11340.00")
        detail = f"{path}/tax/computations/{value['id']}"
        review = {"decision": "APPROVE", "reason": "Checked evidence and deterministic workings."}
        self.assertEqual(self.api.post(detail + "/review", headers=self.client, json=review).status_code, 403)
        self.assertEqual(self.api.get(detail, headers=self.other_ca).status_code, 404)
        self.assertEqual(self.api.get(path + "/tax/eligibility", headers=self.other_client).status_code, 404)
        approved = self.api.post(detail + "/review", headers=self.ca, json=review).raise_for_status().json()
        self.assertEqual(approved["status"], "APPROVED")
        self.assertIsNotNone(approved["ca_review"]["reviewed_at"])
        assistant = f"{path}/assistant/query"
        question = {"question": "How was the taxable income calculated?"}
        answer = self.api.post(assistant, headers=self.client, json=question).raise_for_status().json()
        self.assertEqual(answer["method"], "CASE_TAX_SQL")
        self.assertIn("1210000.00", answer["answer"])
        self.assertEqual(answer["citations"][0]["computation_id"], value["id"])
        self.assertEqual(answer["citations"][1]["assessment_year"], "2026-27")
        self.assertEqual(self.api.post(assistant, headers=self.other_client, json=question).status_code, 404)
        change = self.api.patch(f"{path}/documents/{doc['id']}/fields", headers=self.ca, json={
            "expected_revision": doc["revision"], "decisions": [{"field": "gross_salary", "action": "CORRECT",
                "value": "1275000.00", "reason": "Synthetic employer correction."}]})
        self.assertEqual(change.status_code, 200, change.text)
        stale = self.api.get(detail, headers=self.ca).raise_for_status().json()
        self.assertEqual((stale["status"], stale["ca_review"]["decision"]), ("STALE", "APPROVE"))
        self.assertEqual(self.api.post(assistant, headers=self.client, json=question).json()["status"],
                         "INSUFFICIENT_EVIDENCE")
        self.assertEqual(self.api.post(detail + "/review", headers=self.ca, json=review).status_code, 409)
        self.assertEqual(self.put(path, declarations(), 1, sources=[source], status=409)["detail"],
                         "Declaration sources must be current, CA-verified pages in this case.")
        fixed = self.review(path, change.json())
        self.put(path, declarations(), 1, sources=[source | {"revision": fixed["revision"]}])
        self.assertEqual(self.compute(path)["result"]["settlement"]["tax_payable"], "0.00")
        self.assertEqual(len(self.api.get(path + "/tax/computations", headers=self.ca).json()["items"]), 2)

    def test_unknown_credits_stay_partial_and_verified_tcs_is_used_once(self):
        path = self.path(interest=False)
        self.evidence(path, "Form 16", ["TAN: ZZZT00002Z", "Gross Salary: 1285000.00", "TDS: 20000"])
        tcs = ["TAN: ZZZT00003Z", "TCS Amount: 1500", "Transaction Reference: SYN-COLLECT-01"]
        self.evidence(path, "Form 26AS", tcs)
        self.evidence(path, "Form 26AS", tcs + ["Synthetic second copy."])
        d = declarations()
        d["credit_status"].update(tds="RECONCILED", tcs="RECONCILED")
        d["credit_status"].pop("self_assessment_tax")
        self.put(path, d)
        partial = self.compute(path)
        self.assertEqual(partial["status"], "PARTIAL_PREVIEW")
        self.assertIsNone(partial["result"]["settlement"]["refund"])
        self.assertEqual(partial["result"]["settlement"]["credits"]["tcs"], "1500.00")
        review = {"decision": "APPROVE", "reason": "This partial amount must be blocked."}
        self.assertEqual(self.api.post(f"{path}/tax/computations/{partial['id']}/review",
                                       headers=self.ca, json=review).status_code, 409)
        d["credit_status"]["self_assessment_tax"] = "NONE"
        self.put(path, d, 1)
        self.assertEqual(self.compute(path)["result"]["settlement"]["refund"], "11100.00")

    def test_itr4_requires_classified_receipts_and_explicit_business_election(self):
        path = self.path(target_form="ITR-4", salary=False, interest=False, tax_credits=False,
                         business=True, presumptive_eligible=True)
        doc = self.evidence(path, "Business Turnover Summary", ["Business Reference: SYN-SHOP", "Gross Turnover: 20000000"])
        ref = {"document_id": doc["id"], "revision": doc["revision"], "page": 1}
        d = declarations(salary=False, business="44AD", filing_due_date="2026-08-31")
        absent = self.put(path, d)
        self.assertFalse(absent["readiness"]["tax_computation_ready"])
        inputs = business_inputs([receipt(800000, "CASH"), receipt(19200000, "ECS")], 1250000, sources=[ref])
        d["presumptive"] = inputs
        unresolved = self.put(path, d, 1)
        self.assertIn("REGIME_ELECTION", {x["key"] for x in unresolved["readiness"]["issues"]})
        d["business_election"] = {"prior_state": "DEFAULT_NEW", "action": "NONE"}
        ready = self.put(path, d, 2)
        self.assertEqual(ready["candidate_forms"][1]["status"], "STATUTORILY_ELIGIBLE")
        result = self.compute(path)["result"]
        self.assertEqual(result["presumptive"]["declared_presumptive_income"], "1250000.00")
        self.assertEqual(D(result["presumptive"]["minimum_presumptive_income"]), 1216000)
        self.assertEqual(result["income"]["gross_total_income"], "1250000.00")
        self.assertEqual(result["settlement"]["interest_234c"], "520.00")
        explanation = self.api.post(path + "/assistant/query", headers=self.ca,
                                    json={"question": "How was presumptive income determined?"}).raise_for_status().json()
        self.assertIn("1216000", explanation["answer"])
        self.assertEqual(explanation["citations"][1]["rule_id"], "S44AD")

    def test_itr4_professional_receipts_claim_and_unsupported_entities(self):
        path = self.path(target_form="ITR-4", salary=False, interest=False, tax_credits=False,
                         business=True, presumptive_eligible=True)
        doc = self.evidence(path, "Professional Turnover Summary",
                            ["Business Reference: SYN-LEGAL", "Gross Professional Receipts: 1000000"])
        ref = {"document_id": doc["id"], "revision": doc["revision"]}
        inputs = business_inputs([receipt(1000000, "ECS")], 500000, business_kind="SPECIFIED_PROFESSION",
                                 profession="LEGAL", sources=[ref])
        d = declarations(salary=False, business="44ADA", presumptive=inputs, filing_due_date="2026-08-31",
                         business_election={"prior_state": "DEFAULT_NEW", "action": "NONE"})
        self.put(path, d)
        self.assertEqual(self.compute(path)["result"]["income"]["gross_total_income"], "500000.00")
        firm = self.put(path, d | {"taxpayer_type": "RESIDENT_NON_LLP_FIRM",
                                 "form_total_income_excluding_112a": "500000"}, 1)
        self.assertEqual(firm["candidate_forms"][1]["status"], "OUTSIDE_PROTOTYPE")
        huf = self.put(path, d | {"taxpayer_type": "HUF"}, 2)
        self.assertEqual(huf["candidate_forms"][1]["status"], "STATUTORILY_INELIGIBLE")
