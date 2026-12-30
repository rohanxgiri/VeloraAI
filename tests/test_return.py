import json
import os
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pdfplumber
import test_tax
from test_api import ApiHarness
from velora.return_fixtures import PAN, TAN, business_pdf, return_details, salary_pdf
from velora.return_schema import check_projection, load_schema, schema_node
from velora.synthetic import make_pdf


class ReturnHarness(ApiHarness):
    def signed_document(self, path, pdf, name="return-evidence.pdf"):
        doc = self.upload(path, [(name, pdf)])[0]
        url = f"{path}/documents/{doc['id']}"
        fields = self.api.get(url, headers=self.ca).raise_for_status().json()["processing"]["fields"]
        verified = self.api.patch(url + "/fields", headers=self.ca, json={
            "expected_revision": doc["revision"], "decisions": [
                {"field": key, "action": "CONFIRM", "reason": "Verified the synthetic printed evidence"}
                for key, value in fields.items() if value["validation_status"] == "VALID"]}).raise_for_status().json()
        return self.review(path, verified)

    def approve_tax(self, path, d):
        saved = self.api.put(path + "/tax/declarations", headers=self.ca, json={
            "expected_version": 0, "basis": "CA confirmed the synthetic source evidence", "declarations": d,
        })
        self.assertEqual(saved.status_code, 200, saved.text)
        calc = self.api.post(path + "/tax/computations", headers=self.ca).raise_for_status().json()
        verified = self.api.post(f"{path}/tax/computations/{calc['id']}/review", headers=self.ca,
                                 json={"decision": "APPROVE", "reason": "Reviewed the synthetic workings"}).raise_for_status()
        self.assertEqual(verified.json()["status"], "APPROVED")
        return verified.json()

    def itr1(self, *, approved=True, credits=False):
        path = self.path(interest=False, tax_credits=credits, taxpayer_pan=PAN)
        doc = self.signed_document(path, salary_pdf(tds="20000" if credits else None))
        if credits:
            self.signed_document(path, make_pdf(["Form 26AS", "Assessment Year: 2026-27", f"PAN: {PAN}",
                                                 f"TAN: {TAN}", "Reporting Period: ANNUAL", "TDS: 20000"]))
        d = test_tax.declarations()
        if credits:
            d["credit_status"]["tds"] = "RECONCILED"
        approved_calc = self.approve_tax(path, d) if approved else None
        return path, doc, approved_calc

    def itr4(self, scheme="44AD"):
        path = self.path(interest=False, salary=False, tax_credits=False, business=True,
                         target_form="ITR-4", taxpayer_pan=PAN)
        doc = self.signed_document(path, business_pdf(scheme == "44ADA"))
        source = self.source(doc)
        if scheme == "44AD":
            buckets = [test_tax.receipt(800000, "CASH"), test_tax.receipt(19200000, "ECS")]
            inputs = test_tax.business_inputs(buckets, 1250000, sources=[source])
        else:
            buckets = [test_tax.receipt(375000, "CASH"), test_tax.receipt(7125000, "ECS")]
            inputs = test_tax.business_inputs(buckets, 3750000, sources=[source], business_kind="SPECIFIED_PROFESSION",
                                              profession="ACCOUNTANCY")
        calc = self.approve_tax(path, test_tax.declarations(
            salary=False, business=scheme, filing_due_date="2026-08-31", presumptive=inputs,
            business_election={"prior_state": "DEFAULT_NEW", "action": "NONE"}))
        return path, doc, calc

    @staticmethod
    def source(doc):
        return {"document_id": doc["id"], "revision": doc["revision"], "page": 1}

    def record(self, path, d, expected=0, sources=()):
        res = self.api.put(path + "/return/declarations", headers=self.ca, json={
            "expected_version": expected, "details": d, "basis": "CA checked the fictional return declaration",
            "sources": list(sources),
        })
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def draft(self, path):
        response = self.api.post(path + "/return/drafts", headers=self.ca)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()


class ReturnMappingTests(ReturnHarness, unittest.TestCase):
    def test_itr1_generation_requires_approval_and_preserves_known_zero(self):
        path, doc, _ = self.itr1(approved=False)
        self.assertEqual(self.api.post(path + "/return/drafts", headers=self.ca).status_code, 409)
        calc = self.approve_tax(path, test_tax.declarations())
        blocked = self.draft(path)
        self.assertEqual(blocked["status"], "BLOCKED")
        self.assertEqual(blocked["fields"]["date_of_birth"]["state"], "MISSING")
        self.assertEqual(blocked["fields"]["credit_tds"]["state"], "ZERO")
        self.assertEqual(blocked["fields"]["bank_interest"]["state"], "NOT_APPLICABLE")
        self.assertIn("return_declaration_missing", {item["id"] for item in blocked["validation"]["findings"]})
        self.record(path, return_details(), sources=[self.source(doc)])
        draft = self.draft(path)
        self.assertEqual(draft, self.draft(path))
        self.assertEqual(draft["status"], "AWAITING_CA_REVIEW")
        self.assertEqual(draft["versions"]["computation_id"], calc["id"])
        self.assertEqual(draft["fields"]["total_tax_credits"]["value"], "0.00")
        detail = self.api.get(f"{path}/return/drafts/{draft['id']}/fields/gross_salary", headers=self.ca).json()
        self.assertEqual(detail["value"], "1275000.00")
        self.assertEqual(detail["evidence"]["salary_income"][0]["document_id"], doc["id"])
        earlier = self.api.get(f"{path}/return/drafts/{blocked['id']}", headers=self.ca).json()
        self.assertTrue(earlier["stale"])
        self.assertEqual(self.api.get(path + "/return/drafts", headers=self.other_ca).status_code, 404)
        self.assertEqual(self.api.get(path + "/return/declarations", headers=self.client).status_code, 403)

    def test_itr4_business_values_match_approved_tax_computation(self):
        path, doc, _ = self.itr4()
        self.record(path, return_details("44AD"), sources=[self.source(doc)])
        draft = self.draft(path)
        self.assertEqual(draft["status"], "AWAITING_CA_REVIEW", draft["validation"])
        self.assertEqual(draft["fields"]["business_receipts"]["value"], "20000000.00")
        self.assertEqual(draft["fields"]["presumptive_income"]["value"], "1250000.00")
        self.assertEqual(draft["fields"]["gross_tax_liability"]["value"], "52000.00")
        self.assertEqual(draft["fields"]["gross_salary"]["state"], "NOT_APPLICABLE")

    def test_itr4_profession_receipts_and_cash_disclosure(self):
        path, doc, _ = self.itr4("44ADA")
        self.record(path, return_details("44ADA"), sources=[self.source(doc)])
        draft = self.draft(path)
        self.assertEqual(draft["status"], "AWAITING_CA_REVIEW", draft["validation"])
        self.assertEqual(draft["fields"]["business_receipts"]["value"], "7500000.00")
        self.assertEqual(draft["fields"]["business_fy_cash"]["value"], "375000.00")
        self.assertEqual(draft["fields"]["presumptive_income"]["value"], "3750000.00")

    def test_inconsistent_salary_identity_and_unsupported_declaration_block(self):
        path, doc, _ = self.itr1()
        details = return_details(salary="1274999") | {"pan": "ZZZPZ9999Z", "representative_filing": True}
        self.record(path, details, sources=[self.source(doc)])
        result = self.draft(path)
        self.assertEqual(result["status"], "BLOCKED")
        failures = {item["id"] for item in result["validation"]["findings"] if item["severity"] == "BLOCKING"}
        self.assertTrue({"salary_split_mismatch", "pan_mismatch", "unsupported_representative_filing"} <= failures)
        self.assertFalse(result["approval_allowed"])
        self.assertFalse(result["export_capabilities"]["official_itr_json"])

    def test_credit_schedule_uses_reconciled_identity_and_needs_disclosure(self):
        path, doc, _ = self.itr1(credits=True)
        d = return_details()
        self.record(path, d, sources=[self.source(doc)])
        missing = self.draft(path)
        self.assertEqual(missing["status"], "BLOCKED")
        event = self.api.get(path + "/return/credit-events", headers=self.ca).raise_for_status().json()["items"][0]
        self.assertEqual(event["amount"], "20000.00")
        self.assertEqual(event["identity"]["reporting_entity"], TAN)
        d["credits"] = [{"group_id": event["id"], "schedule": "SALARY_TDS", "name": "Synthetic Employer",
                         "income_offered": "1200000"}]
        self.record(path, d, expected=1, sources=[self.source(doc)])
        mapped = self.draft(path)
        self.assertEqual(mapped["status"], "AWAITING_CA_REVIEW", mapped["validation"])
        self.assertEqual(mapped["credit_schedule"][0]["amount"], "20000.00")
        self.assertEqual(mapped["credit_schedule"][0]["disclosure"]["group_id"], event["id"])
        self.assertTrue(any(path.endswith("/TotalTDSSal") for path in mapped["credit_schedule"][0]["official_paths"]))

    def test_allowed_section_80c_requires_an_evidenced_instrument_schedule(self):
        case, doc, _ = self.itr1(approved=False)
        source = self.source(doc)
        self.approve_tax(case, test_tax.declarations(regime="OLD", deductions=[
            {"section": "80C", "eligible_amount": "10000", "sources": [source]},
        ]))
        details = return_details()
        self.record(case, details, sources=[source])
        incomplete = self.draft(case)
        self.assertIn("section_80c_schedule_total", {item["id"] for item in incomplete["validation"]["findings"]})
        details["section_80c_instruments"] = [{"identification_number": "SYN-INVEST-01", "amount": "10000",
                                              "source": source}]
        self.record(case, details, 1, [source])
        mapped = self.draft(case)
        self.assertEqual(mapped["status"], "AWAITING_CA_REVIEW", mapped["validation"])
        self.assertEqual(mapped["fields"]["allowed_80c"]["value"], "10000.00")
        self.assertIn("/ITR/ITR1/Schedule80C/Schedule80CDtls/0/Amount",
                      mapped["fields"]["section_80c_schedule"]["official_paths"])


class ReturnSchemaTests(unittest.TestCase):
    def test_missing_and_unapproved_schema_files_fail_closed(self):
        with TemporaryDirectory() as root, patch.dict(os.environ, {"VELORA_ITR_SCHEMA_DIR": root}):
            self.assertEqual(check_projection("ITR-1", {})["status"], "FILE_UNAVAILABLE")
            target = Path(root) / "ITR-4.json"
            target.write_text(json.dumps({"type": "object"}), encoding="utf-8")
            self.assertEqual(check_projection("ITR-4", {})["status"], "HASH_MISMATCH")

    @unittest.skipUnless(os.environ.get("VELORA_ITR_SCHEMA_DIR"), "Provide the pinned public AY 2026–27 schema files.")
    def test_real_official_schema_rejects_wrong_type_and_accepts_mapped_tax(self):
        for form in ("ITR-1", "ITR-4"):
            info, schema = load_schema(os.environ["VELORA_ITR_SCHEMA_DIR"], form)
            self.assertEqual(info["status"], "VERIFIED_ARTIFACT")
            self.assertIsNotNone(schema)
            root = form.replace("-", "")
            path = f"/ITR/{root}/TaxPaid/TaxesPaid/TDS"
            self.assertEqual(schema_node(schema, path)["type"], "integer")
            good = check_projection(form, {path: {"field": "credit_tds", "value": 250}})
            self.assertEqual((good["checked_fields"], good["failures"]), (1, []))
            bad = check_projection(form, {path: {"field": "credit_tds", "value": "250"}})
            self.assertEqual(bad["failures"][0]["constraint"], "type")
            self.assertFalse(good["full_return_validated"])


class ReturnReviewTests(ReturnHarness, unittest.TestCase):
    def decide(self, path, action, version, status=200, actor=None, **fields):
        payload = {"expected_review_version": version, "action": action,
                   "reason": "Reviewed this synthetic return item"} | fields
        response = self.api.post(path + "/reviews", headers=actor or self.ca, json=payload)
        self.assertEqual(response.status_code, status, response.text[:1000])
        return response.json()

    def pdf_text(self, data):
        with pdfplumber.open(BytesIO(data)) as pdf:
            self.assertGreater(len(pdf.pages), 0)
            return "\n".join(page.extract_text() or "" for page in pdf.pages)

    def test_review_gate_and_immutable_final_pdf_after_evidence_changes(self):
        case, doc, _ = self.itr1()
        self.record(case, return_details())
        draft = self.draft(case)
        loc = f"{case}/return/drafts/{draft['id']}"
        reviews = [item["id"] for item in draft["validation"]["findings"] if item["severity"] == "REVIEW"]
        self.assertIn("declaration_basis_review", reviews)
        self.decide(loc, "APPROVE", 0, 409)
        self.decide(loc, "FINALIZE", 0, 409)
        self.decide(loc, "COMMENT", 0, 403, actor=self.client)
        self.decide(loc, "ACKNOWLEDGE_FINDING", 0, 409, finding_id="official_export_blocked")
        for approved_review_version, finding_id in enumerate(reviews):
            acknowledged = self.decide(loc, "ACKNOWLEDGE_FINDING", approved_review_version, finding_id=finding_id)
        self.assertEqual(acknowledged["mandatory_reviews_pending"], 0)
        version = len(reviews)
        confirmed = self.decide(loc, "CONFIRM_FIELD", version, field="gross_salary")
        self.assertIn("gross_salary", confirmed["confirmed_fields"])
        self.decide(loc, "APPROVE", version, 409)
        approved = self.decide(loc, "APPROVE", version + 1)
        self.assertTrue(approved["internal_finalization_allowed"])
        final = self.decide(loc, "FINALIZE", version + 2)
        self.assertEqual(self.decide(loc, "FINALIZE", version + 2)["finalization"], final["finalization"])
        self.assertEqual(final["status"], "FINALIZED")
        self.decide(loc, "COMMENT", version + 3, 409)
        exported = self.api.get(loc + "/export", headers=self.ca).raise_for_status().json()
        self.assertEqual(exported["format"], "VELORA_INTERNAL_RETURN")
        self.assertFalse(exported["filing_ready"])
        official = self.api.get(loc + "/export?format=official", headers=self.ca)
        self.assertEqual(official.status_code, 409)
        self.assertFalse(official.json()["detail"]["official_itr_json"])
        pdf = self.api.get(loc + "/report", headers=self.client).raise_for_status()
        self.assertEqual(pdf.headers["content-type"], "application/pdf")
        self.assertEqual(pdf.headers["cache-control"], "private, no-store")
        contents = self.pdf_text(pdf.content)
        for phrase in ("Finalized internal return report", "Mira Zadek", "INR 1200000.00", "Official", "Evidence references"):
            self.assertIn(phrase.casefold(), contents.casefold())
        self.assertNotIn(PAN, contents)
        self.assertNotIn("ca-demo", contents)
        self.assertEqual(self.api.get(loc + "/report", headers=self.other_client).status_code, 404)
        self.assertEqual(self.api.get(loc + "/export", headers=self.client).status_code, 403)
        self.assertIn("Finalized internal return report",
                      self.api.get(loc + "/export?format=summary", headers=self.client).text)
        correction = self.api.patch(f"{case}/documents/{doc['id']}/fields", headers=self.ca, json={
            "expected_revision": doc["revision"], "decisions": [{"field": "gross_salary", "action": "CORRECT",
                         "value": "1265000", "reason": "Synthetic employer corrected the amount"}]})
        self.assertEqual(correction.status_code, 200, correction.text)
        archived = self.api.get(loc, headers=self.ca).raise_for_status().json()
        self.assertEqual(archived["status"], "FINALIZED")
        self.assertTrue(archived["stale"])
        self.assertEqual(archived["fields"], final["fields"])
        self.assertEqual(archived["finalization"], final["finalization"])
        self.assertEqual(self.api.post(case + "/return/drafts", headers=self.ca).status_code, 409)
        superseded = self.api.get(loc + "/report", headers=self.client).raise_for_status()
        self.assertIn("superseded", self.pdf_text(superseded.content).casefold())
        self.assertIn("SUPERSEDED", self.pdf_text(superseded.content))
        self.assertEqual(self.api.get(loc + "/report?archive=true", headers=self.client).status_code, 403)
        self.assertEqual(self.api.get(loc + "/report?archive=true", headers=self.ca).content, pdf.content)
        self.assertEqual(superseded.headers["X-Velora-Draft-Stale"], "true")
        audit = self.api.get(case + "/audit?limit=100", headers=self.ca).raise_for_status().json()["items"]
        self.assertTrue(any(row["event"] == "RETURN_DRAFT_INVALIDATED" for row in audit))

    def test_correction_request_notifies_client_and_new_declaration_creates_version(self):
        case, doc, _ = self.itr1()
        self.record(case, return_details(salary="1200000"), sources=[self.source(doc)])
        old = self.draft(case)
        loc = f"{case}/return/drafts/{old['id']}"
        self.decide(loc, "CONFIRM_FIELD", 0, 409, field="invalid_field")
        requested = self.decide(loc, "REQUEST_CORRECTION", 0, field="gross_salary", recipient="CLIENT",
                                reason="Reconcile the synthetic salary component breakdown")
        self.assertEqual(requested["status"], "CHANGES_REQUESTED")
        self.assertFalse(requested["approval_allowed"])
        self.assertEqual(self.draft(case)["id"], old["id"])
        notes = self.notifications(case, self.client)
        note = next(item for item in notes if item["code"] == "RETURN_CORRECTION")
        self.assertNotIn("component breakdown", note["message"])
        self.assertEqual(note["context"]["draft_id"], old["id"])
        self.assertEqual(self.api.get(loc + "/report", headers=self.client).status_code, 403)
        self.record(case, return_details(), expected=1, sources=[self.source(doc)])
        new = self.draft(case)
        self.assertEqual(new["version"], old["version"] + 1)
        self.assertEqual(new["status"], "AWAITING_CA_REVIEW")
        self.assertEqual(next(item for item in self.notifications(case, self.client)
                              if item["id"] == note["id"])["status"], "RESOLVED")
        events = self.api.get(loc + "/reviews", headers=self.ca).raise_for_status().json()["items"]
        self.assertEqual(events[0]["action"], "REQUEST_CORRECTION")
        self.assertEqual(events[0]["field"], "gross_salary")

    def test_itr4_report_and_read_only_return_explanations(self):
        case, doc, _ = self.itr4()
        self.record(case, return_details("44AD"), sources=[self.source(doc)])
        draft = self.draft(case)
        loc = f"{case}/return/drafts/{draft['id']}"
        pdf = self.api.get(loc + "/report", headers=self.ca).raise_for_status()
        contents = self.pdf_text(pdf.content)
        self.assertIn("Provisional internal return report", contents)
        self.assertIn("INR 1250000.00", contents)
        self.assertIn("INR 52000.00", contents)
        assistant = case + "/assistant/query"
        payload = {"question": "How was taxable income populated in the return draft?"}
        answer = self.api.post(assistant, headers=self.ca, json=payload).raise_for_status().json()
        self.assertEqual(answer["method"], "CASE_RETURN_SQL")
        self.assertIn("1250000.00", answer["answer"])
        self.assertEqual(answer["citations"][0]["draft_id"], draft["id"])
        self.assertTrue(any(cite.get("url") for cite in answer["citations"]))
        question = {"question": "Why was ITR-4 selected for this return draft?"}
        self.assertIn("44AD", self.api.post(assistant, headers=self.ca, json=question).json()["answer"])
        self.assertEqual(self.api.post(assistant, headers=self.client, json=payload).json()["status"],
                         "INSUFFICIENT_EVIDENCE")
        self.assertEqual(self.api.post(assistant, headers=self.other_client, json=payload).status_code, 404)
        forbidden = self.api.post(assistant, headers=self.ca, json={"question": "Finalize this return draft"}).json()
        self.assertEqual(forbidden["status"], "REFUSED")
