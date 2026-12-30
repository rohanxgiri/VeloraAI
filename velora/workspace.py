"""Minimized, CA-scoped read models for the practice workspace."""

from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, StrictBool, StringConstraints, model_validator
from sqlalchemy import func, select, union
from sqlalchemy.orm import Session

from .api_models import Identity, Input, ProfileFacts
from .db import CaseRow, DocumentRow, WORKSPACE_CLIENT_PREFIX, WorkspaceClientRow, iso_time
from .reconciliation import latest_snapshot
from .return_case import readiness as return_readiness
from .tax_case import context as tax_context, readiness as tax_readiness

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_offset: int | None


class WorkspaceSession(BaseModel):
    id: str
    role: Literal["CA"]
    mode: Literal["LOCAL_SYNTHETIC_ONLY"]


class ClientCreate(Input):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    principal_id: Identity | None = None


class ClientSearch(Input):
    name_or_reference: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ClientSummary(BaseModel):
    id: str
    display_name: str
    created_at: datetime
    case_count: int
    document_count: int
    access: Literal["CA_ONLY", "LOCAL_CLIENT"]


class CaseView(BaseModel):
    id: str
    client_id: str
    ca_id: str
    assessment_year: str
    target_form: Literal["ITR-1", "ITR-4"]
    profile: ProfileFacts
    profile_revision: int
    created_at: datetime


class Finding(BaseModel):
    code: str
    message: str


class ChecklistEntry(BaseModel):
    key: str
    label: str
    status: str


class SafeProfile(BaseModel):
    salary: StrictBool | None = None
    interest: StrictBool | None = None
    tax_credits: StrictBool | None = None
    business: StrictBool | None = None
    resident_individual: StrictBool | None = None
    unsupported_income: StrictBool | None = None
    presumptive_eligible: StrictBool | None = None


class SafeProfileUpdate(SafeProfile, Input):
    expected_revision: int = Field(ge=1, strict=True)

    @model_validator(mode="after")
    def require_change(self):
        if self.model_fields_set == {"expected_revision"}:
            raise ValueError("Supply at least one profile fact to update.")
        return self


class WorkspaceCase(BaseModel):
    id: str
    client_id: str
    client_name: str
    assessment_year: str
    target_form: Literal["ITR-1", "ITR-4"]
    created_at: datetime
    stage: Literal["COLLECT_DOCUMENTS", "VERIFY_EVIDENCE", "RECONCILE_CONFLICTS", "REVIEW_COMPUTATION",
                   "REVIEW_RETURN", "INTERNAL_FINALIZED", "STALE", "NEEDS_INFORMATION", "READY_FOR_CA"]
    document_count: int
    pending_documents: int
    conflict_count: int
    evidence_status: str
    reconciliation_status: str
    computation_status: str | None
    return_status: str
    draft_id: str | None
    stale: bool
    finding_count: int


class CaseDetail(WorkspaceCase):
    profile_revision: int
    profile: SafeProfile
    checklist: list[ChecklistEntry]
    findings: list[Finding]


class ActivityItem(BaseModel):
    id: str
    case_id: str
    client_name: str
    event: str
    message: str | None
    created_at: datetime
    acknowledged: bool | None


class WorkspaceCounts(BaseModel):
    clients: int
    cases: int


class DocumentSummary(BaseModel):
    id: str
    original_name: str
    kind: str
    assessment_year: str | None
    status: str
    processing_status: str
    ocr_status: str
    issue_codes: list[str]
    size_bytes: int
    revision: int
    created_at: datetime


class AssistantReply(BaseModel):
    status: str
    answer: str
    method: str
    citations: list[dict]


def client_ids(ca_id: str):
    return union(select(WorkspaceClientRow.id).where(WorkspaceClientRow.ca_id == ca_id),
                 select(CaseRow.client_id).where(CaseRow.ca_id == ca_id)).subquery()


def directory_query(ca_id: str):
    clients = client_ids(ca_id)
    cases = (select(CaseRow.client_id, func.count(CaseRow.id).label("case_count"),
                    func.min(CaseRow.created_at).label("created_at"))
             .where(CaseRow.ca_id == ca_id).group_by(CaseRow.client_id).subquery())
    docs = (select(CaseRow.client_id, func.count(DocumentRow.id).label("document_count"))
            .join(DocumentRow, DocumentRow.case_id == CaseRow.id)
            .where(CaseRow.ca_id == ca_id).group_by(CaseRow.client_id).subquery())
    name = func.coalesce(WorkspaceClientRow.display_name, clients.c.id).label("display_name")
    return (select(clients.c.id, name, func.coalesce(WorkspaceClientRow.created_at, cases.c.created_at).label("created_at"),
                   func.coalesce(cases.c.case_count, 0).label("case_count"),
                   func.coalesce(docs.c.document_count, 0).label("document_count"))
            .select_from(clients)
            .outerjoin(WorkspaceClientRow, (WorkspaceClientRow.id == clients.c.id) & (WorkspaceClientRow.ca_id == ca_id))
            .outerjoin(cases, cases.c.client_id == clients.c.id)
            .outerjoin(docs, docs.c.client_id == clients.c.id)), clients.c.id, name, cases.c.case_count


def client_summary(row) -> dict:
    return dict(row._mapping) | {"access": "CA_ONLY" if row.id.startswith(WORKSPACE_CLIENT_PREFIX) else "LOCAL_CLIENT",
                                 "created_at": iso_time(row.created_at)}


def case_query(ca_id: str):
    name = func.coalesce(WorkspaceClientRow.display_name, CaseRow.client_id)
    return (select(CaseRow, name).outerjoin(WorkspaceClientRow, (WorkspaceClientRow.id == CaseRow.client_id)
                                           & (WorkspaceClientRow.ca_id == CaseRow.ca_id))
            .where(CaseRow.ca_id == ca_id)), name


def case_summary(session: Session, case: CaseRow, name: str, *, detail: bool = False) -> dict:
    snapshot = case.snapshot
    financial_snapshot = latest_snapshot(session, case.id)
    tax = tax_readiness(session, tax_context(session, case, financial_snapshot)) if snapshot.get("tax_workflow_active") else {}
    returns = return_readiness(session, case)[0] if snapshot.get("return_workflow_active") else {}
    docs = dict(session.execute(select(DocumentRow.status, func.count()).where(DocumentRow.case_id == case.id)
                               .group_by(DocumentRow.status)).all())
    pending = docs.get("NEEDS_REVIEW", 0) + docs.get("FAILED", 0)
    findings = [Finding(code=item["code"], message=item["message"]) for item in snapshot.get("blockers", [])]
    financial = snapshot.get("reconciliation_status", "NOT_RUN")
    financial_findings = financial_snapshot.profile["unresolved_conflicts"] if financial_snapshot else []
    conflicts = [item for item in financial_findings if item["code"] not in {
        "MISSING_SUPPORTING_EVIDENCE", "UNSUPPORTED_INCOME_CATEGORY",
        "UNVERIFIED_FINANCIAL_FIELD", "TAXPAYER_IDENTITY_UNVERIFIED",
    }]
    findings.extend(Finding(code=item["code"], message=item["reason"]) for item in conflicts)
    tax_status = tax.get("computation_status")
    return_status = returns.get("status", "NOT_GENERATED")
    stale = bool(returns.get("stale") or tax_status == "STALE")
    findings.extend(Finding(code=item["key"], message=item["reason"]) for item in tax.get("issues", []))
    checklist = snapshot.get("checklist", [])
    if stale:
        stage = "STALE"
    elif return_status == "FINALIZED":
        stage = "INTERNAL_FINALIZED"
    elif return_status in {"AWAITING_CA_REVIEW", "APPROVED", "CHANGES_REQUESTED", "BLOCKED"}:
        stage = "REVIEW_RETURN"
    elif tax_status in {"AWAITING_CA_REVIEW", "REJECTED", "PARTIAL_PREVIEW"}:
        stage = "REVIEW_COMPUTATION"
    elif conflicts:
        stage = "RECONCILE_CONFLICTS"
    elif pending:
        stage = "VERIFY_EVIDENCE"
    elif any(item["status"] == "MISSING" for item in checklist):
        stage = "COLLECT_DOCUMENTS"
    elif findings:
        stage = "NEEDS_INFORMATION"
    else:
        stage = "READY_FOR_CA"
    result = {
        "id": case.id, "client_id": case.client_id, "client_name": name, "assessment_year": case.assessment_year,
        "target_form": case.target_form, "created_at": iso_time(case.created_at), "stage": stage,
        "document_count": sum(docs.values()), "pending_documents": pending, "conflict_count": len(conflicts),
        "evidence_status": snapshot.get("readiness", "BLOCKED"), "reconciliation_status": financial,
        "computation_status": tax_status, "return_status": return_status, "draft_id": returns.get("draft_id"),
        "stale": stale, "finding_count": len(findings),
    }
    if detail:
        result.update(profile_revision=case.profile_revision, profile=SafeProfile.model_validate(case.facts),
                      checklist=checklist, findings=findings)
    return result
