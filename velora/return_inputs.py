"""CA-confirmed declarations needed to assemble an internal return draft."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StrictBool, StringConstraints, model_validator

from .api_models import Input
from .tax_inputs import Amount, Source

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=125,
                                            pattern=r"^[^\x00-\x1f\x7f]+$")]
ReviewReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500,
                                               pattern=r"^[^\x00-\x1f\x7f]+$")]
PAN = Annotated[str, Field(pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")]
FieldKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")]


class ReturnAddress(Input):
    residence_number: ShortText
    locality: ShortText
    city: ShortText
    state_code: Annotated[str, Field(pattern=r"^(0[1-9]|[12][0-9]|3[0-7])$")]
    pin_code: Annotated[str, Field(pattern=r"^[1-9][0-9]{5}$")]
    mobile: Annotated[str, Field(pattern=r"^[1-9][0-9]{9}$")]
    email: Annotated[str, Field(max_length=125, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]


class ReturnBankAccount(Input):
    ifsc: Annotated[str, Field(pattern=r"^[A-Z]{4}0[A-Z0-9]{6}$")]
    bank_name: ShortText
    account_number: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9/-]{2,29}$")]
    account_type: Literal["SB", "CA", "CC", "OD", "NRO", "OTH"]
    use_for_refund: StrictBool


class SalaryParts(Input):
    salary: Amount
    perquisites: Amount
    profit_in_lieu: Amount


class InterestParts(Input):
    savings: Amount
    deposits: Amount


class BusinessSchedule(Input):
    activity_code: Annotated[str, Field(pattern=r"^[0-9]{5}(?:_[0-9]{1,2})?$")]
    activity_name: ShortText
    trade_name: ShortText
    creditors: Amount
    inventory: Amount
    debtors: Amount
    cash_in_hand: Amount
    profit_at_6_percent: Amount | None = None
    profit_at_8_percent: Amount | None = None


class CreditDisclosure(Input):
    group_id: UUID
    schedule: Literal["SALARY_TDS", "OTHER_TDS", "TCS", "PAYMENT"]
    name: ShortText | None = None
    income_offered: Amount | None = None
    income_head: Literal["SALARY", "OTHER_SOURCES", "BUSINESS"] | None = None
    tds_section: Annotated[str, Field(pattern=r"^[0-9]{2,3}[A-Z0-9]{0,5}$")] | None = None
    withholding_base: Amount | None = None
    bsr_code: Annotated[str, Field(pattern=r"^[0-9]{3}[0-9A-Z]{4}$")] | None = None
    challan_serial: Annotated[str, Field(pattern=r"^[0-9]{1,5}$")] | None = None


class DeductionInstrument(Input):
    identification_number: Annotated[ShortText, Field(max_length=50)]
    amount: Amount
    source: Source


class ReturnDetails(Input):
    first_name: ShortText | None = None
    middle_name: ShortText | None = None
    last_name: ShortText | None = None
    father_name: ShortText | None = None
    pan: PAN | None = None
    date_of_birth: date | None = None
    address: ReturnAddress | None = None
    alternate_contact_applies: StrictBool | None = None
    aadhaar_applicable: StrictBool | None = None
    employer_category: Literal["CGOV", "SGOV", "PSU", "PE", "PESG", "PEPS", "PEO", "OTH", "NA"] | None = None
    representative_filing: StrictBool | None = None
    seventh_proviso_139: StrictBool | None = None
    section_89_relief: StrictBool | None = None
    verification_place: ShortText | None = None
    bank_accounts: list[ReturnBankAccount] | None = Field(default=None, max_length=20)
    salary_parts: SalaryParts | None = None
    interest_parts: InterestParts | None = None
    business: BusinessSchedule | None = None
    credits: list[CreditDisclosure] = Field(default_factory=list, max_length=150)
    section_80c_instruments: list[DeductionInstrument] = Field(default_factory=list, max_length=40)
    form_10iea_current_ack: Annotated[str, Field(pattern=r"^[0-9]{15}$")] | None = None
    form_10iea_old_ack: Annotated[str, Field(pattern=r"^[0-9]{15}$")] | None = None
    form_10iea_old_ay: Literal["2024-25", "2025-26"] | None = None
    form_10iea_withdrawal_ack: Annotated[str, Field(pattern=r"^[0-9]{15}$")] | None = None
    form_10iea_withdrawal_ay: Literal["2025-26"] | None = None

    @model_validator(mode="after")
    def unique_entries(self):
        accounts = [(item.ifsc, item.account_number.casefold()) for item in self.bank_accounts or []]
        groups = {item.group_id for item in self.credits}
        instruments = {item.identification_number.casefold() for item in self.section_80c_instruments}
        if (len(set(accounts)) != len(accounts) or len(groups) != len(self.credits)
                or len(instruments) != len(self.section_80c_instruments)):
            raise ValueError("Bank accounts, reconciled credit groups and deduction identifiers must be unique.")
        return self


class ReturnDeclarationWrite(Input):
    expected_version: int = Field(ge=0)
    details: ReturnDetails
    basis: ReviewReason
    sources: list[Source] = Field(default_factory=list, max_length=24)


class DraftDecision(Input):
    expected_review_version: int = Field(ge=0)
    action: Literal["COMMENT", "CONFIRM_FIELD", "REQUEST_CORRECTION", "ACKNOWLEDGE_FINDING", "APPROVE", "FINALIZE"]
    reason: ReviewReason
    field: FieldKey | None = None
    finding_id: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{1,63}$")
    recipient: Literal["CA", "CLIENT"] | None = None

    @model_validator(mode="after")
    def decision_shape(self):
        if (self.action == "ACKNOWLEDGE_FINDING") != (self.finding_id is not None):
            raise ValueError("Supply a finding ID only when acknowledging a mandatory review.")
        if (self.action == "REQUEST_CORRECTION") != (self.recipient is not None):
            raise ValueError("Supply a recipient when requesting a correction.")
        if self.action == "CONFIRM_FIELD" and not self.field:
            raise ValueError("Select the field being confirmed.")
        if self.field and self.action not in {"COMMENT", "CONFIRM_FIELD", "REQUEST_CORRECTION"}:
            raise ValueError("Fields can be selected for comments and correction requests.")
        return self
