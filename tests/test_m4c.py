"""Behavioral checks for the M4C approval and database boundaries."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from test_return import ReturnHarness, return_details
from test_tax import business_inputs, declarations, receipt
from velora.db import CaseRow, DocumentRow
from velora.financial_models import FinancialSnapshotRow
from velora.return_evidence import evidence_status
from velora.return_fixtures import PAN, business_pdf
from velora.return_inputs import CreditDisclosure
from velora.return_models import ReturnDraftRow
from velora.tax_models import TaxComputationRow


class StabilizationTests(ReturnHarness, unittest.TestCase):
    def prepare(self):
        case, document, _ = self.itr1()
        self.record(case, return_details(), sources=[self.source(document)])
        draft = self.draft(case)
        return case, document, draft, f"{case}/return/drafts/{draft['id']}"

    def approve_ready(self, path, draft):
        version = draft["review_version"]
        for finding in draft["validation"]["findings"]:
            if finding["severity"] == "REVIEW":
                response = self.api.post(path + "/reviews", headers=self.ca, json={
                    "expected_review_version": version, "action": "ACKNOWLEDGE_FINDING",
                    "finding_id": finding["id"], "reason": "Reviewed the synthetic validation scope",
                })
                self.assertEqual(response.status_code, 200, response.text[:500])
                version += 1
        return version

    def test_d2_never_creates_a_computation_in_the_api(self):
        case = self.path(interest=False, salary=False, tax_credits=False, business=True,
                         target_form="ITR-4", taxpayer_pan=PAN)
        doc = self.signed_document(case, business_pdf())
        buckets = [receipt(20_000_000, "ECS")]
        inputs = business_inputs(buckets, 20_000_001, sources=[self.source(doc)])
        body = declarations(salary=False, business="44AD", filing_due_date="2026-08-31", presumptive=inputs,
                            business_election={"prior_state": "DEFAULT_NEW", "action": "NONE"})
        eligibility = self.api.put(case + "/tax/declarations", headers=self.ca, json={
            "expected_version": 0, "basis": "Reviewed the conflicting synthetic profit", "declarations": body,
        }).raise_for_status().json()
        self.assertIn("PROFIT_EXCEEDS_RECEIPTS", {item["key"] for item in eligibility["readiness"]["issues"]})
        self.assertEqual(self.api.post(case + "/tax/computations", headers=self.ca).status_code, 409)
        self.assertEqual(self.api.post(case + "/return/drafts", headers=self.ca).status_code, 409)

    def test_concurrent_return_approvals_serialize_under_the_case_lock(self):
        _, _, draft, path = self.prepare()
        version = self.approve_ready(path, draft)

        def review(reason):
            return self.api.post(path + "/reviews", headers=self.ca, json={
                "expected_review_version": version, "action": "APPROVE", "reason": reason,
            }).status_code

        with ThreadPoolExecutor(2) as pool:
            statuses = sorted(pool.map(review, ("Checked the first synthetic review", "Checked the second synthetic review")))
        self.assertEqual(statuses, [200, 409])
        events = self.api.get(path + "/reviews", headers=self.ca).raise_for_status().json()["items"]
        self.assertEqual(sum(event["action"] == "APPROVE" for event in events), 1)

    def test_history_rows_reject_direct_mutation(self):
        case, _, draft, _ = self.prepare()
        engine = self.api.app.state.engine
        with Session(engine) as session:
            financial = session.scalar(select(FinancialSnapshotRow.id).where(
                FinancialSnapshotRow.case_id == case.rsplit("/", 1)[1]).order_by(FinancialSnapshotRow.version.desc()))
        statements = (
            update(FinancialSnapshotRow).where(FinancialSnapshotRow.id == financial).values(profile={}),
            update(TaxComputationRow).where(TaxComputationRow.id == draft["versions"]["computation_id"]).values(record={}),
            delete(ReturnDraftRow).where(ReturnDraftRow.id == draft["id"]),
        )
        for statement in statements:
            with self.subTest(table=statement.table.name), self.assertRaises(IntegrityError), engine.begin() as conn:
                conn.execute(statement)

    def test_register_changes_invalidate_approvals_and_drafts(self):
        case, _, draft, path = self.prepare()
        version = self.approve_ready(path, draft)
        with patch("velora.return_case.register_digest", return_value="changed-return-register"):
            self.assertTrue(self.api.get(path, headers=self.ca).raise_for_status().json()["stale"])
            result = self.api.post(path + "/reviews", headers=self.ca, json={
                "expected_review_version": version, "action": "APPROVE", "reason": "Synthetic approval after a change",
            })
            self.assertEqual(result.status_code, 409)
        with patch("velora.tax_case.register_digest", return_value="changed-tax-register"):
            outcome = self.api.get(case + "/return/readiness", headers=self.ca).raise_for_status().json()
            self.assertEqual(outcome["current_computation_status"], "STALE")
            self.assertFalse(outcome["generation_allowed"])

    def test_unverified_schema_has_mandatory_review_and_blocks_approval(self):
        with patch.dict("os.environ", {"VELORA_ITR_SCHEMA_DIR": ""}):
            _, _, draft, path = self.prepare()
            self.assertIn("official_schema_unverified",
                          {item["id"] for item in draft["validation"]["findings"] if item["severity"] == "REVIEW"})
            self.assertFalse(draft["approval_allowed"])
            result = self.api.post(path + "/reviews", headers=self.ca, json={
                "expected_review_version": 0, "action": "APPROVE", "reason": "Unacknowledged schema limitation",
            })
            self.assertEqual(result.status_code, 409)

    def test_redacted_draft_uses_original_declaration_reference(self):
        case, _, draft, path = self.prepare()
        raw = self.api.get(path + "/export", headers=self.ca).raise_for_status().json()["draft"]
        self.assertNotIn("details", raw["declaration"])
        self.assertTrue(raw["fields"]["bank_accounts"]["redacted"])
        self.assertEqual(raw["fields"]["bank_accounts"]["value"][0]["account_number"], "****4567")
        self.assertIsNone(raw["fields"]["email"]["value"])
        self.assertIsNone(self.api.get(path + "/fields/mobile", headers=self.ca).json()["value"])
        declaration = self.api.get(case + "/return/declarations", headers=self.ca).raise_for_status().json()["items"][0]
        self.assertEqual(draft["declaration"]["id"], declaration["id"])
        self.assertEqual(declaration["details"]["bank_accounts"][0]["account_number"], "SIM-001234567")

    def test_evidence_status_does_not_promote_a_document_approval_to_field_verification(self):
        case, doc, draft, path = self.prepare()
        verified = self.api.get(path + "/evidence", headers=self.ca).raise_for_status().json()["items"]
        self.assertTrue(verified)
        self.assertEqual({item["status"] for item in verified}, {"CA_VERIFIED"})
        self.assertEqual(self.api.get(path + "/evidence", headers=self.client).status_code, 403)
        with Session(self.api.app.state.engine) as session:
            record = session.get(ReturnDraftRow, draft["id"]).record
            stored_doc = session.get(DocumentRow, doc["id"])
            case_row = session.get(CaseRow, case.rsplit("/", 1)[1])
            self.assertEqual(stored_doc.status, "CA_VERIFIED")
            copy = SimpleNamespace(id=stored_doc.id, status=stored_doc.status,
                                  assessment_year=stored_doc.assessment_year, revision=stored_doc.revision,
                                  review=stored_doc.review, processing={"page_count": 1, "fields": {}})
            with patch.object(session, "scalars", return_value=[copy]):
                statuses = evidence_status(session, case_row.id, case_row.assessment_year, record)
        self.assertIn("NOT_VERIFIED", {row["status"] for row in statuses if row["field"] == "gross_salary"})
        self.assertEqual({row["status"] for row in statuses if row["field"] is None}, {"CA_VERIFIED"})

    def test_schema_accepted_alphanumeric_bsr(self):
        row = CreditDisclosure(group_id="00000000-0000-0000-0000-000000000001", schedule="PAYMENT",
                               bsr_code="099A1B2", challan_serial="1")
        self.assertEqual(row.bsr_code, "099A1B2")
