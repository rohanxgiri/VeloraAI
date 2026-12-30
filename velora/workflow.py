"""M1A office evidence policy, notification lifecycle, and review decisions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .api_models import FieldReview, Review
from .core import EVIDENCE, LABELS, Document, Profile, analyze
from .db import AuditRow, CaseRow, DocumentRow, NotificationRow, iso_time, new_id, utc_now
from .pdf_ingest import COMPLETE, KINDS, REASONS, assessment_year
from .reconciliation import notification_findings, reconcile
from .structured import Source, document_fields, normalize_value, unresolved_fields

POLICY_VERSION = "office-evidence-2026-27-v1"
ALTERNATIVES = frozenset(kinds[1] for kinds in EVIDENCE.values())
HARD_REVIEW_FLAGS = frozenset({"WRONG_PERIOD", "MIXED_PERIOD", "MIXED_CLASSIFICATION", "CLIENT_MISMATCH"})


class ReviewConflict(ValueError):
    pass


def audit(session: Session, case: CaseRow, actor_id: str, event: str, **details) -> None:
    session.add(AuditRow(case_id=case.id, actor_id=actor_id, event=event, details=details))


def apply_review(document: DocumentRow, case: CaseRow, review: Review, actor_id: str) -> dict:
    if review.expected_revision != document.revision:
        raise ReviewConflict("The document changed. Fetch the current revision before reviewing it.")
    previous = {"kind": document.kind, "assessment_year": document.assessment_year, "status": document.status}
    if review.decision != "REJECT":
        kind = review.kind or document.kind
        year = review.assessment_year or document.assessment_year
        if document.processing["status"] not in COMPLETE or HARD_REVIEW_FLAGS.intersection(document.processing["issues"]):
            raise ReviewConflict("This document requires a replacement or rejection before it can count as evidence.")
        if kind not in KINDS | ALTERNATIVES or year != case.assessment_year:
            raise ReviewConflict("Approval requires a supported document type and the case assessment year.")
        if review.source_page is not None and review.source_page > document.processing["page_count"]:
            raise ReviewConflict("The cited page is outside the document.")
        fields = document_fields(document, kind=kind)
        if review.decision != "RECLASSIFY":
            if unresolved_fields(fields):
                raise ReviewConflict("Resolve uncertain fields before approval. Use RECLASSIFY to change an unverified type.")
            periods = {
                "assessment_year": case.assessment_year,
                "financial_year": assessment_year(int(case.assessment_year[:4]) - 1),
            }
            if any(fields.get(field, {}).get("value") not in {None, expected} for field, expected in periods.items()):
                raise ReviewConflict("The reviewed assessment or financial year conflicts with the case period.")
        document.processing = document.processing | {"fields": fields}
        document.kind = kind
        document.assessment_year = year

    document.status = {"REJECT": "REJECTED", "RECLASSIFY": "NEEDS_REVIEW"}.get(review.decision, "CA_VERIFIED")
    if previous["status"] == "PROCESSING":
        document.processing = document.processing | {
            "ocr_status": "CANCELLED", "job": document.processing["job"] | {"state": "CANCELLED"},
        }
    document.revision += 1
    document.review = review.model_dump(exclude={"expected_revision"}) | {
        "actor_id": actor_id, "at": iso_time(utc_now()), "revision": document.revision,
        "kind": document.kind, "assessment_year": document.assessment_year, "status": document.status,
        "previous": previous,
    }
    return document.review


def apply_field_review(document: DocumentRow, review: FieldReview) -> list[dict]:
    if review.expected_revision != document.revision:
        raise ReviewConflict("The document changed. Fetch the current revision before reviewing its fields.")
    if document.status in {"PROCESSING", "REJECTED"}:
        raise ReviewConflict("This document is not available for field review.")
    fields = document_fields(document)
    changes = []
    for decision in review.decisions:
        before = fields.get(decision.field)
        if before is None:
            raise ReviewConflict("The field is outside the reviewed document schema.")
        after = dict(before)
        if decision.action == "CONFIRM":
            if before["value"] is None or before["validation_status"] != "VALID":
                raise ReviewConflict("Confirm a valid value or supply a correction with evidence.")
            if before["verification_status"] == "UNVERIFIED":
                after["verification_status"] = "CONFIRMED"
        elif decision.action == "REJECT":
            after.update(value=None, verification_status="REJECTED")
        else:
            value = normalize_value(decision.field, decision.value)
            if value is None:
                raise ReviewConflict("The correction does not meet the field format.")
            sources = list(before["sources"])
            if decision.source_page is not None:
                page = next((item for item in document.pages if item["page"] == decision.source_page), None)
                if page is None:
                    raise ReviewConflict("The cited page is outside the document.")
                source = Source(document_id=document.id, page=page["page"], method="CA_OBSERVED")
                if decision.source_quote is not None:
                    index = (page["text"] or "").find(decision.source_quote)
                    if index < 0:
                        raise ReviewConflict("The quote was not found on the cited page.")
                    source.quote = decision.source_quote
                    source.start, source.end = index, index + len(source.quote)
                else:
                    x0, top, x1, bottom = decision.source_box
                    if not (0 <= x0 < x1 <= page.get("width", 0) and 0 <= top < bottom <= page.get("height", 0)):
                        raise ReviewConflict("The source box is outside the cited page.")
                    source.box, source.space = decision.source_box, "PDF_POINTS_TOP_LEFT"
                sources.append(source.model_dump(mode="json"))
            if not sources:
                raise ReviewConflict("A correction to a missing field requires a source quote or page region.")
            after.update(value=value, validation_status="VALID", verification_status="CORRECTED",
                         sources=sources, reason=None)
        fields[decision.field] = after
        changes.append({"field": decision.field, "action": decision.action, "reason": decision.reason,
                        "before": before, "after": after})
    document.processing = document.processing | {"fields": fields}
    if document.status == "CA_VERIFIED":
        document.status, document.review = "NEEDS_REVIEW", None
    document.revision += 1
    return changes


def evaluate(session: Session, case: CaseRow, actor_id: str, *, activate_tax: bool = False,
             activate_return: bool = False) -> None:
    from .return_case import notification_findings as return_findings, readiness as return_readiness
    from .tax_case import context as tax_context, notification_findings as tax_findings, readiness as tax_readiness

    previous_tax = case.snapshot.get("tax_workflow", {})
    tax_active = activate_tax or case.snapshot.get("tax_workflow_active", False)
    previous_return = case.snapshot.get("return_workflow", {})
    return_active = activate_return or case.snapshot.get("return_workflow_active", False)
    rows = session.scalars(select(DocumentRow).where(DocumentRow.case_id == case.id).order_by(
        DocumentRow.created_at, DocumentRow.id
    )).all()
    documents = []
    for row in rows:
        status = row.status
        if status == "NEEDS_REVIEW" and HARD_REVIEW_FLAGS.intersection(row.processing["issues"]):
            status = "FAILED"
        issues = row.processing["issues"]
        review_fields = unresolved_fields(row.processing.get("fields", {}))
        reason = REASONS[issues[0]] if issues else REASONS["FIELD_REVIEW_REQUIRED" if review_fields else "VERIFY_DOCUMENT"]
        documents.append(Document(row.id, row.kind, status, row.assessment_year, reason))

    fact_names = ("salary", "interest", "tax_credits", "business")
    profile = Profile(case.id, case.target_form, **{key: case.facts[key] for key in fact_names},
                      assessment_year=case.assessment_year)
    result = analyze(profile, documents, tax_information_required=not tax_active)
    findings = [{key: value for key, value in item.items() if key != "id"} for item in result["notifications"]]
    by_id = {row.id: row for row in rows}
    for finding in findings:
        if finding["code"] == "CA_REVIEW_REQUIRED":
            row = by_id[finding["key"]]
            field_keys = unresolved_fields(row.processing.get("fields", {}))
            issue_codes = row.processing["issues"].copy()
            if field_keys:
                issue_codes.append("FIELD_REVIEW_REQUIRED")
            finding["context"] = {
                "document_id": row.id,
                "issue_codes": issue_codes or ["VERIFY_DOCUMENT"],
                "pages": row.processing["problem_pages"],
            }
            if field_keys:
                finding["context"]["fields"] = field_keys
    add_scope_findings(case, findings, tax_active=tax_active)

    checklist = {item["key"]: item for item in result["checklist"]}
    for key, label in LABELS.items():
        if key not in checklist:
            fact = case.facts.get("business" if key == "business_turnover" else key)
            applicable = key != "tax_information" and (key != "business_turnover" or case.target_form == "ITR-4")
            checklist[key] = {
                "key": key, "label": label, "candidate_document_ids": [],
                "status": "APPLICABILITY_UNKNOWN" if applicable and fact is None else "NOT_APPLICABLE",
            }
        item = checklist[key]
        if item["status"] == "VERIFIED":
            verified = [by_id[doc_id] for doc_id in item["candidate_document_ids"]
                        if by_id[doc_id].status == "CA_VERIFIED"]
            if all(doc.kind in ALTERNATIVES for doc in verified):
                item["status"] = "ACCEPTED_ALTERNATIVE"
            item["verified_document_ids"] = [doc.id for doc in verified]

    case.snapshot = {
        "case_id": case.id, "assessment_year": case.assessment_year, "target_form": case.target_form,
        "policy_version": POLICY_VERSION, "checklist": list(checklist.values()), "blockers": findings,
        "readiness": "BLOCKED" if findings else "EVIDENCE_READY_FOR_CA",
        "finalization_allowed": False,
        "finalization_blockers": [
            "FORM_ELIGIBILITY_VALIDATION_REQUIRED", "RECONCILIATION_REQUIRED",
            "SUPPORTED_TAX_VALIDATION_REQUIRED", "FINAL_CA_APPROVAL_REQUIRED",
        ],
    }
    financial, rebuilt = reconcile(session, case, rows)
    case.snapshot = case.snapshot | {"reconciliation_status": financial.profile["reconciliation_status"],
                                      "tax_computation_ready": financial.profile["tax_computation_ready"]}
    if rebuilt:
        audit(session, case, actor_id, "RECONCILIATION_REBUILT", snapshot_version=financial.version)
    financial_findings = notification_findings(financial)
    if tax_active:
        state = tax_readiness(session, tax_context(session, case, financial))
        case.snapshot = case.snapshot | {"tax_workflow_active": True, "tax_workflow": state,
                                        "tax_computation_ready": state["tax_computation_ready"],
                                        "finalization_blockers": ["RETURN_GENERATION_REQUIRED", "FILING_NOT_IMPLEMENTED"]}
        if state["computation_status"] == "STALE" and previous_tax.get("computation_status") != "STALE":
            audit(session, case, actor_id, "TAX_COMPUTATION_INVALIDATED", version=state["computation_version"])
        financial_findings += tax_findings(state)
    if return_active:
        readiness_state, review = return_readiness(session, case)
        case.snapshot = case.snapshot | {"return_workflow_active": True, "return_workflow": readiness_state}
        if (readiness_state["stale"] and previous_return.get("draft_id") == readiness_state["draft_id"]
                and not previous_return.get("stale")):
            audit(session, case, actor_id, "RETURN_DRAFT_INVALIDATED", draft_id=readiness_state["draft_id"],
                  version=readiness_state["draft_version"])
        financial_findings += return_findings(readiness_state, review)
    sync_notifications(session, case, actor_id, findings + financial_findings, checklist)


def add_scope_findings(case: CaseRow, findings: list[dict], *, tax_active: bool = False) -> None:
    checks = [
        ("resident_individual", True, "Confirm that the taxpayer is a resident individual."),
        ("unsupported_income", False, "Confirm whether the case includes income outside the prototype scope."),
    ]
    if case.target_form == "ITR-4" and not tax_active:
        checks.append(("presumptive_eligible", True, "Confirm preliminary presumptive eligibility for CA triage."))
    for key, expected, prompt in checks:
        answer = case.facts[key]
        if answer is expected:
            continue
        missing = answer is None and key != "presumptive_eligible"
        findings.append({
            "code": "MISSING_INFORMATION" if missing else "ELIGIBILITY_REVIEW",
            "key": key, "recipients": ["CLIENT", "CA"] if missing else ["CA"],
            "message": prompt if answer is None else "A disclosed profile fact is outside the prototype scope.",
        })


def sync_notifications(session: Session, case: CaseRow, actor_id: str, findings: list[dict],
                       checklist: dict[str, dict]) -> None:
    existing = {(row.code, row.subject, row.recipient_role): row for row in session.scalars(
        select(NotificationRow).where(NotificationRow.case_id == case.id)
    )}
    desired = {}
    for finding in findings:
        for role in finding["recipients"]:
            desired[(finding["code"], finding["key"], role)] = finding

    for key, finding in desired.items():
        code, subject, role = key
        context = finding.get("context", {})
        row = existing.pop(key, None)
        if row is None:
            row = NotificationRow(
                id=new_id(), case_id=case.id, code=code, subject=subject, recipient_role=role,
                recipient_id=case.ca_id if role == "CA" else case.client_id,
                message=finding["message"], context=context, status="OPEN",
            )
            session.add(row)
            audit(session, case, actor_id, "NOTIFICATION_CREATED", notification_id=row.id, status="OPEN")
        else:
            set_notification_status(session, case, row, actor_id, "OPEN")
            row.message = finding["message"]
            row.context = context

    for row in existing.values():
        pending = row.code == "MISSING_EVIDENCE" and checklist[row.subject]["status"] == "NEEDS_REVIEW"
        set_notification_status(session, case, row, actor_id, "AWAITING_REVIEW" if pending else "RESOLVED")


def set_notification_status(session: Session, case: CaseRow, row: NotificationRow,
                            actor_id: str, status: str) -> None:
    if row.status == status:
        return
    previous = row.status
    row.status = status
    row.updated_at = utc_now()
    row.resolved_at = row.updated_at if status == "RESOLVED" else None
    if status == "OPEN":
        row.acknowledged_at = None
    audit(session, case, actor_id, "NOTIFICATION_STATUS_CHANGED", notification_id=row.id,
          previous_status=previous, status=status)
