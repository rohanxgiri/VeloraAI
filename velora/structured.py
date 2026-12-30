"""Deterministic field extraction with evidence and explicit uncertainty."""

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from .pdf_ingest import PERIOD, assessment_year

AMOUNT = re.compile(r"^(?:INR\s*|Rs\.?\s*|₹\s*)?([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:/-)?$", re.I)
GROUPED = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})")
YEAR_VALUE = re.compile(r"(20\d{2})\s*[-–/]\s*(20\d{2}|\d{2})")
PAN = re.compile(r"[A-Z]{5}[0-9]{4}[A-Z]")
TAN = re.compile(r"[A-Z]{4}[0-9]{5}[A-Z]")
MONEY = frozenset({
    "gross_salary", "taxable_salary", "standard_deduction", "other_deductions", "interest_income",
    "tds", "tcs", "tax_credits", "turnover", "professional_receipts", "amount_paid",
    "opening_balance", "closing_balance", "total_income",
    "advance_tax", "self_assessment_tax", "ais_modified_salary", "ais_modified_interest", "ais_modified_tds",
})

ALIASES = {
    "taxpayer_name": ("taxpayer name", "name of employee", "name of deductee", "account holder name"),
    "pan": ("pan", "pan of the employee", "pan of the deductee", "deductee pan", "taxpayer pan"),
    "document_reference": ("certificate number", "certificate no.", "statement reference", "acknowledgement number"),
    "deductor_name": ("deductor name", "name of deductor"),
    "employer_name": ("employer name", "name of employer"),
    "tan": ("tan", "tan of employer", "tan of deductor"),
    "bank_name": ("bank name", "name of bank"),
    "account_reference": ("account number", "account reference", "masked account number", "account no."),
    "gross_salary": ("gross salary",),
    "taxable_salary": ("taxable salary", "income chargeable under the head salaries"),
    "standard_deduction": ("standard deduction", "standard deduction under section 16(ia)"),
    "other_deductions": ("total chapter vi-a deductions", "total deductions under chapter vi-a"),
    "interest_income": ("interest income", "total interest", "interest paid", "gross interest"),
    "tds": ("tax deducted at source", "total tax deducted", "tds", "total tds"),
    "tax_credits": ("total tax credits", "total tax credit"),
    "tcs": ("tax collected at source", "tcs amount"),
    "amount_paid": ("amount paid or credited", "total amount paid or credited"),
    "turnover": ("gross turnover", "total turnover"),
    "professional_receipts": ("gross professional receipts", "total professional receipts"),
    "opening_balance": ("opening balance",),
    "closing_balance": ("closing balance",),
    "total_income": ("total income",),
    "advance_tax": ("advance tax", "advance tax paid"),
    "self_assessment_tax": ("self assessment tax", "self-assessment tax", "self assessment tax paid"),
    "reporting_period": ("reporting period", "reporting quarter"),
    "event_reference": ("transaction reference", "tds entry reference", "payment reference",
                        "challan identification number"),
    "payment_date": ("payment date", "challan date"),
    "business_reference": ("business reference", "business identifier"),
    "ais_reported_salary": ("reported salary",),
    "ais_reported_interest": ("reported interest",),
    "ais_reported_tds": ("reported tds",),
    "ais_modified_salary": ("modified salary",),
    "ais_modified_interest": ("modified interest",),
    "ais_modified_tds": ("modified tds",),
    "ais_feedback": ("ais feedback", "taxpayer feedback"),
}
MONEY = MONEY | {"ais_reported_salary", "ais_reported_interest", "ais_reported_tds"}


class Source(BaseModel):
    document_id: str
    page: int
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    method: str
    box: list[float] | None = None
    space: str | None = None
    engine_score: float | None = None


class EvidenceField(BaseModel):
    value: str | None = None
    validation_status: Literal["MISSING", "VALID", "UNCERTAIN", "CONFLICT"] = "MISSING"
    verification_status: Literal["UNVERIFIED", "CONFIRMED", "CORRECTED", "REJECTED"] = "UNVERIFIED"
    reason: str | None = "LABEL_NOT_FOUND"
    sources: list[Source] = Field(default_factory=list)


class CommonFields(BaseModel):
    taxpayer_name: EvidenceField = Field(default_factory=EvidenceField)
    pan: EvidenceField = Field(default_factory=EvidenceField)
    document_reference: EvidenceField = Field(default_factory=EvidenceField)
    assessment_year: EvidenceField = Field(default_factory=EvidenceField)
    financial_year: EvidenceField = Field(default_factory=EvidenceField)
    reporting_period: EvidenceField
    event_reference: EvidenceField


class Form16Fields(CommonFields):
    employer_name: EvidenceField
    tan: EvidenceField
    gross_salary: EvidenceField
    taxable_salary: EvidenceField
    standard_deduction: EvidenceField
    other_deductions: EvidenceField
    tds: EvidenceField


class Form16AFields(CommonFields):
    deductor_name: EvidenceField
    tan: EvidenceField
    amount_paid: EvidenceField
    tds: EvidenceField


class Form26ASFields(CommonFields):
    deductor_name: EvidenceField
    tan: EvidenceField
    tds: EvidenceField
    tax_credits: EvidenceField
    tcs: EvidenceField
    advance_tax: EvidenceField
    self_assessment_tax: EvidenceField
    payment_date: EvidenceField


class AisFields(CommonFields):
    gross_salary: EvidenceField
    interest_income: EvidenceField
    tds: EvidenceField
    employer_name: EvidenceField
    deductor_name: EvidenceField
    tan: EvidenceField
    bank_name: EvidenceField
    account_reference: EvidenceField
    ais_reported_salary: EvidenceField
    ais_reported_interest: EvidenceField
    ais_reported_tds: EvidenceField
    ais_modified_salary: EvidenceField
    ais_modified_interest: EvidenceField
    ais_modified_tds: EvidenceField
    ais_feedback: EvidenceField


class BankStatementFields(CommonFields):
    bank_name: EvidenceField
    account_reference: EvidenceField
    opening_balance: EvidenceField
    closing_balance: EvidenceField


class InterestCertificateFields(CommonFields):
    bank_name: EvidenceField
    account_reference: EvidenceField
    interest_income: EvidenceField
    tds: EvidenceField


class PriorItrFields(CommonFields):
    total_income: EvidenceField
    gross_salary: EvidenceField
    interest_income: EvidenceField
    tax_credits: EvidenceField
    turnover: EvidenceField


class TurnoverFields(CommonFields):
    turnover: EvidenceField
    professional_receipts: EvidenceField
    business_reference: EvidenceField


SCHEMAS = {
    "FORM_16": Form16Fields, "FORM_16A": Form16AFields, "FORM_26AS": Form26ASFields, "AIS": AisFields,
    "BANK_STATEMENT": BankStatementFields, "INTEREST_CERTIFICATE": InterestCertificateFields,
    "PRIOR_ITR": PriorItrFields, "TURNOVER_SUMMARY": TurnoverFields,
    "CA_APPROVED_SALARY_SUMMARY": Form16Fields, "CA_APPROVED_INTEREST_SUMMARY": InterestCertificateFields,
    "CA_APPROVED_TAX_INFORMATION": AisFields, "CA_APPROVED_TAX_CREDIT_SUMMARY": Form26ASFields,
    "CA_APPROVED_TURNOVER_SUMMARY": TurnoverFields,
}
LABELS = {label: name for name, aliases in ALIASES.items() for label in aliases}
COMPACT_LABELS = {label.replace(" ", ""): name for label, name in LABELS.items()}
LABEL_LINE = re.compile(r"(?m)^[ \t]*([^:\n]{1,90}?)[ \t]*:[ \t]*([^\n]*)")


def normalize_value(name: str, raw: str) -> str | None:
    text = raw.strip()
    if not text or len(text) > 200 or text.casefold() in {"n/a", "na", "-", "unknown", "not available"}:
        return None
    if name in MONEY:
        match = AMOUNT.fullmatch(text)
        if not match:
            return None
        digits = match[1]
        integral = digits.split(".")[0]
        if len(integral.replace(",", "")) > 14 or ("," in integral and not GROUPED.fullmatch(integral)):
            return None
        return format(Decimal(digits.replace(",", "")).quantize(Decimal(".01")), "f")
    if name in {"assessment_year", "financial_year"}:
        match = YEAR_VALUE.fullmatch(text)
        if match and match[2] in {str(int(match[1]) + 1), f"{(int(match[1]) + 1) % 100:02d}"}:
            return assessment_year(int(match[1]))
        return None
    if name in {"pan", "tan"}:
        upper = text.upper()
        pattern = PAN if name == "pan" else TAN
        return upper if pattern.fullmatch(upper) else None
    if name == "reporting_period":
        period = " ".join(text.upper().split())
        aliases = {"FULL YEAR": "ANNUAL", "FULL FINANCIAL YEAR": "ANNUAL",
                   **{f"QUARTER {number}": f"Q{number}" for number in range(1, 5)}}
        period = aliases.get(period, period)
        return period if period in {"ANNUAL", "Q1", "Q2", "Q3", "Q4", "EVENT"} else None
    if name == "payment_date":
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            return None
    return " ".join(text.split())


def source_for(document_id: str, page: dict, match: re.Match) -> Source:
    end = match.end()
    region = next((candidate for candidate in page.get("regions", [])
                   if candidate["start"] <= end - 1 < candidate["end"]), {})
    return Source(document_id=document_id, page=page["page"], quote=match.group()[:500],
                  start=match.start(), end=min(end, match.start() + 500),
                  method=region.get("method", page.get("method", "NATIVE")),
                  box=region.get("box"), space=region.get("space"), engine_score=region.get("score"))


def extract_fields(document_id: str, kind: str, pages: list[dict]) -> dict:
    schema = SCHEMAS.get(kind)
    if schema is None:
        return {}
    hits: dict[str, list[tuple[str | None, Source]]] = {key: [] for key in schema.model_fields}
    for page in pages:
        text = page["text"] or ""
        for match in PERIOD.finditer(text):
            name = "financial_year" if match[1].lower().startswith("f") else "assessment_year"
            hits[name].append((normalize_value(name, f"{match[2]}-{match[3]}"), source_for(document_id, page, match)))
        for match in LABEL_LINE.finditer(text):
            label = " ".join(match[1].casefold().split())
            name = LABELS.get(label)
            if name is None and page.get("method") in {"OCR", "NATIVE_AND_OCR"}:
                name = COMPACT_LABELS.get(label.replace(" ", ""))
            if name in hits:
                hits[name].append((normalize_value(name, match[2]), source_for(document_id, page, match)))

    fields = {key: resolve_field(values) for key, values in hits.items()}
    return schema.model_validate(fields).model_dump(mode="json")


def resolve_field(hits: list[tuple[str | None, Source]]) -> EvidenceField:
    if not hits:
        return EvidenceField()
    values = {value for value, _ in hits if value is not None}
    sources = [source for _, source in hits[:20]]
    if len(values) > 1:
        return EvidenceField(validation_status="CONFLICT", sources=sources, reason="COMPETING_VALUES")
    if any(value is None for value, _ in hits):
        return EvidenceField(validation_status="UNCERTAIN", sources=sources, reason="INVALID_OR_EMPTY_LABEL_VALUE")
    if all(source.engine_score is not None and source.engine_score < 0.85 for _, source in hits):
        return EvidenceField(validation_status="UNCERTAIN", sources=sources, reason="LOW_OCR_SCORE")
    return EvidenceField(value=next(iter(values)), validation_status="VALID", sources=sources, reason=None)


def unresolved_fields(fields: dict) -> list[str]:
    return sorted(key for key, evidence in fields.items()
                  if evidence["verification_status"] == "UNVERIFIED"
                  and evidence["validation_status"] in {"UNCERTAIN", "CONFLICT"})


def document_fields(document, *, kind: str | None = None) -> dict:
    kind = kind or document.kind
    current = document.processing.get("fields", {}) if kind == document.kind else {}
    if SCHEMAS.get(kind) is None or SCHEMAS[kind].model_fields.keys() <= current.keys():
        return dict(current)
    return extract_fields(document.id, kind, document.pages) | current
