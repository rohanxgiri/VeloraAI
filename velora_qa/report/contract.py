"""Standalone, typed input contract for the AY 2026-27 return summary report.

Deliberately independent of Velora's database rows and API models: an integration layer maps
an approved computation and return draft into ``ReportInput``. The contract carries only values
that were computed and approved upstream; the renderer never derives, totals or estimates an
amount. ``None`` means "not known" and is printed as "Not available", never as zero.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

_AMOUNT = re.compile(r"^-?(0|[1-9][0-9]{0,11})(\.[0-9]{1,2})?$")
CONTRACT_VERSION = "velora-return-report/1"


def _exact_money(value):
    if value is None:
        return None
    if isinstance(value, (bool, float)):
        raise ValueError("amounts must be decimal strings, integers or Decimals, never floats or booleans")
    text = format(value, "f") if isinstance(value, Decimal) else str(value).strip()
    if not _AMOUNT.fullmatch(text):
        raise ValueError("amount must be an exact INR value with at most two decimal places")
    return Decimal(text)


Money = Annotated[Decimal | None, BeforeValidator(_exact_money)]
Text = Annotated[str, Field(min_length=1, max_length=300)]
RefId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class ReportMeta(Strict):
    contract_version: Literal["velora-return-report/1"] = CONTRACT_VERSION
    report_id: RefId
    status: Literal["DRAFT", "FINAL"]
    draft_version: int = Field(ge=1)
    generated_at: datetime  # supplied by the caller so identical inputs produce identical PDFs
    ruleset_version: Text
    computation_version: int | None = Field(default=None, ge=1)
    mapping_version: Text | None = None
    official_schema: Text | None = None  # e.g. "ITR-1 JSON schema v1.1 (30-Jun-2026)"
    supersedes_draft_version: int | None = Field(default=None, ge=1)


class Taxpayer(Strict):
    display_name: Text
    pan: Annotated[str, Field(pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")]
    assessment_year: Literal["2026-27"]
    financial_year: Literal["2025-26"] = "2025-26"
    taxpayer_type: Literal["INDIVIDUAL", "HUF", "RESIDENT_NON_LLP_FIRM"]
    residential_status: Literal["RESIDENT_ORDINARILY_RESIDENT"]
    age_category: Literal["UNDER_60", "60_TO_79", "80_PLUS"] | None = None
    show_full_pan: bool = False  # default masks the PAN on every page


class Line(Strict):
    label: Text
    amount: Money
    note: Annotated[str, Field(max_length=300)] | None = None
    evidence_refs: list[RefId] = Field(default_factory=list, max_length=20)
    citation_ids: list[RefId] = Field(default_factory=list, max_length=10)
    emphasis: bool = False  # bold row for a subtotal that was supplied upstream


class Presumptive(Strict):
    scheme: Literal["44AD", "44ADA"]
    lines: list[Line] = Field(min_length=1, max_length=20)


class Outcome(Strict):
    tax_payable: Money
    refund: Money

    @model_validator(mode="after")
    def one_direction(self):
        if self.tax_payable is not None and self.refund is not None and self.tax_payable > 0 and self.refund > 0:
            raise ValueError("a return cannot show both tax payable and a refund")
        for value in (self.tax_payable, self.refund):
            if value is not None and value < 0:
                raise ValueError("payable and refund are non-negative")
        return self


class Finding(Strict):
    code: RefId
    severity: Literal["BLOCKING", "WARNING", "INFO"]
    message: Text
    rule_ref: RefId | None = None
    acknowledged_by_ca: bool = False

    @model_validator(mode="after")
    def blocking_is_not_acknowledgeable(self):
        if self.severity == "BLOCKING" and self.acknowledged_by_ca:
            raise ValueError("a blocking finding must be resolved upstream, not acknowledged")
        return self


class EvidenceRef(Strict):
    ref_id: RefId
    document_label: Text  # a safe label such as "Form 16 (employer 1)", never a file path or account number
    document_type: Text
    revision: int = Field(ge=1)
    page: int | None = Field(default=None, ge=1)
    status: Literal["CA_VERIFIED", "SUPERSEDED", "PENDING"]


class Citation(Strict):
    citation_id: RefId
    title: Text
    reference: Text
    version_or_date: Text
    url: Annotated[str, Field(pattern=r"^https://[^\s]+$", max_length=300)] | None = None


class Review(Strict):
    status: Literal["NOT_REVIEWED", "AWAITING_CA_REVIEW", "CHANGES_REQUESTED", "APPROVED", "FINALIZED", "STALE"]
    reviewer_label: Text | None = None
    reviewed_at: datetime | None = None
    decision_note: Annotated[str, Field(max_length=500)] | None = None
    approved_computation_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def decided_reviews_are_attributed(self):
        if self.status in {"APPROVED", "FINALIZED", "CHANGES_REQUESTED"} and not (
                self.reviewer_label and self.reviewed_at):
            raise ValueError("a recorded CA decision needs a reviewer and a time")
        return self


class ReportInput(Strict):
    meta: ReportMeta
    taxpayer: Taxpayer
    return_form: Literal["ITR-1", "ITR-4"]
    regime: Literal["NEW", "OLD"]
    regime_basis: Annotated[str, Field(max_length=300)] | None = None
    filing_due_date: date
    income: list[Line] = Field(min_length=1, max_length=40)
    presumptive: Presumptive | None = None
    deductions: list[Line] = Field(default_factory=list, max_length=40)
    tax: list[Line] = Field(min_length=1, max_length=40)
    payments: list[Line] = Field(default_factory=list, max_length=40)
    outcome: Outcome
    findings: list[Finding] = Field(default_factory=list, max_length=200)
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=200)
    citations: list[Citation] = Field(default_factory=list, max_length=100)
    review: Review
    limitations: list[Annotated[str, Field(min_length=1, max_length=400)]] = Field(default_factory=list, max_length=20)

    @field_validator("filing_due_date")
    @classmethod
    def supported_due_date(cls, value: date) -> date:
        if value not in (date(2026, 7, 31), date(2026, 8, 31)):
            raise ValueError("only the AY 2026-27 non-audit due dates are supported")
        return value

    def lines(self) -> list[Line]:
        return [*self.income, *(self.presumptive.lines if self.presumptive else []), *self.deductions,
                *self.tax, *self.payments]

    @model_validator(mode="after")
    def consistent(self):
        expected_due = date(2026, 7, 31) if self.return_form == "ITR-1" else date(2026, 8, 31)
        if self.filing_due_date != expected_due:
            raise ValueError(f"{self.return_form} uses the {expected_due.isoformat()} due date")
        if self.return_form == "ITR-1" and (self.presumptive or self.taxpayer.taxpayer_type != "INDIVIDUAL"):
            raise ValueError("ITR-1 is limited to individuals without presumptive income")
        if self.return_form == "ITR-4" and self.presumptive is None:
            raise ValueError("ITR-4 requires the presumptive income section")
        evidence = {item.ref_id for item in self.evidence}
        citations = {item.citation_id for item in self.citations}
        if len(evidence) != len(self.evidence) or len(citations) != len(self.citations):
            raise ValueError("evidence and citation identifiers must be unique")
        for line in self.lines():
            if missing := set(line.evidence_refs) - evidence:
                raise ValueError(f"unknown evidence reference {sorted(missing)[0]}")
            if missing := set(line.citation_ids) - citations:
                raise ValueError(f"unknown citation {sorted(missing)[0]}")
        for finding in self.findings:
            if finding.rule_ref and finding.rule_ref not in citations:
                raise ValueError(f"unknown citation {finding.rule_ref}")
        if self.meta.supersedes_draft_version and self.meta.supersedes_draft_version >= self.meta.draft_version:
            raise ValueError("a draft can only supersede an earlier draft version")
        if self.meta.status == "FINAL":
            self._final_gate()
        return self

    def _final_gate(self):
        problems = []
        if self.review.status not in {"APPROVED", "FINALIZED"}:
            problems.append("CA approval is required")
        if self.meta.computation_version is None or self.review.approved_computation_version != self.meta.computation_version:
            problems.append("the approval must name the reported computation version")
        if any(item.severity == "BLOCKING" for item in self.findings):
            problems.append("blocking findings remain")
        if any(item.severity == "WARNING" and not item.acknowledged_by_ca for item in self.findings):
            problems.append("warnings must be acknowledged by the CA")
        if self.outcome.tax_payable is None or self.outcome.refund is None:
            problems.append("the payable or refund amount is unknown")
        if any(line.amount is None for line in self.lines()):
            problems.append("a reported amount is unknown")
        if any(item.status != "CA_VERIFIED" for item in self.evidence):
            problems.append("all cited evidence must be CA-verified")
        if problems:
            raise ValueError("a FINAL report needs: " + "; ".join(problems))

    @property
    def masked_pan(self) -> str:
        pan = self.taxpayer.pan
        return pan if self.taxpayer.show_full_pan else pan[:2] + "*" * 6 + pan[-2:]
