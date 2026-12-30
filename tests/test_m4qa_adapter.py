"""Proposed adapter from Codex's stored M4 draft record to the standalone report contract."""

import unittest
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import ValidationError

from velora_qa.report import render_report
from velora_qa.report.adapter import from_velora_draft
from test_m4qa_report import text_of

WHEN = datetime(2026, 12, 30, tzinfo=timezone.utc)
SUPPORTED = (("NEW-06", {}), ("LATE-01", {}), ("INTEREST-REFUND-01", {}), ("44ADA-01", {}),
             ("44AD-01", {"profit_at_6_percent": "1440000", "profit_at_8_percent": "80000"}))
EVENT = {"id": "evt", "actor_id": "qa-ca", "created_at": "2026-12-30T10:00:00Z"}


def state(**changes):
    return {"status": "AWAITING_CA_REVIEW", "stale": False, "acknowledged_findings": {}, "approval": None,
            "finalization": None} | changes


def finalized(**changes):
    return state(status="FINALIZED", approval=EVENT | {"action": "APPROVE"},
                 finalization=EVENT | {"action": "FINALIZE"}, **changes)


class AdapterOnCodexDrafts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from m4qa_codex_bridge import available, build
        if not available():
            raise unittest.SkipTest("velora.return_mapping or the official schemas are unavailable")
        from m4qa_support import cases
        index = {c["id"]: c for c in cases()}
        cls.records = {cid: build(index[cid], business_changes=biz or None)[0] for cid, biz in SUPPORTED}

    def adapt(self, cid, st):
        return from_velora_draft(self.records[cid], st, draft_version=3, report_id=f"qa-{cid}", generated_at=WHEN)

    def test_every_supported_draft_renders_with_amounts_copied_exactly(self):
        for cid, record in self.records.items():
            with self.subTest(case=cid):
                report = self.adapt(cid, state())
                fields = record["fields"]
                self.assertEqual(report.outcome.tax_payable, Decimal(fields["tax_payable"]["value"]))
                self.assertEqual(report.outcome.refund, Decimal(fields["refund"]["value"]))
                by_label = {line.label: line.amount for line in report.lines()}
                for field in fields.values():
                    if field["label"] in by_label:
                        expected = None if field["value"] is None else Decimal(field["value"])
                        self.assertEqual(by_label[field["label"]], expected, field["key"])
                self.assertEqual(report.meta.status, "DRAFT")
                self.assertEqual(report.meta.computation_version, record["versions"]["computation_version"])
                self.assertEqual(report.return_form, record["form"])
                self.assertEqual(report.presumptive is not None, record["form"] == "ITR-4")
                pages, _ = text_of(render_report(report))
                self.assertIn("DRAFT", pages[0])

    def test_contact_and_bank_fields_never_reach_the_report(self):
        for cid, record in self.records.items():
            with self.subTest(case=cid):
                pages, _ = text_of(render_report(self.adapt(cid, state())))
                text = "\n".join(pages)
                for key in ("mobile", "email", "pin_code", "address", "bank_account", "ifsc"):
                    field = record["fields"].get(key)
                    if field and field["value"] and len(str(field["value"])) > 3:
                        self.assertNotIn(str(field["value"]), text, key)
                self.assertNotIn(record["fields"]["pan"]["value"], text)

    def test_current_finalized_draft_is_final(self):
        report = self.adapt("44AD-01", finalized())
        self.assertEqual(report.meta.status, "FINAL")
        self.assertEqual(report.review.status, "FINALIZED")
        pages, meta = text_of(render_report(report))
        self.assertNotIn("DRAFT", "\n".join(pages) + meta["watermark"])

    def test_stale_finalized_draft_is_downgraded_to_a_superseded_draft(self):
        report = self.adapt("44AD-01", finalized(stale=True))
        self.assertEqual(report.meta.status, "DRAFT")
        self.assertEqual(report.review.status, "STALE")
        self.assertTrue(all(item.status == "SUPERSEDED" for item in report.evidence))
        self.assertIn("superseded", report.limitations[0])

    def test_final_gate_still_applies_to_adapted_records(self):
        record = self.records["44AD-01"]
        blocked = record | {"validation": record["validation"] | {"findings": record["validation"]["findings"] + [
            {"id": "qa_block", "severity": "BLOCKING", "message": "Synthetic blocker"}]}}
        with self.assertRaises(ValidationError):
            from_velora_draft(blocked, finalized(), draft_version=3, report_id="qa", generated_at=WHEN)
        warned = record | {"validation": record["validation"] | {"findings": record["validation"]["findings"] + [
            {"id": "qa_review", "severity": "REVIEW", "message": "Synthetic review"}]}}
        with self.assertRaises(ValidationError):
            from_velora_draft(warned, finalized(), draft_version=3, report_id="qa", generated_at=WHEN)
        report = from_velora_draft(warned, finalized(acknowledged_findings={"qa_review": "evt"}), draft_version=3,
                                   report_id="qa", generated_at=WHEN)
        self.assertEqual(report.meta.status, "FINAL")

    def test_missing_amount_is_shown_as_unknown_not_zero(self):
        record = self.records["NEW-06"]
        fields = dict(record["fields"])
        fields["cess"] = fields["cess"] | {"value": None, "state": "MISSING"}
        report = from_velora_draft(record | {"fields": fields}, state(), draft_version=1, report_id="qa",
                                   generated_at=WHEN)
        line = next(item for item in report.tax if item.label == fields["cess"]["label"])
        self.assertIsNone(line.amount)
        self.assertIn("Not available", "\n".join(text_of(render_report(report))[0]))
        with self.assertRaises(ValidationError):
            from_velora_draft(record | {"fields": fields}, finalized(), draft_version=1, report_id="qa",
                              generated_at=WHEN)


if __name__ == "__main__":
    unittest.main()
