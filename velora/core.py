"""Prototype evidence policy and CA review routing; NOT statutory document requirements."""
from dataclasses import dataclass, asdict
from hashlib import sha256
from typing import Literal
import re

AY = "2026-27"

@dataclass(frozen=True)
class Profile:
    case_id: str
    target_form: Literal["ITR-1", "ITR-4"]
    salary: bool | None
    interest: bool | None
    tax_credits: bool | None
    business: bool | None
    assessment_year: str = AY

@dataclass(frozen=True)
class Document:
    id: str
    kind: str
    status: Literal["NEEDS_REVIEW", "CA_VERIFIED", "FAILED", "REJECTED"]
    assessment_year: str | None
    reason: str = ""

# Proposed CA office evidence policy; must be configured/approved by firm.
# It is NOT a universal legal requirement to upload these documents.
EVIDENCE = {
    "tax_information": ("AIS", "CA_APPROVED_TAX_INFORMATION"),
    "salary": ("FORM_16", "CA_APPROVED_SALARY_SUMMARY"),
    "interest": ("INTEREST_CERTIFICATE", "CA_APPROVED_INTEREST_SUMMARY"),
    "tax_credits": ("FORM_26AS", "CA_APPROVED_TAX_CREDIT_SUMMARY"),
    "business_turnover": ("TURNOVER_SUMMARY", "CA_APPROVED_TURNOVER_SUMMARY"),
}
LABELS = {
    "tax_information": "AIS or CA-approved equivalent tax information",
    "salary": "Form 16 or CA-approved salary summary",
    "interest": "Interest certificate or CA-approved interest summary",
    "tax_credits": "Form 26AS or CA-approved tax credit summary",
    "business_turnover": "Business/professional turnover summary approved by CA",
}
# Native PDF baseline: explicit textual markers only. Every detected type is unverified.
PATTERNS = [
    ("FORM_16A", r"(?im)^\s*form\s*(?:no\.?\s*)?16\s*a\b"),
    ("FORM_16", r"(?im)^\s*form\s*(?:no\.?\s*)?16\b(?![ \t]*a\b)"),
    ("FORM_26AS", r"(?im)^\s*(?:form\s*(?:no\.?\s*)?26\s*as|annual tax credit statement)\b"),
    ("AIS", r"(?im)^\s*(?:AIS\s*[-:]\s*)?annual[ \t]*information[ \t]*statement\b"),
    ("INTEREST_CERTIFICATE", r"(?im)^\s*(?:bank[ \t]+)?interest[ \t]*(?:income[ \t]+)?certificate\b"),
    ("BANK_STATEMENT", r"(?im)^\s*bank[ \t]*statement\b"),
    ("TURNOVER_SUMMARY", r"(?im)^\s*(?:business[ \t]*|professional[ \t]*)?turnover[ \t]*summary\b"),
    ("PRIOR_ITR", r"(?im)^\s*(?:prior itr|(?:indian )?income[- ]tax return acknowledgement|itr[- ]?v|form[ \t]+itr[ \t]*[-–]?[ \t]*[1-7])\b"),
]
def classify_text(doc_id: str, text: str) -> Document:
    if not text.strip():
        return Document(doc_id, "UNKNOWN", "FAILED", None, "No usable native text; OCR or CA review required.")
    matches = {kind for kind, pat in PATTERNS if re.search(pat, text)}
    year_hits = set(re.findall(r"(?i)assessment\s+year\s*[:\-]?\s*(20\d{2})\s*[-–/]\s*(\d{2})\b", text))
    year = "-".join(next(iter(year_hits))) if len(year_hits) == 1 else None
    if len(matches) != 1:
        return Document(doc_id, "UNKNOWN", "NEEDS_REVIEW", year, "Ambiguous or unsupported document type; CA classification required.")
    return Document(doc_id, next(iter(matches)), "NEEDS_REVIEW", year, "Native-text classification only; CA must verify type, period and fields.")

def analyze(profile: Profile, documents: list[Document], *, tax_information_required: bool = True) -> dict:
    findings: dict[str, dict] = {}
    def issue(code: str, key: str, recipient: list[str], message: str):
        stable_id = sha256(f"{profile.case_id}:{profile.assessment_year}:{code}:{key}".encode()).hexdigest()[:20]
        findings[stable_id] = {"id": stable_id, "code": code, "key": key, "recipients": recipient, "message": message}
    if profile.assessment_year != AY or profile.target_form not in {"ITR-1", "ITR-4"}:
        issue("UNSUPPORTED_CASE", "scope", ["CA"], "Assessment year or requested form is outside this prototype.")
    if profile.target_form == "ITR-1" and profile.business is True:
        issue("ELIGIBILITY_REVIEW", "business", ["CA"], "Business income disclosed; do not prepare ITR-1 automatically.")
    if profile.target_form == "ITR-4" and profile.business is not True:
        issue("ELIGIBILITY_REVIEW", "business", ["CA"], "Confirm eligible presumptive business/professional income before ITR-4 preparation.")
    for name in ("salary", "interest", "tax_credits", "business"):
        if getattr(profile, name) is None:
            issue("MISSING_INFORMATION", name, ["CLIENT", "CA"], f"Confirm whether {name.replace('_',' ')} applies; missing is not zero.")
    needed = ["tax_information"] if tax_information_required else []
    if profile.salary: needed.append("salary")
    if profile.interest: needed.append("interest")
    if profile.tax_credits: needed.append("tax_credits")
    if profile.target_form == "ITR-4" and profile.business: needed.append("business_turnover")
    for doc in documents:
        if doc.status != "REJECTED" and (doc.status != "CA_VERIFIED" or doc.kind == "UNKNOWN" or doc.assessment_year != profile.assessment_year):
            issue("CA_REVIEW_REQUIRED", doc.id, ["CA"], doc.reason or "Verify document identity, assessment year and extracted fields.")
    checklist = []
    for key in needed:
        matches = [d for d in documents if d.kind in EVIDENCE[key] and d.status in {"NEEDS_REVIEW", "CA_VERIFIED"} and d.assessment_year in {None, profile.assessment_year}]
        valid = [d for d in matches if d.status == "CA_VERIFIED" and d.assessment_year == profile.assessment_year]
        if valid:
            state = "VERIFIED"
        elif matches:
            state = "NEEDS_REVIEW"
            issue("EVIDENCE_REVIEW_REQUIRED", key, ["CA"], f"Verify: {LABELS[key]}.")
        else:
            state = "MISSING"
            issue("MISSING_EVIDENCE", key, ["CLIENT", "CA"], f"Please supply {LABELS[key]} or discuss an acceptable alternative with the CA.")
        checklist.append({"key": key, "label": LABELS[key], "status": state, "candidate_document_ids": [d.id for d in matches]})
    return {
        "case_id": profile.case_id, "assessment_year": profile.assessment_year,
        "target_form": profile.target_form, "checklist": checklist, "documents": [asdict(d) for d in documents],
        "notifications": list(findings.values()),
        "readiness": "BLOCKED" if findings else "EVIDENCE_READY_FOR_CA",
        "finalization_allowed": False,  # eligibility, reconciliation & full calculation gates not implemented here
        "disclaimer": "Prototype office evidence policy, not statutory upload requirements. No live notifications sent; CA approval and full tax validation still required."
    }
