"""Validation for the local M1A API."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, StringConstraints, field_validator, model_validator

from .core import AY
from .pdf_ingest import assessment_year

Identity = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,47}$")]
Year = Annotated[str, StringConstraints(pattern=r"^20[0-9]{2}-[0-9]{2}$")]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Role = Literal["CA", "CLIENT"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileFacts(Input):
    salary: StrictBool | None = None
    interest: StrictBool | None = None
    tax_credits: StrictBool | None = None
    business: StrictBool | None = None
    resident_individual: StrictBool | None = None
    unsupported_income: StrictBool | None = None
    presumptive_eligible: StrictBool | None = None
    taxpayer_pan: Annotated[str, StringConstraints(pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$")] | None = None


class CaseCreate(ProfileFacts):
    client_id: Identity
    target_form: Literal["ITR-1", "ITR-4"]
    assessment_year: Year = AY

    @field_validator("assessment_year")
    @classmethod
    def consecutive_year(cls, year: str) -> str:
        if year != assessment_year(int(year[:4])):
            raise ValueError("An assessment year must cover two consecutive years.")
        return year


class ProfileUpdate(ProfileFacts):
    expected_revision: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def has_facts(self):
        if self.model_fields_set == {"expected_revision"}:
            raise ValueError("Supply at least one profile fact to update.")
        return self


class Review(Input):
    decision: Literal["ACCEPT", "CORRECT", "REJECT", "RECLASSIFY"]
    expected_revision: int = Field(ge=1, strict=True)
    reason: Reason
    kind: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]{1,50}$")] | None = None
    assessment_year: Year | None = None
    evidence_confirmed: StrictBool = False
    source_page: int | None = Field(default=None, ge=1, strict=True)

    @model_validator(mode="after")
    def complete_decision(self):
        if self.decision in {"ACCEPT", "CORRECT"} and not self.evidence_confirmed:
            raise ValueError("Confirm the document's client, period, type, and evidence before approval.")
        if self.decision in {"CORRECT", "RECLASSIFY"} and (self.kind is None or self.assessment_year is None):
            raise ValueError("A correction requires the reviewed kind and assessment year.")
        if self.decision in {"ACCEPT", "REJECT"} and (self.kind is not None or self.assessment_year is not None):
            raise ValueError("Use CORRECT to change the kind or assessment year.")
        if self.decision == "REJECT" and (self.evidence_confirmed or self.source_page is not None):
            raise ValueError("A rejection requires only the decision, revision, and reason.")
        if self.decision == "RECLASSIFY" and self.evidence_confirmed:
            raise ValueError("Reclassification leaves the evidence pending.")
        return self


class Revision(Input):
    expected_revision: int = Field(ge=1, strict=True)


class FieldDecision(Input):
    field: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,50}$")]
    action: Literal["CONFIRM", "CORRECT", "REJECT"]
    reason: Reason
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    source_page: int | None = Field(default=None, ge=1, strict=True)
    source_quote: Reason | None = None
    source_box: list[FiniteFloat] | None = Field(default=None, min_length=4, max_length=4)

    @model_validator(mode="after")
    def check_correction(self):
        if (self.action == "CORRECT") != (self.value is not None):
            raise ValueError("Supply a value only for a correction.")
        if self.source_page is not None or self.source_quote is not None or self.source_box is not None:
            if (self.action != "CORRECT" or self.source_page is None
                    or (self.source_quote is None) == (self.source_box is None)):
                raise ValueError("A new source needs a page and exactly one quote or box on correction.")
        return self


class FieldReview(Revision):
    decisions: list[FieldDecision] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_fields(self):
        if len({decision.field for decision in self.decisions}) != len(self.decisions):
            raise ValueError("Review each field at most once per request.")
        return self


class ConflictResolution(Input):
    expected_version: int = Field(ge=1, strict=True)
    action: Literal["SELECT_OBSERVATION", "CORRECT_AMOUNT"]
    observation_id: UUID
    amount: Annotated[str, StringConstraints(pattern=r"^[0-9]{1,14}(\.[0-9]{1,2})?$")] | None = None
    reason: Reason

    @model_validator(mode="after")
    def check_amount(self):
        if (self.action == "CORRECT_AMOUNT") != (self.amount is not None):
            raise ValueError("Supply a corrected amount only for CORRECT_AMOUNT.")
        return self


class KnowledgeIndex(Input):
    document_id: UUID | None = None


class KnowledgeSearch(Input):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]
    space: Literal["CASE", "OFFICIAL"]
    k: int = Field(default=5, ge=1, le=10, strict=True)
    kind: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]{1,50}$")] | None = None
    document_id: UUID | None = None
    strategy: Literal["HYBRID", "SEMANTIC", "KEYWORD"] = "HYBRID"

    @model_validator(mode="after")
    def check_filters(self):
        if self.space == "OFFICIAL" and (self.kind is not None or self.document_id is not None):
            raise ValueError("Document filters apply only to the case knowledge space.")
        return self


class AssistantQuery(Input):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=700)]
    space: Literal["CASE", "OFFICIAL"] = "CASE"
