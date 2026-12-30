"""CA declarations for the AY 2026-27 income tax workflow."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, model_validator

from .api_models import Input

Amount = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,9})(\.[0-9]{1,2})?$")]
Regime = Literal["NEW", "OLD"]
Note = Annotated[str, Field(min_length=5, max_length=500, pattern=r"\S")]


class Source(Input):
    document_id: UUID
    revision: int = Field(ge=1)
    page: int | None = Field(default=None, ge=1)


class Deduction(Input):
    section: Literal["80C", "80TTA", "80TTB"]
    eligible_amount: Amount
    sources: list[Source] = Field(min_length=1, max_length=12)


class ReceiptBucket(Input):
    amount: Amount
    mode: Literal["CASH", "NON_ACCOUNT_PAYEE_CHEQUE_DRAFT", "ACCOUNT_PAYEE_CHEQUE_DRAFT",
                  "ECS", "RULE_6ABBA", "OTHER", "OUTSTANDING"]
    received_on: date | None = None

    @model_validator(mode="after")
    def dated_receipt(self):
        if (self.mode == "OUTSTANDING") != (self.received_on is None):
            raise ValueError("Supply a receipt date for received funds and omit it for outstanding amounts.")
        return self


class PresumptiveDeclaration(Input):
    business_kind: Literal["ELIGIBLE_BUSINESS", "AGENCY", "COMMISSION_OR_BROKERAGE", "GOODS_CARRIAGE_44AE",
                           "SPECIFIED_PROFESSION", "OTHER"] | None = None
    profession: Literal["LEGAL", "MEDICAL", "ENGINEERING", "ARCHITECTURE", "ACCOUNTANCY",
                        "TECHNICAL_CONSULTANCY", "INTERIOR_DECORATION", "OTHER"] | None = None
    receipt_buckets: list[ReceiptBucket] | None = Field(default=None, max_length=100)
    declared_profit: Amount | None = None
    history_44ad_reviewed: StrictBool | None = None
    disqualifying_44ad_break_ay_start: int | None = Field(default=None, ge=2017, le=2025)
    claims_44ad_excluded_deduction: StrictBool | None = None
    sources: list[Source] = Field(default_factory=list, max_length=16)


class BusinessElection(Input):
    prior_state: Literal["DEFAULT_NEW", "CONTINUING_OLD", "WITHDRAWN_TO_NEW"]
    action: Literal["NONE", "OPT_OUT_OF_NEW", "WITHDRAW_OLD"]
    filed_on: date | None = None
    sources: list[Source] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def election_evidence(self):
        if (self.action != "NONE") != (self.filed_on is not None):
            raise ValueError("Supply a filing date for a current-year Form 10-IEA election.")
        if (self.action != "NONE" or self.prior_state != "DEFAULT_NEW") and not self.sources:
            raise ValueError("Provide CA-verified evidence for a current or prior election.")
        return self


class Declarations(Input):
    taxpayer_type: Literal["INDIVIDUAL", "HUF", "RESIDENT_NON_LLP_FIRM", "OTHER"] | None = None
    residence: Literal["ROR", "RNOR", "NON_RESIDENT"] | None = None
    age: Literal["UNDER_60", "60_TO_79", "80_PLUS"] | None = None
    salary: StrictBool | None = None
    interest: StrictBool | None = None
    ordinary_salary_pension_only: StrictBool | None = None
    ordinary_bank_interest_only: StrictBool | None = None
    business: Literal["NONE", "44AD", "44ADA", "44AE", "OTHER"] | None = None
    house_properties: int | None = Field(default=None, ge=0, le=100)
    capital_gains: Literal["NONE", "112A_ONLY", "OTHER"] | None = None
    section_112a_gain: Amount | None = None
    form_total_income_excluding_112a: Amount | None = None
    agricultural_income: Amount | None = None
    foreign_income_assets_or_signing_authority: StrictBool | None = None
    carried_or_carryforward_loss: StrictBool | None = None
    company_director: StrictBool | None = None
    unlisted_equity: StrictBool | None = None
    section_194n: StrictBool | None = None
    deferred_esop: StrictBool | None = None
    special_rate_or_prohibited_income: StrictBool | None = None
    other_form_exclusion: StrictBool | None = None
    other_ordinary_income: StrictBool | None = None
    additional_exemptions_or_deductions: StrictBool | None = None
    deductions: list[Deduction] | None = Field(default=None, max_length=3)
    regime: Regime | None = None
    old_regime_option: Literal["AVAILABLE", "UNAVAILABLE"] | None = None
    filing_due_date: date | None = None
    filing_date: date | None = None
    required_to_file: StrictBool | None = None
    credit_status: dict[Literal["tds", "tcs", "advance_tax", "self_assessment_tax"],
                        Literal["NONE", "RECONCILED"]] = Field(default_factory=dict)
    ordinary_interest_rules_apply: StrictBool | None = None
    presumptive: PresumptiveDeclaration | None = None
    business_election: BusinessElection | None = None

    @model_validator(mode="after")
    def unique_deductions(self):
        entries = self.deductions or []
        if len({item.section for item in entries}) != len(entries):
            raise ValueError("Each deduction section may be declared once.")
        if self.capital_gains not in (None, "112A_ONLY") and Decimal(self.section_112a_gain or "0"):
            raise ValueError("Section 112A amount contradicts the capital gains declaration.")
        return self


class DeclarationWrite(Input):
    expected_version: int = Field(ge=0)
    declarations: Declarations
    basis: Note
    sources: list[Source] = Field(default_factory=list, max_length=24)


class ComputationReview(Input):
    decision: Literal["APPROVE", "REJECT"]
    reason: Note
