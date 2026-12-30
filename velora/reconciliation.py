"""Deterministic, case-scoped reconciliation of individually verified observations."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CaseRow, DocumentRow, new_id
from .financial_models import (
    CaResolutionRow, ConsolidatedFactRow, FinancialObservationRow, FinancialSnapshotRow,
    FinancialSourceRow, ReconciliationConflictRow, ReconciliationGroupRow,
)
from .pdf_ingest import assessment_year

RULES = "reconciliation-2026-27-v2"
VERIFIED = {"CONFIRMED", "CORRECTED"}
ANTI_MASK = re.compile(r"[*•]|x{2,}", re.I)
COMPLETE = {"NATIVE_EXTRACTED", "OCR_EXTRACTED"}

FIELD_MAP = {
    "FORM_16": {"gross_salary": "salary", "tds": "tds"},
    "FORM_16A": {"tds": "tds"},
    "FORM_26AS": {"tds": "tds", "tcs": "tcs", "advance_tax": "advance_tax", "self_assessment_tax": "self_assessment_tax",
                  "tax_credits": "credit_control"},
    "AIS": {
        "gross_salary": "salary", "ais_reported_salary": "salary", "ais_modified_salary": "salary",
        "interest_income": "interest", "ais_reported_interest": "interest", "ais_modified_interest": "interest",
        "tds": "tds", "ais_reported_tds": "tds", "ais_modified_tds": "tds",
    },
    "INTEREST_CERTIFICATE": {"interest_income": "interest", "tds": "tds"},
    "TURNOVER_SUMMARY": {"turnover": "turnover", "professional_receipts": "professional_receipts"},
}
for alternative, template in {
    "CA_APPROVED_SALARY_SUMMARY": "FORM_16", "CA_APPROVED_INTEREST_SUMMARY": "INTEREST_CERTIFICATE",
    "CA_APPROVED_TAX_INFORMATION": "AIS", "CA_APPROVED_TAX_CREDIT_SUMMARY": "FORM_26AS",
    "CA_APPROVED_TURNOVER_SUMMARY": "TURNOVER_SUMMARY",
}.items():
    FIELD_MAP[alternative] = FIELD_MAP[template]

OUTPUT_CATEGORIES = {
    "salary_income": {"salary"}, "bank_interest": {"interest"}, "business_turnover": {"turnover"},
    "professional_receipts": {"professional_receipts"}, "tax_credits": {"tds", "tcs", "advance_tax", "self_assessment_tax"},
    "tds": {"tds"}, "tcs": {"tcs"}, "advance_tax": {"advance_tax"}, "self_assessment_tax": {"self_assessment_tax"},
}
REASONS = {
    "DUPLICATE_REPORTING": "Matching verified observations report the same identified financial event.",
    "AMOUNT_MISMATCH": "Verified observations disagree for the same identified financial event.",
    "MISSING_SUPPORTING_EVIDENCE": "A disclosed category is missing reconciled supporting evidence.",
    "TAXPAYER_IDENTITY_MISMATCH": "A document taxpayer identifier conflicts with the case.",
    "TAXPAYER_IDENTITY_UNVERIFIED": "This observation needs a confirmed taxpayer identifier.",
    "INCORRECT_FINANCIAL_YEAR": "A reported period conflicts with the case assessment year.",
    "UNVERIFIED_FINANCIAL_FIELD": "The source document and applicable field need CA verification.",
    "AMBIGUOUS_REPORTING_SOURCE": "Source identity or period does not establish a distinct financial event.",
    "UNSUPPORTED_INCOME_CATEGORY": "A disclosed category is outside the currently supported workflow.",
    "PROFILE_EVIDENCE_MISMATCH": "An observed amount conflicts with a declared profile fact.",
    "CREDIT_CONTROL_MISMATCH": "The verified credit control differs from the reconciled supported entries.",
}


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def minor(value: str) -> int:
    return int(Decimal(value) * 100)


def money(value: int | None) -> str | None:
    return f"{Decimal(value).scaleb(-2):.2f}" if value is not None else None


def latest_snapshot(session: Session, case_id: str) -> FinancialSnapshotRow | None:
    return session.scalar(select(FinancialSnapshotRow).where(FinancialSnapshotRow.case_id == case_id)
                          .order_by(FinancialSnapshotRow.version.desc()).limit(1))


@dataclass
class Observation:
    id: str
    document: DocumentRow
    field: str
    category: str
    amount: int | None
    data: dict
    identity: dict | None
    issue: str | None
    attributes: dict

    @property
    def reference(self) -> dict:
        return {
            "document_id": self.document.id, "document_revision": self.document.revision, "field": self.field,
            "pages": sorted({source["page"] for source in self.data.get("sources", [])}),
        }


def observation(case: CaseRow, doc: DocumentRow, fields: dict, field: str, category: str) -> Observation | None:
    evidence = fields.get(field)
    if not evidence or evidence["verification_status"] == "REJECTED":
        return None
    value = evidence.get("value")
    if value is None and evidence.get("validation_status") == "MISSING":
        return None

    def verified(name: str) -> str | None:
        entry = fields.get(name, {})
        return entry.get("value") if entry.get("verification_status") in VERIFIED else None

    expected_pan = case.facts.get("taxpayer_pan")
    reported_pan = fields.get("pan", {}).get("value")
    current_year = case.assessment_year
    current_fy = assessment_year(int(current_year[:4]) - 1)
    source_ay = fields.get("assessment_year", {}).get("value")
    source_fy = fields.get("financial_year", {}).get("value")
    issues = set(doc.processing.get("issues", []))

    reporting_entity = verified("tan")
    period = verified("reporting_period")
    event = verified("event_reference")
    if category == "interest":
        bank, account = verified("bank_name"), verified("account_reference")
        reporting_entity = f"{bank.casefold()}:{account.casefold()}" if bank and account and not ANTI_MASK.search(account) else None
    if category in {"turnover", "professional_receipts"}:
        reporting_entity = verified("business_reference")
    if category in {"advance_tax", "self_assessment_tax", "credit_control"}:
        reporting_entity = verified("pan") or case.client_id
    if not period and not event and category not in {"tds", "tcs", "advance_tax", "self_assessment_tax"}:
        period = "ANNUAL"
    if category == "tds" and doc.kind in {"FORM_16", "CA_APPROVED_SALARY_SUMMARY"} and not period and not event:
        period = "ANNUAL"

    issue = None
    if "CLIENT_MISMATCH" in issues or (expected_pan and reported_pan and expected_pan != reported_pan):
        issue = "TAXPAYER_IDENTITY_MISMATCH"
    elif {"WRONG_PERIOD", "MIXED_PERIOD"} & issues or any(actual and actual != expected for actual, expected in (
        (doc.assessment_year, current_year), (source_ay, current_year), (source_fy, current_fy),
    )):
        issue = "INCORRECT_FINANCIAL_YEAR"
    elif (doc.status != "CA_VERIFIED" or doc.processing.get("status") not in COMPLETE or not doc.assessment_year
          or evidence["verification_status"] not in VERIFIED or evidence.get("validation_status") != "VALID"
          or value is None or "MIXED_CLASSIFICATION" in issues):
        issue = "UNVERIFIED_FINANCIAL_FIELD"
    elif expected_pan and verified("pan") != expected_pan:
        issue = "TAXPAYER_IDENTITY_UNVERIFIED"

    identity = None
    if category not in {"credit_control", "advance_tax", "self_assessment_tax"} and not reporting_entity:
        issue = issue or "AMBIGUOUS_REPORTING_SOURCE"
    elif category in {"advance_tax", "self_assessment_tax"} and (not event or not verified("payment_date")):
        issue = issue or "AMBIGUOUS_REPORTING_SOURCE"
    elif category == "tds" and not event and period not in {"ANNUAL", "Q1", "Q2", "Q3", "Q4"}:
        issue = issue or "AMBIGUOUS_REPORTING_SOURCE"
    elif category == "tcs" and not event:
        issue = issue or "AMBIGUOUS_REPORTING_SOURCE"
    if issue is None:
        identity = {"category": category, "reporting_entity": reporting_entity, "period": period or "EVENT",
                    "event_reference": event.casefold() if event else None,
                    "payment_date": verified("payment_date") if category in {"advance_tax", "self_assessment_tax"} else None}
    attributes = {
        "case_id": case.id, "client_id": case.client_id, "taxpayer_pan": reported_pan,
        "assessment_year": source_ay or doc.assessment_year, "financial_year": source_fy,
        "case_financial_year": current_fy,
        "reporting_entity": reporting_entity, "reporting_period": period, "event_reference": event,
        "payment_date": fields.get("payment_date", {}).get("value"), "tan": fields.get("tan", {}).get("value"),
        "employer_name": fields.get("employer_name", {}).get("value"),
        "deductor_name": fields.get("deductor_name", {}).get("value"),
        "bank_name": fields.get("bank_name", {}).get("value"),
        "account_reference": fields.get("account_reference", {}).get("value"),
        "document_status": doc.status, "verification_status": evidence["verification_status"],
        "validation_status": evidence["validation_status"],
        "evidence_kind": ("AIS_MODIFIED" if field.startswith("ais_modified_") else
                          "AIS_REPORTED" if doc.kind == "AIS" else "DOCUMENT_OBSERVATION"),
        "ais_feedback": fields.get("ais_feedback"), "issue": issue,
    }
    return Observation(new_id(), doc, field, category, minor(value) if value is not None else None, evidence,
                       identity, issue, attributes)


def reconcile(session: Session, case: CaseRow, documents: list[DocumentRow]) -> tuple[FinancialSnapshotRow, bool]:
    """Snapshot a new source state under the caller's case write lock."""
    previous = latest_snapshot(session, case.id)
    resolutions = session.scalars(select(CaResolutionRow).where(CaResolutionRow.case_id == case.id)
                                  .order_by(CaResolutionRow.created_at, CaResolutionRow.id)).all()
    state = digest({
        "rules": RULES, "profile": case.facts, "checklist": case.snapshot["checklist"],
        "documents": [(doc.id, doc.revision, doc.status) for doc in documents],
        "resolutions": [entry.id for entry in resolutions],
    })
    if previous is not None and previous.digest == state:
        return previous, False

    snapshot = FinancialSnapshotRow(id=new_id(), case_id=case.id, version=previous.version + 1 if previous else 1,
                                    rules=RULES, digest=state, profile={})
    session.add(snapshot)
    session.flush()
    observations = []
    for doc in documents:
        if doc.status == "REJECTED":
            continue
        fields = doc.processing.get("fields", {})
        found = [observation(case, doc, fields, field, category)
                 for field, category in FIELD_MAP.get(doc.kind, {}).items()]
        found = [item for item in found if item is not None]
        if not found:
            continue
        source = FinancialSourceRow(id=new_id(), snapshot_id=snapshot.id, document_id=doc.id,
                                     document_revision=doc.revision, checksum=doc.sha256, kind=doc.kind)
        session.add(source)
        session.flush()
        observations.extend(found)
        session.add_all(FinancialObservationRow(id=item.id, snapshot_id=snapshot.id, source_id=source.id,
                        category=item.category, field=item.field, amount_minor=item.amount, currency="INR",
                        attributes=item.attributes, evidence=item.data.get("sources", [])) for item in found)
    session.flush()
    snapshot.profile = assemble(session, case, snapshot, observations, resolutions)
    return snapshot, True


def conflict_signature(items: list[Observation]) -> str:
    return digest(sorted((item.document.id, item.document.revision, item.field, item.amount) for item in items))


def assemble(session: Session, case: CaseRow, snapshot: FinancialSnapshotRow,
             observations: list[Observation], resolutions: list[CaResolutionRow]) -> dict:
    votes = {(entry.conflict_key, entry.signature): entry for entry in resolutions}
    conflicts = []
    selected = defaultdict(list)
    groups = defaultdict(list)
    overlap = defaultdict(list)
    controls = []

    def issue(code: str, category: str, key_part, items: list[Observation], severity="BLOCKING",
              status="OPEN") -> tuple[ReconciliationConflictRow, CaResolutionRow | None]:
        key = digest([case.id, code, category, key_part])[:32]
        signature = conflict_signature(items)
        decision = votes.get((key, signature)) if code == "AMOUNT_MISMATCH" else None
        row = ReconciliationConflictRow(id=new_id(), snapshot_id=snapshot.id, key=key, signature=signature,
                                        code=code, category=category, severity=severity,
                                        status="RESOLVED" if decision else status, reason=REASONS[code],
                                        assigned_ca=case.ca_id, observation_ids=[item.id for item in items])
        session.add(row)
        conflicts.append(row)
        return row, decision

    for item in observations:
        if item.issue:
            issue(item.issue, item.category, [item.document.id, item.field], [item])
        elif item.category == "credit_control":
            controls.append(item)
        else:
            key = digest(item.identity)[:32]
            groups[key].append(item)
            overlap[(item.category, item.identity["reporting_entity"])].append(item)

    overlapping = set()
    for (category, entity), rows in overlap.items():
        annual = [item for item in rows if item.identity["period"] == "ANNUAL" and not item.identity["event_reference"]]
        events = [item for item in rows if item not in annual]
        if annual and events:
            overlapping.update(item.id for item in rows)
            issue("AMBIGUOUS_REPORTING_SOURCE", category, [entity, "annual"], rows)
            continue
        for quarter in ("Q1", "Q2", "Q3", "Q4"):
            aggregate = [item for item in rows if item.identity["period"] == quarter and not item.identity["event_reference"]]
            details = [item for item in events if item.identity["event_reference"]
                       and item.identity["period"] in {quarter, "EVENT"}]
            if aggregate and details:
                overlapping.update(item.id for item in aggregate + details)
                issue("AMBIGUOUS_REPORTING_SOURCE", category, [entity, quarter], aggregate + details)
        by_event = defaultdict(list)
        for item in events:
            if item.identity["event_reference"]:
                by_event[item.identity["event_reference"]].append(item)
        for reference, entries in by_event.items():
            if len({(item.identity["period"], item.identity["payment_date"]) for item in entries}) > 1:
                overlapping.update(item.id for item in entries)
                issue("AMBIGUOUS_REPORTING_SOURCE", category, [entity, "event", reference], entries)

    facts_to_add = []
    for key, items in sorted(groups.items()):
        group = ReconciliationGroupRow(id=new_id(), snapshot_id=snapshot.id, key=key,
                                       category=items[0].category, identity=items[0].identity,
                                       observation_ids=[item.id for item in items])
        session.add(group)
        if any(item.id in overlapping for item in items):
            continue
        amounts = {item.amount for item in items}
        method = "SOURCE"
        decision = None
        if len(amounts) > 1:
            _, decision = issue("AMOUNT_MISMATCH", group.category, key, items)
            if decision is None:
                continue
            amount, method = decision.amount_minor, decision.action
        else:
            amount = next(iter(amounts))
            if len(items) > 1:
                issue("DUPLICATE_REPORTING", group.category, key, items, "INFO", "AUTO_MATCHED")
                method = "MATCHED_DUPLICATE"
        provenance = [item.reference | {"role": "SUPPORTING"} for item in items]
        if decision:
            original = session.get(FinancialObservationRow, decision.observation_id)
            source = session.get(FinancialSourceRow, original.source_id)
            for evidence in provenance:
                chosen = evidence["document_id"] == source.document_id and evidence["field"] == original.field
                evidence["role"] = "CA_SELECTED_SOURCE" if chosen else "COMPETING_SOURCE"
                evidence["resolution_id"] = decision.id
        selected[group.category].append((amount, provenance))
        facts_to_add.append(ConsolidatedFactRow(snapshot_id=snapshot.id, group_id=group.id, amount_minor=amount,
                                                 currency="INR", method=method, provenance=provenance))
    session.flush()
    session.add_all(facts_to_add)

    profile_names = {"salary": "salary", "interest": "interest", "tds": "tax_credits",
                     "advance_tax": "tax_credits", "self_assessment_tax": "tax_credits", "tcs": "tax_credits",
                     "turnover": "business", "professional_receipts": "business"}
    for category, name in profile_names.items():
        if case.facts.get(name) is False and any(amount != 0 for amount, _ in selected[category]):
            issue("PROFILE_EVIDENCE_MISMATCH", category, name, [item for item in observations if item.category == category])
    if case.facts.get("unsupported_income") or (case.target_form == "ITR-1" and case.facts.get("business")):
        issue("UNSUPPORTED_INCOME_CATEGORY", "eligibility", "scope", [])

    required = {"salary": {"salary"}, "interest": {"interest"}, "tax_credits": OUTPUT_CATEGORIES["tax_credits"],
                "business": {"turnover", "professional_receipts"}}
    for name, categories in required.items():
        if case.facts.get(name) is True and not any(selected[category] for category in categories):
            issue("MISSING_SUPPORTING_EVIDENCE", name, name, [])
    credit_categories = OUTPUT_CATEGORIES["tax_credits"]
    credit_sum = sum(amount for category in credit_categories for amount, _ in selected[category])
    if controls and any(selected[category] for category in credit_categories):
        if any(item.amount != credit_sum for item in controls):
            issue("CREDIT_CONTROL_MISMATCH", "tax_credits", "aggregate", controls + [
                item for item in observations if item.category in credit_categories
            ])

    open_conflicts = [row for row in conflicts if row.status == "OPEN"]
    blocked = {row.category for row in open_conflicts if row.severity == "BLOCKING"}
    totals = {}
    for name, categories in OUTPUT_CATEGORIES.items():
        facts = [fact for category in sorted(categories) for fact in selected[category]]
        affected = (categories | ({"tax_credits", "credit_control"} if name == "tax_credits" else set()))
        field = profile_names[sorted(categories)[0]]
        declared = case.facts.get(field)
        if not facts or affected & blocked:
            amount = None
            status = "NOT_APPLICABLE" if declared is False and not affected & blocked else "UNKNOWN"
        else:
            amount = sum(value for value, _ in facts)
            status = "VERIFIED"
        totals[name] = {"value": money(amount), "status": status, "currency": "INR",
                        "provenance": [entry for _, refs in facts for entry in refs] if amount is not None else []}
    base_ready = case.snapshot["readiness"] == "EVIDENCE_READY_FOR_CA"
    financial_ready = not blocked and base_ready
    return {
        "case_id": case.id, "assessment_year": case.assessment_year, "snapshot_version": snapshot.version,
        "rules_version": RULES, "target_form": case.target_form,
        "taxpayer_category": "RESIDENT_INDIVIDUAL" if case.facts.get("resident_individual") is True else None,
        "totals": totals, "declared_categories": {name: case.facts.get(name) for name in required},
        "missing_evidence": [item["key"] for item in case.snapshot["checklist"] if item["status"] in
                             {"MISSING", "NEEDS_REVIEW", "APPLICABILITY_UNKNOWN"}],
        "unresolved_conflicts": [{"id": row.id, "key": row.key, "code": row.code, "category": row.category,
                                  "severity": row.severity, "reason": row.reason} for row in open_conflicts],
        "reconciliation_status": "RECONCILED" if financial_ready else "BLOCKED",
        "tax_computation_ready": False,
        "tax_computation_blockers": ([] if financial_ready else ["FINANCIAL_RECONCILIATION_REQUIRED"]) +
                                    ["FULL_FORM_ELIGIBILITY_VALIDATION_REQUIRED"],
    }


def notification_findings(snapshot: FinancialSnapshotRow) -> list[dict]:
    return [{"code": "RECONCILIATION_REVIEW", "key": item["key"], "recipients": ["CA"],
             "message": item["reason"], "context": {"conflict_code": item["code"], "category": item["category"]}}
            for item in snapshot.profile["unresolved_conflicts"]]
