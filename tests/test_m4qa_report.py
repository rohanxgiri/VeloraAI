"""Standalone report generator: contract gates, rendering, privacy and reproducibility."""

import io
import logging
import unittest

import pdfplumber
from pydantic import ValidationError

from velora_qa.report import ReportInput, render_report
from velora_qa.report.samples import itr1_blocked, itr1_draft, itr4_final


def text_of(pdf: bytes) -> tuple[list[str], dict]:
    """Page texts without the large diagonal watermark glyphs, plus document metadata."""
    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        pages = [page.filter(lambda obj: obj.get("size", 0) < 30).extract_text() for page in doc.pages]
        watermark = "".join(ch["text"] for page in doc.pages for ch in page.chars if ch.get("size", 0) >= 30)
        return pages, doc.metadata | {"watermark": watermark}


def variant(build, **changes) -> dict:
    data = build().model_dump(mode="json")
    for path, value in changes.items():
        target = data
        *parents, leaf = path.split("__")
        for key in parents:
            target = target[int(key)] if key.isdigit() else target[key]
        target[leaf] = value
    return data


class ReportContract(unittest.TestCase):
    def test_samples_validate(self):
        for build in (itr1_draft, itr4_final, itr1_blocked):
            self.assertIsInstance(build(), ReportInput)

    def test_float_and_extra_precision_amounts_are_refused(self):
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, outcome__tax_payable=26430.0))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, outcome__tax_payable="26430.001"))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, income__0__amount=True))

    def test_payable_and_refund_are_exclusive(self):
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, outcome__refund="10"))

    def test_final_gate(self):
        cases = {
            "not approved": {"review__status": "AWAITING_CA_REVIEW"},
            "stale": {"review__status": "STALE"},
            "approval names another computation": {"review__approved_computation_version": 4},
            "blocking finding": {"findings": [{"code": "X", "severity": "BLOCKING", "message": "Unresolved."}]},
            "unacknowledged warning": {"findings__0__acknowledged_by_ca": False},
            "unknown outcome": {"outcome__tax_payable": None},
            "unknown line": {"tax__0__amount": None},
            "pending evidence": {"evidence__0__status": "PENDING"},
        }
        for name, change in cases.items():
            with self.subTest(name), self.assertRaises(ValidationError):
                ReportInput.model_validate(variant(itr4_final, **change))

    def test_references_and_form_consistency(self):
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, income__0__evidence_refs=["E9"]))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, tax__0__citation_ids=["C-NOPE"]))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, filing_due_date="2026-08-31"))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr4_final, presumptive=None))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, taxpayer__assessment_year="2025-26"))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, unexpected_field="x"))
        with self.assertRaises(ValidationError):
            ReportInput.model_validate(variant(itr1_draft, findings__0__severity="BLOCKING",
                                               findings__0__acknowledged_by_ca=True))


class ReportRendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.draft, cls.final, cls.blocked = (render_report(b()) for b in (itr1_draft, itr4_final, itr1_blocked))

    def test_draft_is_unmistakable(self):
        pages, meta = text_of(self.draft)
        self.assertIn("DRAFT", meta["watermark"])
        self.assertIn("NOT FOR FILING", meta["watermark"].replace("\n", " "))
        self.assertIn("DRAFT version 2", pages[0])
        self.assertIn("supersedes draft version 1", pages[0])
        for number, page in enumerate(pages, 1):
            self.assertIn("DRAFT v2", page)
            self.assertIn(f"Page {number} of {len(pages)}", page)

    def test_final_has_no_draft_marking(self):
        pages, meta = text_of(self.final)
        self.assertEqual(meta["watermark"], "")
        joined = "\n".join(pages)
        self.assertNotIn("DRAFT", joined)
        self.assertIn("FINAL version 4", joined)
        self.assertIn("Approved by Assigned CA (synthetic) on 12 Aug 2026", joined)

    def test_amounts_are_printed_exactly_as_supplied(self):
        joined = "\n".join(text_of(self.final)[0])
        for amount in ("INR 2,40,00,000.00", "INR 15,20,000.00", "INR 1,12,320.00", "INR 112.00",
                       "INR 1,01,088.00", "INR 11,340.00"):
            self.assertIn(amount, joined)
        draft = "\n".join(text_of(self.draft)[0])
        for amount in ("INR 13,75,000.00", "INR 900.00", "INR 1,620.00", "INR 909.00", "INR 5,000.00", "INR 26,430.00"):
            self.assertIn(amount, draft)

    def test_unknown_amounts_are_never_zero(self):
        joined = "\n".join(text_of(self.blocked)[0])
        self.assertIn("Tax payable Not available", joined)
        self.assertIn("Refund due Not available", joined)
        self.assertNotIn("INR 0.00", joined)
        self.assertIn("Blocking", joined)
        self.assertIn("Inputs changed after this draft was prepared", joined)

    def test_pan_is_masked_and_metadata_is_not_sensitive(self):
        for pdf in (self.draft, self.final, self.blocked):
            pages, meta = text_of(pdf)
            self.assertNotIn("ZZZPZ9999Z", "\n".join(pages))
            self.assertIn("ZZ******9Z", pages[0])
            self.assertNotIn(b"ZZZPZ9999Z", pdf)
            self.assertNotIn("Synthetic", meta.get("Title", "") + meta.get("Subject", "") + meta.get("Keywords", ""))
        shown = render_report(ReportInput.model_validate(variant(itr1_draft, taxpayer__show_full_pan=True)))
        self.assertIn("ZZZPZ9999Z", text_of(shown)[0][0])

    def test_reproducible_bytes(self):
        self.assertEqual(render_report(itr1_draft()), self.draft)

    def test_no_logging(self):
        with self.assertNoLogs(level=logging.DEBUG):
            render_report(itr4_final())

    def test_pagination_with_many_findings(self):
        findings = [{"code": f"F{i:03d}", "severity": "INFO", "message": "Synthetic informational finding " * 3}
                    for i in range(120)]
        pages, _ = text_of(render_report(ReportInput.model_validate(variant(itr1_draft, findings=findings))))
        self.assertGreaterEqual(len(pages), 5)
        self.assertIn(f"Page {len(pages)} of {len(pages)}", pages[-1])
        self.assertIn("F119", "\n".join(pages))

    def test_markup_in_text_is_escaped(self):
        pdf = render_report(ReportInput.model_validate(variant(itr1_draft, taxpayer__display_name="A <b>&</b> B")))
        self.assertIn("A <b>&</b> B", text_of(pdf)[0][0])

    def test_renderer_requires_validated_input(self):
        with self.assertRaises(TypeError):
            render_report(itr1_draft().model_dump())


if __name__ == "__main__":
    unittest.main()
