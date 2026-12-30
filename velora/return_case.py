"""Case-scoped immutable draft assembly, validation, and review state."""

from dataclasses import dataclass
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CaseRow, iso_time
from .financial_models import ConsolidatedFactRow, ReconciliationGroupRow
from .reconciliation import digest, money
from .register_artifacts import RETURN_REGISTER, register_digest
from .return_evidence import evidence_status
from .return_mapping import compose_draft
from .official_models import OfficialExportRow
from .return_models import ReturnDeclarationRow, ReturnDraftRow, ReturnReviewRow
from .official_capability import capability as export_capability
from .return_schema import MAPPING_VERSION, load_schema
from .return_privacy import minimise_draft
from .tax_case import TaxContext, context as tax_context, current_sources, latest_computation, review_status
from .tax_models import TaxComputationRow
from .tax_rules import AY, CREDIT_NAMES


class ReturnConflict(ValueError):
    """The requested transition conflicts with the current case or draft."""


def latest_declaration(session: Session, case: CaseRow) -> ReturnDeclarationRow | None:
    return session.scalar(select(ReturnDeclarationRow).where(ReturnDeclarationRow.case_id == case.id)
                          .order_by(ReturnDeclarationRow.version.desc()).limit(1))


def latest_draft(session: Session, case: CaseRow) -> ReturnDraftRow | None:
    return session.scalar(select(ReturnDraftRow).where(ReturnDraftRow.case_id == case.id)
                          .order_by(ReturnDraftRow.version.desc()).limit(1))


def declaration_view(row: ReturnDeclarationRow) -> dict:
    return {"id": row.id, "version": row.version, "actor_id": row.actor_id, "created_at": iso_time(row.created_at),
            **row.record}


def declaration_sources(record: dict) -> list[dict]:
    return record["sources"] + [item["source"] for item in record["details"].get("section_80c_instruments", [])]


def record_declaration(session: Session, case: CaseRow, record: dict, expected: int,
                       actor_id: str) -> tuple[ReturnDeclarationRow, bool]:
    previous = latest_declaration(session, case)
    if current_sources(session, case, declaration_sources(record)):
        raise ReturnConflict("Declaration sources must be current verified pages in this case.")
    checksum = digest(record)
    if previous and previous.digest == checksum:
        return previous, False
    version = previous.version if previous else 0
    if expected != version:
        raise ReturnConflict("Fetch the current return declaration version before recording changes.")
    row = ReturnDeclarationRow(case_id=case.id, version=version + 1, digest=checksum, record=record, actor_id=actor_id)
    session.add(row)
    session.flush()
    return row, True


@dataclass(frozen=True)
class ReturnContext:
    tax: TaxContext
    computation: TaxComputationRow | None
    computation_status: str | None
    declaration: ReturnDeclarationRow | None
    invalid_sources: list[str]
    schema_status: dict

    @property
    def ready(self) -> bool:
        return self.computation_status == "APPROVED" and self.tax.case.assessment_year == AY

    @property
    def key(self) -> str:
        return digest({"tax": self.tax.key, "calculation": self.computation.id if self.computation else None,
                       "declaration": self.declaration.id if self.declaration else None, "mapping": MAPPING_VERSION,
                       "schema": self.schema_status, "invalid_sources": self.invalid_sources,
                       "source_register": register_digest(RETURN_REGISTER)})


def context(session: Session, case: CaseRow, tax: TaxContext | None = None) -> ReturnContext:
    tax = tax or tax_context(session, case)
    computation = latest_computation(session, case)
    status = review_status(session, computation, tax)[0] if computation else None
    declaration = latest_declaration(session, case)
    invalid = current_sources(session, case, declaration_sources(declaration.record)) if declaration else []
    schema_status, _ = load_schema(os.environ.get("VELORA_ITR_SCHEMA_DIR", ""), case.target_form)
    return ReturnContext(tax, computation, status, declaration, invalid, schema_status)


def credit_events(session: Session, snapshot_id: str) -> list[dict]:
    rows = session.execute(select(ReconciliationGroupRow, ConsolidatedFactRow).join(
        ConsolidatedFactRow, ReconciliationGroupRow.id == ConsolidatedFactRow.group_id
    ).where(ReconciliationGroupRow.snapshot_id == snapshot_id, ReconciliationGroupRow.category.in_(CREDIT_NAMES))
        .order_by(ReconciliationGroupRow.category, ReconciliationGroupRow.key))
    return [{"id": group.id, "category": group.category, "identity": group.identity,
             "amount": money(fact.amount_minor), "currency": fact.currency, "sources": fact.provenance}
            for group, fact in rows]


def generate(session: Session, current: ReturnContext) -> tuple[ReturnDraftRow, bool]:
    case = current.tax.case
    approved = current.computation
    if not current.ready:
        raise ReturnConflict("Generate a return draft from a current CA-approved AY 2026–27 computation.")
    expected = current.tax.evaluate(current.tax.declarations["regime"])["computation"]
    if (approved.record["result"]["status"] != "COMPLETE_PREVIEW" or approved.record["result"] != expected
            or approved.record["financial_totals"] != current.tax.financial.profile["totals"]):
        raise ReturnConflict("The approved computation differs from its current verified inputs. Recompute and obtain CA approval.")
    existing = session.scalar(select(ReturnDraftRow).where(ReturnDraftRow.case_id == case.id,
                                                           ReturnDraftRow.input_digest == current.key))
    if existing:
        return existing, False
    previous = latest_draft(session, case)
    versions = {"financial_snapshot_id": current.tax.financial.id, "financial_version": current.tax.financial.version,
                "computation_id": approved.id, "computation_version": approved.version,
                "tax_declaration_version": current.tax.declaration.version, "tax_rules_version": approved.rules_version,
                "return_declaration_version": current.declaration.version if current.declaration else None}
    declaration = declaration_view(current.declaration) if current.declaration else None
    record = compose_draft(computation=approved.record, versions=versions, declaration=declaration,
                           expected_pan=case.facts.get("taxpayer_pan"),
                           groups=credit_events(session, current.tax.financial.id), stale_sources=current.invalid_sources)
    row = ReturnDraftRow(case_id=case.id, computation_id=approved.id, declaration_id=declaration["id"] if declaration else None,
                         version=previous.version + 1 if previous else 1, mapping_version=MAPPING_VERSION,
                         input_digest=current.key, record=minimise_draft(record))
    session.add(row)
    session.flush()
    return row, True


def review_events(session: Session, draft: ReturnDraftRow) -> list[ReturnReviewRow]:
    return list(session.scalars(select(ReturnReviewRow).where(ReturnReviewRow.draft_id == draft.id)
                                .order_by(ReturnReviewRow.version)))


def event_view(row: ReturnReviewRow) -> dict:
    return {"id": row.id, "action": row.action, "version": row.version, "actor_id": row.actor_id,
            "created_at": iso_time(row.created_at), **row.record}


def draft_status(draft: ReturnDraftRow, current: ReturnContext,
                 events: list[ReturnReviewRow]) -> dict:
    approval = finalized = None
    acknowledged, confirmed, corrections = {}, {}, []
    for event in events:
        if event.action == "ACKNOWLEDGE_FINDING":
            acknowledged[event.record["finding_id"]] = event.id
        elif event.action == "CONFIRM_FIELD":
            confirmed[event.record["field"]] = event.id
        elif event.action == "REQUEST_CORRECTION":
            corrections.append(event)
            approval = None
        elif event.action == "APPROVE":
            approval = event
        elif event.action == "FINALIZE":
            finalized = event
    blockers = [item for item in draft.record["validation"]["findings"] if item["severity"] == "BLOCKING"]
    reviews = [item for item in draft.record["validation"]["findings"]
               if item["severity"] == "REVIEW" and item["id"] not in acknowledged]
    stale = not current.ready or draft.input_digest != current.key
    if finalized:
        lifecycle = "FINALIZED"
    elif stale:
        lifecycle = "STALE"
    elif corrections:
        lifecycle = "CHANGES_REQUESTED"
    elif blockers:
        lifecycle = "BLOCKED"
    elif approval:
        lifecycle = "APPROVED"
    else:
        lifecycle = "AWAITING_CA_REVIEW"
    ready_for_decision = not (blockers or reviews or corrections or stale or finalized)
    return {"status": lifecycle, "stale": stale, "current": not stale, "review_version": len(events),
            "blocking_count": len(blockers), "mandatory_reviews_pending": len(reviews),
            "acknowledged_findings": acknowledged, "confirmed_fields": confirmed,
            "correction_requests": len(corrections),
            "correction_recipients": sorted({evt.record.get("recipient", "CA") for evt in corrections}),
            "approval_allowed": bool(ready_for_decision and approval is None),
            "internal_finalization_allowed": bool(ready_for_decision and approval),
            "approval": event_view(approval) if approval else None,
            "finalization": event_view(finalized) if finalized else None}


def decide(session: Session, draft: ReturnDraftRow, current: ReturnContext, action: str, record: dict,
           expected_review_version: int, actor_id: str) -> tuple[ReturnReviewRow, bool]:
    events = review_events(session, draft)
    state = draft_status(draft, current, events)
    if state["stale"]:
        raise ReturnConflict("The draft is stale. Generate a fresh draft from a current approved computation.")
    if (events and expected_review_version == len(events) - 1 and events[-1].action == action
            and {key: value for key, value in events[-1].record.items() if key != "release_evidence"} == record
            and events[-1].actor_id == actor_id):
        return events[-1], False
    if state["finalization"]:
        raise ReturnConflict("The finalized draft and its review history are immutable.")
    if expected_review_version != len(events):
        raise ReturnConflict("Fetch the current draft review version before recording another decision.")
    if record.get("field") and record["field"] not in draft.record["fields"]:
        raise ReturnConflict("Select a field in this draft.")
    if action == "CONFIRM_FIELD":
        field = draft.record["fields"][record["field"]]
        if field["state"] in {"MISSING", "UNKNOWN"}:
            raise ReturnConflict("Resolve missing or unknown evidence before confirming this field.")
    if action == "ACKNOWLEDGE_FINDING":
        finding_id = record["finding_id"]
        warnings = {item["id"] for item in draft.record["validation"]["findings"] if item["severity"] == "REVIEW"}
        if finding_id not in warnings or finding_id in state["acknowledged_findings"]:
            raise ReturnConflict("Only an outstanding mandatory review finding can be acknowledged.")
    if action == "APPROVE" and not state["approval_allowed"]:
        raise ReturnConflict("Resolve blocking findings, mandatory reviews and correction requests before approval.")
    if action == "FINALIZE" and not state["internal_finalization_allowed"]:
        raise ReturnConflict("Finalize only a current approved draft with no outstanding validation or corrections.")
    if action in {"APPROVE", "FINALIZE"}:
        evidence = evidence_status(session, draft.case_id, draft.record["assessment_year"], draft.record)
        if any(item["status"] != "CA_VERIFIED" for item in evidence):
            raise ReturnConflict("Verify the draft's referenced document revisions and fields before approval or finalization.")
        if action == "FINALIZE":
            record = record | {"release_evidence": evidence}
    row = ReturnReviewRow(draft_id=draft.id, version=len(events) + 1, actor_id=actor_id, action=action, record=record)
    session.add(row)
    session.flush()
    return row, True


def summary(draft: ReturnDraftRow, state: dict) -> dict:
    return {"id": draft.id, "version": draft.version, "case_id": draft.case_id, "form": draft.record["form"],
            "assessment_year": draft.record["assessment_year"], "mapping_version": draft.mapping_version,
            "versions": draft.record["versions"], "created_at": iso_time(draft.created_at), **state}


def draft_view(draft: ReturnDraftRow, state: dict) -> dict:
    return {**minimise_draft(draft.record), **summary(draft, state),
            "export_capabilities": export_capability(draft.record, draft.record["validation"]["schema"])}


def readiness(session: Session, case: CaseRow) -> tuple[dict, dict | None]:
    current = context(session, case)
    draft = latest_draft(session, case)
    state = draft_status(draft, current, review_events(session, draft)) if draft else None
    result = {"case_id": case.id, "assessment_year": case.assessment_year, "target_form": case.target_form,
              "generation_allowed": current.ready,
              "current_computation_status": current.computation_status or "NOT_RUN",
              "return_declaration_version": current.declaration.version if current.declaration else 0,
              "draft_id": draft.id if draft else None, "draft_version": draft.version if draft else None,
              "status": state["status"] if state else "NOT_GENERATED", "stale": state["stale"] if state else False,
              "internal_finalization_allowed": state["internal_finalization_allowed"] if state else False,
              "official_export_allowed": bool(state and state["finalization"] and not state["stale"] and session.scalar(
                  select(OfficialExportRow.id).where(OfficialExportRow.draft_id == draft.id).limit(1))),
              "filing_ready": False}
    return result, state


def notification_findings(readiness_state: dict, review: dict | None) -> list[dict]:
    if review is None:
        return []
    draft_id = readiness_state["draft_id"]
    status = review["status"]
    messages = {
        "BLOCKED": "Review the return draft's validation findings and collect the required declarations.",
        "AWAITING_CA_REVIEW": "Review the current return draft and resolve any mandatory reviews.",
        "APPROVED": "Finalize the approved internal return when the review is complete.",
    }
    if review["stale"]:
        return [{"code": "RETURN_DRAFT_STALE", "key": draft_id, "recipients": ["CA"],
                 "message": "Approved evidence or return declarations changed. Generate a new return draft.",
                 "context": {"draft_id": draft_id}}]
    if status == "CHANGES_REQUESTED":
        return [{"code": "RETURN_CORRECTION", "key": draft_id,
                 "recipients": sorted(set(["CA", *review["correction_recipients"]])),
                 "message": "The assigned CA requested changes to the return evidence or declarations.",
                 "context": {"draft_id": draft_id}}]
    if status in messages:
        return [{"code": "RETURN_DRAFT_REVIEW", "key": draft_id, "recipients": ["CA"],
                 "message": messages[status], "context": {"draft_id": draft_id}}]
    return []
