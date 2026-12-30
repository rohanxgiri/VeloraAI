"""OpenAPI contracts for the CA preparation workspace."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .api_models import FieldDecision, Review
from .return_inputs import ReturnDetails
from .tax_inputs import Declarations, Source
from .workspace import DocumentSummary, Page


class ProfileProjection(BaseModel):
    model_config = ConfigDict(extra="allow")


class DocumentOrigin(ProfileProjection):
    document_id: str | None = None
    page: int | None = None
    quote: str | None = None
    method: str | None = None
    box: list[float] | None = None
    space: str | None = None
    start: int | None = None
    end: int | None = None
    revision: int | None = None


class ExtractedValue(ProfileProjection):
    value: str | None
    validation_status: str
    verification_status: str
    reason: str | None = None
    sources: list[DocumentOrigin]
    confidence: float | None = None


class ExtractedPage(ProfileProjection):
    page: int
    text: str | None = None
    width: float | None = None
    height: float | None = None
    status: str | None = None


class ProcessingDetail(ProfileProjection):
    fields: dict[str, ExtractedValue]
    pages: list[ExtractedPage]
    page_count: int
    parser: str | None = None
    job: dict | None = None


class DocumentDetail(DocumentSummary):
    processing: ProcessingDetail
    review: dict | None
    file_available: bool
    sha256: str


class UploadOutcome(ProfileProjection):
    outcome: Literal["CREATED", "DUPLICATE", "REJECTED"]
    original_name: str
    code: str | None = None
    document_id: str | None = None
    processing_status: str | None = None


class UploadBatch(BaseModel):
    case_id: str
    results: list[UploadOutcome]
    readiness: str


class FieldChange(BaseModel):
    field: str
    action: Literal["CONFIRM", "CORRECT", "REJECT"]
    reason: str
    before: ExtractedValue
    after: ExtractedValue


class DocumentDecision(ProfileProjection):
    decision: Literal["ACCEPT", "CORRECT", "REJECT", "RECLASSIFY"]
    revision: int
    reason: str


class DocumentAudit(BaseModel):
    id: int
    event: str
    created_at: str
    revision: int | None = None
    changes: list[FieldChange] = Field(default_factory=list)
    review: DocumentDecision | None = None


class FinancialAmount(ProfileProjection):
    value: str | None
    currency: str | None = None
    status: str
    provenance: list[DocumentOrigin] = Field(default_factory=list)


class FinancialProfile(ProfileProjection):
    snapshot_version: int | None
    reconciliation_status: str
    totals: dict[str, FinancialAmount]


class FinancialObservation(ProfileProjection):
    id: str
    source_id: str
    category: str
    field: str
    value: str | None
    evidence: list[DocumentOrigin]


class FinancialConflict(ProfileProjection):
    id: str
    code: str
    category: str
    reason: str
    status: str
    severity: str
    observation_ids: list[str]


class Resolution(ProfileProjection):
    id: str
    action: str
    value: str
    reason: str
    created_at: str


class FinancialSnapshot(ProfileProjection):
    profile: FinancialProfile
    snapshot_id: str | None
    observations: Page[FinancialObservation] | None = None
    conflicts: Page[FinancialConflict] | None = None
    resolutions: Page[Resolution] | None = None


class ConflictObservation(FinancialObservation):
    document_id: str
    document_revision: int
    kind: str
    original_name: str


class TaxDeclarationVersion(ProfileProjection):
    version: int
    declarations: Declarations
    basis: str
    sources: list[Source]
    created_at: str


class TaxIssue(ProfileProjection):
    key: str
    reason: str
    rule: str | None = None


class FormCandidate(ProfileProjection):
    form: str
    status: str
    reasons: list[TaxIssue] = Field(default_factory=list)


class TaxReadinessView(ProfileProjection):
    stage: str
    computation_status: str | None
    tax_computation_ready: bool
    issues: list[TaxIssue] = Field(default_factory=list)


class TaxEligibilityView(ProfileProjection):
    candidate_forms: list[FormCandidate]
    readiness: TaxReadinessView


class ComputationSummary(ProfileProjection):
    id: str
    version: int
    status: str
    created_at: str


class ComputationResult(ProfileProjection):
    status: str
    regime: str | None = None


class ComputationDetail(ComputationSummary):
    rules_version: str
    declaration_version: int
    financial_snapshot_version: int
    result: ComputationResult
    issues: list[TaxIssue]
    ca_review: dict | None


class RegimeOption(ProfileProjection):
    target_eligibility: str
    issues: list[TaxIssue]
    computation: ComputationResult | None


class RegimeComparison(ProfileProjection):
    elected_regime: Literal["NEW", "OLD"] | None
    rules_version: str
    comparisons: dict[Literal["NEW", "OLD"], RegimeOption]


class ReturnDeclarationVersion(ProfileProjection):
    version: int
    details: ReturnDetails
    basis: str
    sources: list[Source]
    created_at: str


class ReturnReviewEvent(ProfileProjection):
    id: str
    action: str
    version: int
    reason: str
    field: str | None = None
    finding_id: str | None = None
    created_at: str


class ReturnEvidence(DocumentOrigin):
    group: str
    status: str
    field: str | None = None


class ReturnEvidenceView(BaseModel):
    draft_id: str
    items: list[ReturnEvidence]


class CreditEvent(ProfileProjection):
    group_id: str
    category: str
    amount: str


class CreditEventPage(Page[CreditEvent]):
    financial_version: int | None
