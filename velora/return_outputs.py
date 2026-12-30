"""OpenAPI response shapes for the return workflow."""

from typing import Any, Literal

from pydantic import BaseModel, Field

DraftStage = Literal["BLOCKED", "STALE", "AWAITING_CA_REVIEW", "CHANGES_REQUESTED", "APPROVED", "FINALIZED"]


class ReturnFinding(BaseModel):
    id: str
    severity: Literal["BLOCKING", "REVIEW", "INFO"]
    message: str
    field: str | None = None
    rule: str | None = None


class ProjectionCheck(BaseModel):
    source_id: str
    version: str
    url: str
    sha256: str
    status: Literal["NOT_CONFIGURED", "VERIFIED_ARTIFACT", "FILE_UNAVAILABLE", "HASH_MISMATCH"]
    checked_fields: int
    failures: list[dict]
    scope: Literal["POPULATED_FIELDS_ONLY"]
    full_return_validated: Literal[False]


class ReturnValidation(BaseModel):
    findings: list[ReturnFinding]
    projection: ProjectionCheck = Field(alias="schema")


class ReturnField(BaseModel):
    key: str
    label: str
    state: Literal["MISSING", "UNKNOWN", "NOT_APPLICABLE", "ZERO", "DECLARED", "COMPUTED"]
    value: Any
    redacted: bool = False
    official_paths: list[str]
    provenance: dict


class ReturnFieldDetail(ReturnField):
    evidence: dict[str, list[dict]]


class ExportGate(BaseModel):
    id: str
    passed: bool
    message: str


class ReturnExportCapabilities(BaseModel):
    internal_json: bool
    human_summary: bool
    pdf_report: bool
    official_itr_json: bool
    official_export_status: Literal["BLOCKED_UNVERIFIED", "AVAILABLE", "NOT_EVALUATED"]
    official_schema: ProjectionCheck | None
    official_blockers: list[str]
    government_filing: Literal["UNSUPPORTED"]
    scenario: str | None
    levels: dict | None = None
    gates: list[ExportGate] | None = None


class DraftSummary(BaseModel):
    id: str
    version: int
    case_id: str
    form: Literal["ITR-1", "ITR-4"]
    assessment_year: str
    mapping_version: str
    versions: dict
    created_at: str
    status: DraftStage
    stale: bool
    current: bool
    review_version: int
    blocking_count: int
    mandatory_reviews_pending: int
    acknowledged_findings: dict[str, str]
    confirmed_fields: dict[str, str]
    correction_requests: int
    correction_recipients: list[str]
    approval_allowed: bool
    internal_finalization_allowed: bool
    approval: dict | None
    finalization: dict | None


class ReturnDraft(DraftSummary):
    fields: dict[str, ReturnField]
    evidence_groups: dict[str, list[dict]]
    declaration: dict | None
    computation: dict
    eligibility: list[dict]
    credit_schedule: list[dict]
    validation: ReturnValidation
    statutory_sources: list[dict]
    export_capabilities: ReturnExportCapabilities


class DraftHistory(BaseModel):
    items: list[DraftSummary]
    next_offset: int | None


class ReturnReadiness(BaseModel):
    case_id: str
    assessment_year: str
    target_form: str
    generation_allowed: bool
    current_computation_status: str
    return_declaration_version: int
    draft_id: str | None
    draft_version: int | None
    status: str
    stale: bool
    internal_finalization_allowed: bool
    official_export_allowed: bool
    filing_ready: Literal[False]


class ReturnValidationView(ReturnValidation):
    draft: DraftSummary
