"""Synthetic sample reports. Every amount is copied from a hand-worked fixture in
``velora_qa/fixtures/independent_cases_ay2026_27.json`` (case id noted); none is computed here.

    python -m velora_qa.report.samples OUTPUT_DIR
"""

from __future__ import annotations

import sys
from pathlib import Path

from .contract import ReportInput
from .render import write_report

CITATIONS = [
    {"citation_id": "C-FA25", "title": "Finance Act, 2025", "reference": "First Schedule Part I; Section 115BAC(1A) rates",
     "version_or_date": "AY 2026-27"},
    {"citation_id": "C-87A", "title": "Income-tax Act, 1961", "reference": "Section 87A rebate and marginal relief",
     "version_or_date": "as amended by Finance Act, 2025"},
    {"citation_id": "C-288", "title": "Income-tax Act, 1961", "reference": "Sections 288A and 288B rounding",
     "version_or_date": "AY 2026-27"},
    {"citation_id": "C-234", "title": "Income-tax Act, 1961; Income-tax Rules", "reference": "Sections 234A, 234B, 234C, 234F; Rule 119A",
     "version_or_date": "AY 2026-27"},
    {"citation_id": "C-44AD", "title": "Income-tax Act, 1961", "reference": "Section 44AD(1) and proviso (cash receipts not above 5%)",
     "version_or_date": "AY 2026-27"},
    {"citation_id": "C-ITR1", "title": "CBDT ITR-1 AY 2026-27", "reference": "JSON schema v1.1 and validation rules v1.0",
     "version_or_date": "schema 30-Jun-2026; rules 15-May-2026"},
    {"citation_id": "C-ITR4", "title": "CBDT ITR-4 AY 2026-27", "reference": "JSON schema v1.1 and validation rules v1.0",
     "version_or_date": "schema 30-Jun-2026; rules 15-May-2026"},
]
LIMITS = ["Prepared from CA-verified synthetic evidence for demonstration only.",
          "Not checked by the official e-filing utility. Field-level rounding may differ by up to INR 10 (see M4 handoff, D1)."]
TAXPAYER = {"display_name": "Synthetic Taxpayer A", "pan": "ZZZPZ9999Z", "assessment_year": "2026-27",
            "taxpayer_type": "INDIVIDUAL", "residential_status": "RESIDENT_ORDINARILY_RESIDENT", "age_category": "UNDER_60"}


def itr1_draft() -> ReportInput:  # fixture LATE-01
    return ReportInput.model_validate({
        "meta": {"report_id": "SAMPLE-ITR1-D2", "status": "DRAFT", "draft_version": 2, "supersedes_draft_version": 1,
                 "generated_at": "2026-12-30T10:00:00", "ruleset_version": "ay2026-27-m3-v2", "computation_version": 3,
                 "mapping_version": "proposed-ay2026-27-itr1-v0", "official_schema": "ITR-1 JSON schema v1.1 (30-Jun-2026)"},
        "taxpayer": TAXPAYER, "return_form": "ITR-1", "regime": "NEW", "regime_basis": "default regime; belated return",
        "filing_due_date": "2026-07-31",
        "income": [
            {"label": "Gross salary (Section 17(1))", "amount": "1375000", "evidence_refs": ["E1"]},
            {"label": "Standard deduction (Section 16(ia))", "amount": "75000", "citation_ids": ["C-FA25"]},
            {"label": "Income chargeable under the head Salaries", "amount": "1300000", "emphasis": True},
            {"label": "Gross total income", "amount": "1300000", "emphasis": True},
        ],
        "deductions": [{"label": "Chapter VI-A deductions", "amount": "0",
                        "note": "Not available under Section 115BAC for the claimed sections."},
                       {"label": "Total income (Section 288A)", "amount": "1300000", "emphasis": True, "citation_ids": ["C-288"]}],
        "tax": [
            {"label": "Tax on total income", "amount": "75000", "citation_ids": ["C-FA25"]},
            {"label": "Rebate under Section 87A", "amount": "0", "citation_ids": ["C-87A"], "note": "Total income above INR 12 lakh; no marginal relief."},
            {"label": "Health and education cess (4%)", "amount": "3000"},
            {"label": "Tax liability", "amount": "78000", "emphasis": True},
            {"label": "Interest under Section 234A", "amount": "900", "citation_ids": ["C-234"], "note": "5 months on INR 18,000"},
            {"label": "Interest under Section 234B", "amount": "1620", "citation_ids": ["C-234"], "note": "9 months on INR 18,000"},
            {"label": "Interest under Section 234C", "amount": "909", "citation_ids": ["C-234"]},
            {"label": "Fee under Section 234F", "amount": "5000", "citation_ids": ["C-234"]},
            {"label": "Tax, interest and fee", "amount": "86429", "emphasis": True},
        ],
        "payments": [{"label": "TDS on salary", "amount": "60000", "evidence_refs": ["E1", "E2"]},
                     {"label": "Advance tax", "amount": "0", "evidence_refs": ["E2"]},
                     {"label": "Self-assessment tax", "amount": "0", "note": "Pay before filing the belated return."}],
        "outcome": {"tax_payable": "26430", "refund": "0"},
        "findings": [
            {"code": "BELATED_RETURN", "severity": "WARNING", "message": "Filed after the Section 139(1) due date. Old regime is unavailable and Section 234F applies.",
             "rule_ref": "C-234"},
            {"code": "SELF_ASSESSMENT_TAX", "severity": "INFO", "message": "Record the self-assessment challan after payment and regenerate the draft."},
        ],
        "evidence": [
            {"ref_id": "E1", "document_label": "Form 16 Part B (employer 1)", "document_type": "FORM_16", "revision": 2, "page": 1, "status": "CA_VERIFIED"},
            {"ref_id": "E2", "document_label": "Form 26AS / AIS extract", "document_type": "FORM_26AS", "revision": 1, "page": 2, "status": "CA_VERIFIED"},
        ],
        "citations": [c for c in CITATIONS if c["citation_id"] in {"C-FA25", "C-87A", "C-288", "C-234", "C-ITR1"}],
        "review": {"status": "AWAITING_CA_REVIEW"},
        "limitations": LIMITS,
    })


def itr4_final() -> ReportInput:  # fixture 44AD-01
    return ReportInput.model_validate({
        "meta": {"report_id": "SAMPLE-ITR4-F1", "status": "FINAL", "draft_version": 4, "generated_at": "2026-08-12T16:30:00",
                 "ruleset_version": "ay2026-27-m3-v2", "computation_version": 5, "mapping_version": "proposed-ay2026-27-itr4-v0",
                 "official_schema": "ITR-4 JSON schema v1.1 (30-Jun-2026)"},
        "taxpayer": TAXPAYER | {"display_name": "Synthetic Trader B"}, "return_form": "ITR-4", "regime": "NEW",
        "regime_basis": "default regime; no Form 10-IEA", "filing_due_date": "2026-08-31",
        "presumptive": {"scheme": "44AD", "lines": [
            {"label": "Receipts by account-payee cheque, draft or prescribed electronic mode before the due date (E1a)", "amount": "24000000", "evidence_refs": ["E3"]},
            {"label": "Receipts in cash (E1b)", "amount": "1000000", "evidence_refs": ["E3"]},
            {"label": "Receipts by any other mode (E1c)", "amount": "0"},
            {"label": "Gross turnover (E1)", "amount": "25000000", "emphasis": True, "note": "Cash share 4%: INR 3 crore limit applies.", "citation_ids": ["C-44AD"]},
            {"label": "Presumptive income at 6% of E1a (E2a)", "amount": "1440000"},
            {"label": "Presumptive income at 8% of E1b + E1c (E2b)", "amount": "80000"},
            {"label": "Presumptive income under Section 44AD (E2)", "amount": "1520000", "emphasis": True},
        ]},
        "income": [{"label": "Profits and gains of business (Section 44AD)", "amount": "1520000"},
                   {"label": "Gross total income", "amount": "1520000", "emphasis": True}],
        "deductions": [{"label": "Total income (Section 288A)", "amount": "1520000", "emphasis": True, "citation_ids": ["C-288"]}],
        "tax": [{"label": "Tax on total income", "amount": "108000", "citation_ids": ["C-FA25"]},
                {"label": "Rebate under Section 87A", "amount": "0", "citation_ids": ["C-87A"]},
                {"label": "Health and education cess (4%)", "amount": "4320"},
                {"label": "Tax liability", "amount": "112320", "emphasis": True},
                {"label": "Interest under Section 234B", "amount": "0", "citation_ids": ["C-234"], "note": "Advance tax paid is 90% of assessed tax."},
                {"label": "Interest under Section 234C", "amount": "112", "citation_ids": ["C-234"], "note": "Single instalment for presumptive income."},
                {"label": "Tax and interest", "amount": "112432", "emphasis": True}],
        "payments": [{"label": "Advance tax (15 Mar 2026)", "amount": "101088", "evidence_refs": ["E4"]},
                     {"label": "TDS", "amount": "0", "evidence_refs": ["E4"]}],
        "outcome": {"tax_payable": "11340", "refund": "0"},
        "findings": [{"code": "BOOKS_NOT_MAINTAINED", "severity": "WARNING", "message": "Financial particulars are reported from the receipt ledger and bank statements.",
                      "acknowledged_by_ca": True}],
        "evidence": [
            {"ref_id": "E3", "document_label": "Receipt ledger FY 2025-26", "document_type": "TURNOVER_SUMMARY", "revision": 3, "status": "CA_VERIFIED"},
            {"ref_id": "E4", "document_label": "Form 26AS / AIS extract", "document_type": "FORM_26AS", "revision": 1, "page": 1, "status": "CA_VERIFIED"},
        ],
        "citations": [c for c in CITATIONS if c["citation_id"] in {"C-FA25", "C-87A", "C-288", "C-234", "C-44AD", "C-ITR4"}],
        "review": {"status": "APPROVED", "reviewer_label": "Assigned CA (synthetic)", "reviewed_at": "2026-08-12T16:05:00",
                   "decision_note": "Receipt classification checked against bank statements.", "approved_computation_version": 5},
        "limitations": LIMITS,
    })


def itr1_blocked() -> ReportInput:
    return ReportInput.model_validate({
        "meta": {"report_id": "SAMPLE-ITR1-BLOCKED", "status": "DRAFT", "draft_version": 1, "generated_at": "2026-12-30T10:05:00",
                 "ruleset_version": "ay2026-27-m3-v2"},
        "taxpayer": TAXPAYER | {"display_name": "Synthetic Taxpayer C"}, "return_form": "ITR-1", "regime": "NEW",
        "filing_due_date": "2026-07-31",
        "income": [{"label": "Gross salary (Section 17(1))", "amount": "900000", "evidence_refs": ["E5"]},
                   {"label": "Interest from savings and deposits", "amount": None, "note": "Bank certificate pending."}],
        "tax": [{"label": "Tax on total income", "amount": None}, {"label": "Tax liability", "amount": None}],
        "payments": [{"label": "TDS on salary", "amount": None, "note": "Form 26AS not yet reconciled."}],
        "outcome": {"tax_payable": None, "refund": None},
        "findings": [
            {"code": "EVIDENCE_INTEREST", "severity": "BLOCKING", "message": "Supply or verify evidence for bank interest."},
            {"code": "CREDIT_TDS", "severity": "BLOCKING", "message": "Confirm tax credit completeness and evidence for TDS."},
        ],
        "evidence": [{"ref_id": "E5", "document_label": "Form 16 Part B (employer 1)", "document_type": "FORM_16", "revision": 1, "status": "PENDING"}],
        "review": {"status": "STALE"},
        "limitations": LIMITS,
    })


SAMPLES = {"sample_itr1_draft.pdf": itr1_draft, "sample_itr4_final.pdf": itr4_final, "sample_itr1_blocked.pdf": itr1_blocked}


def main(argv: list[str]) -> int:
    out = Path(argv[1] if len(argv) > 1 else "docs/m4_samples")
    out.mkdir(parents=True, exist_ok=True)
    for name, build in SAMPLES.items():
        print(write_report(build(), out / name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
