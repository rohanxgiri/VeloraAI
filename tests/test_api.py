import json
import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from importlib.util import find_spec
from io import BytesIO
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg import sql
from reportlab.pdfgen.canvas import Canvas
from sqlalchemy.engine import make_url

from velora.api import app
from velora.evaluation_fixtures import fixture
from velora.pdf_ingest import MAX_BYTES, MAX_PAGES
from velora.synthetic import fixtures, make_pdf


class ApiHarness:
    def setUp(self):
        self.principals = [
            {"id": identity, "role": role, "token": secrets.token_hex(24)}
            for identity, role in (("ca-demo", "CA"), ("client-demo", "CLIENT"),
                                   ("other-ca", "CA"), ("other-client", "CLIENT"))
        ]
        self.headers = [{"Authorization": f"Bearer {entry['token']}"} for entry in self.principals]
        self.ca, self.client, self.other_ca, self.other_client = self.headers
        directory = self.enterContext(TemporaryDirectory())
        postgres = os.environ.get("VELORA_TEST_POSTGRES_URL")
        self.enterContext(patch.dict(os.environ, {
            "VELORA_DEV_MODE": "1", "VELORA_DEV_SQLITE": "1", "VELORA_DATABASE_URL": "",
            "VELORA_OCR_PROVIDER": "none",
            "VELORA_ENABLE_RAG": "0",
            "VELORA_DEV_PRINCIPALS": json.dumps(self.principals), "VELORA_DATA_DIR": directory,
        }))
        if postgres:
            url = make_url(postgres)
            schema = f"velora_test_{uuid4().hex}"
            connection = self.enterContext(psycopg.connect(
                host=url.host, port=url.port, dbname=url.database, user=url.username,
                password=url.password, autocommit=True,
            ))
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            self.addCleanup(connection.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
            os.environ["VELORA_DATABASE_URL"] = url.update_query_dict(
                {"options": f"-csearch_path={schema},public"}
            ).render_as_string(hide_password=False)
        self.api_context = self.enterContext(ExitStack())
        self.api = self.api_context.enter_context(TestClient(app))

    def path(self, **facts):
        response = self.api.post("/cases", json={
            "client_id": "client-demo", "target_form": "ITR-1", "salary": True, "interest": True,
            "tax_credits": True, "business": False, "resident_individual": True, "unsupported_income": False,
        } | facts, headers=self.ca)
        self.assertEqual(response.status_code, 201, response.text)
        return f"/cases/{response.json()['id']}"

    def upload(self, path, files, headers=None):
        response = self.api.post(f"{path}/documents/batch",
                                 files=[("files", (name, data, "application/octet-stream")) for name, data in files],
                                 headers=headers or self.client)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["results"]

    def review(self, path, document, decision="ACCEPT", status=200, **changes):
        response = self.api.post(f"{path}/documents/{document['id']}/review", headers=self.ca, json={
            "decision": decision, "reason": "Reviewed the synthetic evidence",
            "expected_revision": document["revision"], "evidence_confirmed": decision != "REJECT",
        } | changes)
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def readiness(self, path):
        return self.api.get(f"{path}/readiness", headers=self.ca).json()

    def checklist(self, path):
        return {item["key"]: item["status"] for item in self.readiness(path)["checklist"]}

    def notifications(self, path, headers):
        return self.api.get(f"{path}/notifications", headers=headers).json()["items"]

    def start_ocr(self, provider=None):
        self.api_context.close()
        os.environ["VELORA_OCR_PROVIDER"] = "rapidocr"
        if provider is not None:
            self.enterContext(patch("velora.api.RapidOcr", return_value=provider))
        self.api = self.api_context.enter_context(TestClient(app))

    def wait_ocr(self, path, document_id):
        deadline = monotonic() + 35
        while monotonic() < deadline:
            document = self.api.get(f"{path}/documents/{document_id}", headers=self.ca).json()
            if document["status"] != "PROCESSING":
                return document
            sleep(.05)
        self.fail("The local OCR job did not finish before the test deadline.")


class ApiTests(ApiHarness, unittest.TestCase):
    def test_batch_native_extraction_and_evidence_lifecycle(self):
        path = self.path()
        missing = {note["key"]: note for note in self.notifications(path, self.client)}
        entries = fixtures()
        docs = self.upload(path, [(name, entries[name]) for name in ("form16.pdf", "form26as.pdf", "ais.pdf")])
        self.assertEqual([doc["kind"] for doc in docs], ["FORM_16", "FORM_26AS", "AIS"])
        self.assertTrue(all(doc["processing_status"] == "NATIVE_EXTRACTED" for doc in docs))
        self.assertEqual(self.checklist(path)["salary"], "NEEDS_REVIEW")
        self.assertEqual(self.checklist(path)["interest"], "MISSING")
        self.assertEqual(self.readiness(path)["readiness"], "BLOCKED")
        before = {note["key"]: note for note in self.notifications(path, self.client)}
        self.assertEqual(before["salary"]["id"], missing["salary"]["id"])
        self.assertEqual(before["salary"]["status"], "AWAITING_REVIEW")
        detail = self.api.get(f"{path}/documents/{docs[0]['id']}", headers=self.ca).json()
        processing = detail["processing"]
        signal = next(signal for signal in processing["signals"] if signal["field"] == "kind")
        self.assertEqual(processing["pages"][signal["page"] - 1]["text"][signal["start"]:signal["end"]],
                         signal["quote"])
        raw = self.api.get(f"{path}/documents/{docs[0]['id']}/file", headers=self.ca)
        self.assertEqual(raw.content, entries["form16.pdf"])
        self.assertIn("attachment", raw.headers["content-disposition"])
        for document in docs:
            self.review(path, document, source_page=1)
        self.assertEqual(self.checklist(path)["interest"], "MISSING")
        certificate = make_pdf(["Interest Certificate", "Financial Year: 2025-2026"])
        interest = self.upload(path, [("interest.pdf", certificate)])[0]
        self.assertEqual(interest["assessment_year"], "2026-27")
        self.review(path, interest)
        snapshot = self.readiness(path)
        self.assertEqual(snapshot["readiness"], "EVIDENCE_READY_FOR_CA")
        self.assertFalse(snapshot["finalization_allowed"])
        self.assertIn("FINAL_CA_APPROVAL_REQUIRED", snapshot["finalization_blockers"])
        self.assertTrue(all(note["status"] == "RESOLVED" for note in self.notifications(path, self.client)))
        audit = self.api.get(f"{path}/audit", headers=self.ca).json()["items"]
        self.assertTrue(any(event["event"] == "DOCUMENT_REVIEWED" and event["actor_id"] == "ca-demo" for event in audit))

    def test_unknown_pdf_is_ca_only_until_corrected(self):
        path = self.path(interest=False)
        unknown = self.upload(path, [("unknown.pdf", fixtures()["unknown.pdf"])])[0]
        self.assertEqual(unknown["kind"], "UNKNOWN")
        self.assertEqual(self.checklist(path)["interest"], "NOT_APPLICABLE")
        self.assertFalse(any(note["key"] == "interest" for note in self.notifications(path, self.client)))
        ca = [n for n in self.notifications(path, self.ca) if n["key"] == unknown["id"]]
        self.assertEqual(ca[0]["context"]["issue_codes"], ["UNKNOWN_CLASSIFICATION"])
        self.assertFalse(any(n["key"] == unknown["id"] for n in self.notifications(path, self.client)))
        self.review(path, unknown, status=409)
        fixed = self.review(path, unknown, "CORRECT", kind="CA_APPROVED_SALARY_SUMMARY",
                            assessment_year="2026-27", source_page=1)
        self.assertEqual(fixed["processing"]["kind"], "UNKNOWN")
        self.assertEqual(fixed["kind"], "CA_APPROVED_SALARY_SUMMARY")
        self.assertEqual(self.checklist(path)["salary"], "ACCEPTED_ALTERNATIVE")
        self.review(path, unknown, "REJECT", status=409)
        self.review(path, fixed, "REJECT")
        self.assertEqual(self.checklist(path)["salary"], "MISSING")
        self.assertEqual(next(n["status"] for n in self.notifications(path, self.client) if n["key"] == "salary"), "OPEN")

    def test_failures_scans_and_wrong_periods_cannot_be_approved(self):
        path = self.path()
        entries = fixtures()
        problems = {
            "wrong-year.pdf": (entries["wrong-year.pdf"], "WRONG_PERIOD"),
            "mixed.pdf": (entries["mixed.pdf"], "MIXED_CLASSIFICATION"),
            "mixed-year.pdf": (make_pdf(["Form 16", "Assessment Year: 2026-27"],
                                       ["Financial Year: 2024-25"]), "MIXED_PERIOD"),
            "foreign.pdf": (make_pdf(["Form 16", "Assessment Year: 2026-27",
                                      "Client Reference: other-client"]), "CLIENT_MISMATCH"),
            "scanned.pdf": (entries["scanned.pdf"], "NO_NATIVE_TEXT"),
            "corrupt.pdf": (entries["corrupt.pdf"], "CORRUPT_PDF"),
            "protected.pdf": (entries["protected.pdf"], "ENCRYPTED_PDF"),
            "invalid.pdf": (b"not a PDF", "INVALID_PDF"),
            "empty.pdf": (b"", "EMPTY_FILE"),
        }
        rows = self.upload(path, [(name, data) for name, (data, _) in problems.items()])
        notes = {note["key"]: note for note in self.notifications(path, self.ca)}
        for row in rows:
            issue = problems[row["original_name"]][1]
            self.assertIn(issue, row["issue_codes"])
            self.assertIn(issue, notes[row["id"]]["context"]["issue_codes"])
            self.review(path, row, status=409)
            self.review(path, row, "CORRECT", status=409, kind="FORM_16", assessment_year="2026-27")
        scan = next(row for row in rows if row["original_name"] == "scanned.pdf")
        self.assertEqual(scan["processing_status"], "OCR_REQUIRED")
        self.assertEqual(scan["ocr_status"], "REQUIRED_ADAPTER_UNAVAILABLE")
        self.assertEqual(notes[scan["id"]]["context"]["pages"], [1])
        self.assertEqual(self.checklist(path)["salary"], "MISSING")
        self.review(path, scan, "REJECT")
        self.assertEqual(next(n["status"] for n in self.notifications(path, self.ca) if n["key"] == scan["id"]), "RESOLVED")
        self.assertEqual(self.checklist(path)["interest"], "MISSING")

    def test_duplicates_are_case_scoped_and_concurrent_uploads_deduplicate(self):
        path = self.path()
        directory = self.path(assessment_year="2025-26")
        data = fixtures()["form16.pdf"]
        with ThreadPoolExecutor(max_workers=2) as executor:
            first, second = list(executor.map(
                lambda name: self.upload(path, [(name, data)])[0], ["salary.pdf", "copy.pdf"]
            ))
        self.assertEqual({first["outcome"], second["outcome"]}, {"CREATED", "DUPLICATE"})
        self.assertEqual(first["document_id"], second["document_id"])
        initial_inbox = self.notifications(path, self.client)
        retry = self.upload(path, [("repeat.pdf", data), ("repeat2.pdf", data)])
        self.assertTrue(all(entry["outcome"] == "DUPLICATE" for entry in retry))
        self.assertEqual(self.notifications(path, self.client), initial_inbox)
        different_case = self.upload(directory, [("same.pdf", data)])[0]
        self.assertNotEqual(different_case["id"], first["document_id"])
        self.assertIn("WRONG_PERIOD", different_case["issue_codes"])
        docs = self.api.get(f"{path}/documents", headers=self.ca).json()["items"]
        self.assertEqual(len(docs), 1)

    def test_information_update_and_persistent_notifications_after_restart(self):
        path = self.path(interest=None)
        initial = next(n for n in self.notifications(path, self.client) if n["key"] == "interest")
        self.assertEqual(initial["code"], "MISSING_INFORMATION")
        ack_path = f"{path}/notifications/{initial['id']}/acknowledge"
        self.assertEqual(self.api.post(ack_path, headers=self.ca).status_code, 404)
        self.assertIsNotNone(self.api.post(ack_path, headers=self.client).json()["acknowledged_at"])
        response = self.api.patch(f"{path}/profile", headers=self.ca, json={"interest": False, "expected_revision": 1})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.checklist(path)["interest"], "NOT_APPLICABLE")
        self.api_context.close()
        self.api = self.api_context.enter_context(TestClient(app))
        after = next(n for n in self.notifications(path, self.client) if n["key"] == "interest")
        self.assertEqual(after["id"], initial["id"])
        self.assertEqual(after["status"], "RESOLVED")
        self.assertIsNotNone(after["acknowledged_at"])

    def test_assigned_principal_and_document_boundaries(self):
        path = self.path()
        other_case = self.path(assessment_year="2025-26")
        doc = self.upload(path, [("form16.pdf", fixtures()["form16.pdf"])])[0]
        for headers in (self.other_ca, self.other_client):
            for suffix in ("/documents", "/readiness", "/notifications", f"/documents/{doc['id']}"):
                self.assertEqual(self.api.get(path + suffix, headers=headers).status_code, 404)
            self.assertEqual(self.api.post(f"{path}/documents/batch", headers=headers).status_code, 404)
        self.assertEqual(self.api.get(path).status_code, 401)
        self.assertEqual(self.api.post("/cases", headers=self.client, json={
            "client_id": "client-demo", "target_form": "ITR-1",
        }).status_code, 403)
        self.assertEqual(self.api.get(f"{other_case}/documents/{doc['id']}", headers=self.ca).status_code, 404)
        self.assertEqual(self.api.get(f"{path}/documents/{doc['id']}/file", headers=self.client).status_code, 403)
        self.assertEqual(self.api.get(f"{path}/audit", headers=self.client).status_code, 403)
        client_document = self.api.get(f"{path}/documents/{doc['id']}", headers=self.client).json()
        self.assertNotIn("processing", client_document)
        review_path = f"/documents/{doc['id']}/review"
        review_json = {"decision": "REJECT", "expected_revision": 1, "reason": "synthetic"}
        self.assertEqual(self.api.post(path + review_path, headers=self.client, json=review_json).status_code, 403)
        self.assertEqual(self.api.post(other_case + review_path, headers=self.ca, json=review_json).status_code, 404)
        self.assertEqual(self.api.post(path + review_path, headers=self.other_ca, json=review_json).status_code, 404)

    def test_itr4_turnover_and_preliminary_eligibility(self):
        path = self.path(target_form="ITR-4", business=True, salary=False, interest=False, tax_credits=False)
        self.assertEqual(self.checklist(path)["business_turnover"], "MISSING")
        self.assertTrue(any(item["key"] == "presumptive_eligible" for item in self.readiness(path)["blockers"]))
        upload = make_pdf(["Professional Turnover Summary", "Assessment Year: 2026-27"])
        rows = self.upload(path, [("summary.pdf", upload), ("ais.pdf", fixtures()["ais.pdf"])])
        for doc in rows:
            self.review(path, doc)
        self.assertEqual(self.checklist(path)["business_turnover"], "VERIFIED")
        self.assertEqual(self.readiness(path)["readiness"], "BLOCKED")
        response = self.api.patch(f"{path}/profile", headers=self.ca,
                                  json={"presumptive_eligible": True, "expected_revision": 1})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.readiness(path)["readiness"], "EVIDENCE_READY_FOR_CA")
        self.assertFalse(self.readiness(path)["finalization_allowed"])

    def test_limits_and_invalid_multipart(self):
        path = self.path()
        batch = f"{path}/documents/batch"
        self.assertEqual(self.api.post(batch, json={}, headers=self.ca).status_code, 415)
        self.assertEqual(self.api.post(batch, files=[("wrong", ("x.pdf", b"bad"))], headers=self.ca).status_code, 422)
        files = [("files", (f"{n}.pdf", b"bad")) for n in range(11)]
        self.assertEqual(self.api.post(batch, files=files, headers=self.ca).status_code, 400)
        self.assertEqual(self.api.post(batch, headers=self.ca | {"Content-Length": str(50 * 1024**2)}).status_code, 413)
        oversized_json = self.api.post("/cases", headers=self.ca | {"Content-Type": "application/json"},
                                       content=(part for part in (b'{"padding":"', b"x" * 65_536, b'"}')))
        self.assertEqual(oversized_json.status_code, 413)
        large_pdf = make_pdf(*[["Synthetic page"] for _ in range(MAX_PAGES + 1)])
        out = self.upload(path, [("large.pdf", b"0" * (MAX_BYTES + 1)), ("many-pages.pdf", large_pdf)])
        self.assertEqual(out[0]["code"], "FILE_SIZE_LIMIT")
        self.assertEqual(out[1]["issue_codes"], ["PAGE_LIMIT"])

    def test_partial_scan_keeps_page_provenance_and_never_satisfies_salary(self):
        path = self.path()
        stream = BytesIO()
        canvas = Canvas(stream, invariant=1)
        canvas.setTitle("Synthetic document with an unreadable page")
        canvas.drawString(45, 790, "Form 16")
        canvas.drawString(45, 770, "Assessment Year: 2026-27")
        canvas.showPage()
        canvas.rect(45, 705, 250, 100, fill=1)
        canvas.showPage()
        canvas.save()
        partial = self.upload(path, [("partial.pdf", stream.getvalue())])[0]
        detail = self.api.get(f"{path}/documents/{partial['id']}", headers=self.ca).json()
        self.assertEqual(partial["kind"], "FORM_16")
        self.assertEqual(partial["processing_status"], "OCR_REQUIRED")
        self.assertIn("Form 16", detail["processing"]["pages"][0]["text"])
        self.assertEqual(detail["processing"]["pages"][1]["issue"], "NO_NATIVE_TEXT")
        self.assertEqual(self.checklist(path)["salary"], "MISSING")
        self.review(path, partial, status=409)

    def test_financial_field_evidence_and_audited_ca_correction(self):
        path = self.path()
        data, labels = fixture("FORM_16", "digital")
        doc = self.upload(path, [("fictional.pdf", data)])[0]
        url = f"{path}/documents/{doc['id']}"
        detail = self.api.get(url, headers=self.ca).json()
        fields = detail["processing"]["fields"]
        for key, value in labels["fields"].items():
            self.assertEqual(fields[key]["value"], value, key)
            self.assertEqual(fields[key]["verification_status"], "UNVERIFIED")
        salary = fields["gross_salary"]
        source = salary["sources"][0]
        self.assertEqual(source["document_id"], doc["id"])
        self.assertEqual(source["page"], 1)
        self.assertIn("Gross Salary", source["quote"])
        self.assertEqual(source["space"], "PDF_POINTS_TOP_LEFT")
        self.assertEqual(detail["processing"]["pages"][0]["text"][source["start"]:source["end"]], source["quote"])
        approved = self.review(path, doc)
        self.assertEqual(self.checklist(path)["salary"], "VERIFIED")
        changes = {"expected_revision": approved["revision"], "decisions": [
            {"field": "gross_salary", "action": "CORRECT", "value": "INR 7,53,310",
             "reason": "Synthetic correction exercise", "source_page": 1, "source_quote": source["quote"]},
            {"field": "tds", "action": "CONFIRM", "reason": "Checked the labeled value"},
        ]}
        for headers, expected in ((self.client, 403), (self.other_ca, 404)):
            self.assertEqual(self.api.patch(f"{url}/fields", json=changes, headers=headers).status_code, expected)
        response = self.api.patch(f"{url}/fields", json=changes, headers=self.ca)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        revised = result["processing"]["fields"]
        self.assertEqual(revised["gross_salary"]["value"], "753310.00")
        self.assertEqual(revised["gross_salary"]["sources"][-1]["method"], "CA_OBSERVED")
        self.assertEqual(revised["tds"]["verification_status"], "CONFIRMED")
        self.assertEqual(self.checklist(path)["salary"], "NEEDS_REVIEW")
        self.assertEqual(self.api.patch(f"{url}/fields", json=changes, headers=self.ca).status_code, 409)
        year_review = {"field": "financial_year", "action": "CORRECT", "reason": "Test conflicting field review"}
        wrong_period = self.api.patch(f"{url}/fields", headers=self.ca, json={
            "expected_revision": result["revision"], "decisions": [year_review | {"value": "2024-25"}],
        }).json()
        self.review(path, wrong_period, status=409)
        restored = self.api.patch(f"{url}/fields", headers=self.ca, json={
            "expected_revision": wrong_period["revision"], "decisions": [year_review | {"value": "2025-26"}],
        }).json()
        self.review(path, restored)
        self.assertEqual(self.checklist(path)["salary"], "VERIFIED")
        events = self.api.get(f"{path}/audit", headers=self.ca).json()["items"]
        event = next(event for event in events if event["event"] == "FIELDS_REVIEWED")
        self.assertEqual(event["details"]["changes"][0]["before"]["value"], "753300.00")
        self.assertEqual(event["details"]["changes"][0]["after"]["value"], "753310.00")

    def test_conflicting_amounts_and_missing_values_are_not_approved_implicitly(self):
        path = self.path()
        pdf = make_pdf(["Interest Certificate", "Assessment Year: 2026-27",
                        "Interest Income: INR 20.00", "Interest Income: INR 25.00", "TDS: not available"])
        row = self.upload(path, [("conflicting.pdf", pdf)])[0]
        url = f"{path}/documents/{row['id']}"
        detail = self.api.get(url, headers=self.ca).json()
        fields = detail["processing"]["fields"]
        self.assertIsNone(fields["interest_income"]["value"])
        self.assertEqual(fields["interest_income"]["validation_status"], "CONFLICT")
        self.assertIsNone(fields["tds"]["value"])
        self.assertEqual(fields["bank_name"]["validation_status"], "MISSING")
        self.review(path, row, status=409)
        note = next(note for note in self.notifications(path, self.ca) if note["key"] == row["id"])
        self.assertEqual(note["context"]["fields"], ["interest_income", "tds"])
        response = self.api.patch(f"{url}/fields", headers=self.ca, json={
            "expected_revision": 1, "decisions": [
                {"field": "interest_income", "action": "CORRECT", "value": "25.00", "reason": "Checked line two"},
                {"field": "tds", "action": "REJECT", "reason": "No credit confirmed"},
            ],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.review(path, response.json())
        self.assertEqual(self.checklist(path)["interest"], "VERIFIED")

    def test_account_statement_requires_corroborating_bank_layout(self):
        path = self.path()
        uncorroborated = make_pdf(["Account Statement", "Assessment Year: 2026-27"])
        bank = make_pdf(["Account Statement", "IFSC Code: ZZZZ0000012", "Txn Date Debit Credit Balance"])
        first, second = self.upload(path, [("unknown.pdf", uncorroborated), ("bank.pdf", bank)])
        self.assertEqual(first["kind"], "UNKNOWN")
        self.assertEqual(second["kind"], "BANK_STATEMENT")
        self.assertIn("UNCONFIRMED_PERIOD", second["issue_codes"])
        self.assertEqual(self.checklist(path)["interest"], "MISSING")

    def test_ocr_provider_failure_and_retry_keep_one_document_review_task(self):
        in_provider, release = Event(), Event()

        class FailingProvider:
            version = "mocked failure"

            def read(self, image):
                in_provider.set()
                release.wait(10)
                raise RuntimeError("Synthetic provider failure")

        self.start_ocr(FailingProvider())
        self.addCleanup(release.set)
        path = self.path()
        scan = fixtures()["scanned.pdf"]
        row = self.upload(path, [("synthetic-scan.pdf", scan)])[0]
        self.assertEqual(row["status"], "PROCESSING")
        self.assertTrue(in_provider.wait(8))
        self.assertEqual(self.api.get("/health").status_code, 200)
        before = next(note for note in self.notifications(path, self.ca) if note["key"] == row["id"])
        release.set()
        failed = self.wait_ocr(path, row["id"])
        self.assertEqual(failed["ocr_status"], "FAILED")
        self.assertIn("OCR_FAILED", failed["issue_codes"])
        retry = f"{path}/documents/{row['id']}/ocr/retry"
        response = self.api.post(retry, headers=self.ca, json={"expected_revision": failed["revision"]})
        self.assertEqual(response.status_code, 202, response.text)
        retried = self.wait_ocr(path, row["id"])
        self.assertEqual(retried["processing"]["job"]["attempts"], 2)
        self.assertEqual(self.api.post(retry, headers=self.ca, json={
            "expected_revision": retried["revision"],
        }).status_code, 409)
        duplicate = self.upload(path, [("same.pdf", scan)])[0]
        self.assertEqual(duplicate["outcome"], "DUPLICATE")
        notes = [note for note in self.notifications(path, self.ca) if note["key"] == row["id"]]
        self.assertEqual([note["id"] for note in notes], [before["id"]])

    @unittest.skipUnless(find_spec("rapidocr") and find_spec("onnxruntime"), "Install requirements-ocr.txt for real OCR.")
    def test_real_rapidocr_scanned_and_mixed_pages_end_to_end(self):
        self.start_ocr()
        path = self.path()
        interest, expected = fixture("INTEREST_CERTIFICATE", "scanned")
        salary, _ = fixture("FORM_16", "mixed")
        first, second = self.upload(path, [("interest.pdf", interest), ("salary.pdf", salary)])
        self.assertEqual([first["status"], second["status"]], ["PROCESSING", "PROCESSING"])
        certificate = self.wait_ocr(path, first["id"])
        mixed = self.wait_ocr(path, second["id"])
        self.assertEqual(certificate["kind"], "INTEREST_CERTIFICATE")
        self.assertEqual(certificate["processing_status"], "OCR_EXTRACTED")
        field = certificate["processing"]["fields"]["interest_income"]
        self.assertEqual(field["value"], expected["fields"]["interest_income"])
        self.assertEqual(field["sources"][0]["method"], "OCR")
        self.assertEqual([page["method"] for page in mixed["processing"]["pages"]], ["NATIVE", "OCR"])
        self.assertEqual(self.checklist(path)["interest"], "NEEDS_REVIEW")
        self.review(path, certificate)
        self.assertEqual(self.checklist(path)["interest"], "VERIFIED")


if __name__ == "__main__":
    unittest.main()
