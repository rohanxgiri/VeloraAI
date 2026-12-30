"""Answer draft questions with the authorized draft and its stored citations."""

import re

from sqlalchemy.orm import Session

from .db import CaseRow
from .knowledge import Scope
from .return_case import context, draft_status, latest_draft, review_events

TOPIC = re.compile(r"\b(?:draft|return fields?|schedule bp|return declarations|return validation|form was selected)\b"
                   r"|\b(?:missing|fail\w*|block\w*)\b.*\b(?:return|itr[- ]?[14])\b"
                   r"|\breturn\b.*\b(?:missing|fail\w*|block\w*)\b", re.I)
FORM = re.compile(r"\b(?:why|which)\b.*\b(?:form|itr[- ]?[14])\b", re.I)
VALIDATION = re.compile(r"\b(?:missing|fail\w*|invalid\w*|validation|block\w*|declarations)\b", re.I)
FIELDS = (
    (r"\bgross salar\w*", "gross_salary"), (r"\b(?:taxable income|total income)\b", "taxable_income"),
    (r"\bstandard deduction\b", "salary_standard_deduction"), (r"\bpresumptive (?:profit|income)\b", "presumptive_income"),
    (r"\b(?:receipts|turnover)\b", "business_receipts"), (r"\bbank interest\b", "bank_interest"),
    (r"\b(?:refund|refundable)\b", "refund"), (r"\b(?:tax payable|balance payable|tax liability)\b", "tax_payable"),
    (r"\b(?:tds|withholding)\b", "credit_tds"), (r"\b(?:cess)\b", "cess"),
)


def explain(session: Session, case: CaseRow, scope: Scope, question: str) -> tuple[str, str, list] | None:
    if not TOPIC.search(question) and not FORM.search(question):
        return None
    # Keep generic eligibility questions with the existing tax assistant.
    if not TOPIC.search(question) and not re.search(r"\b(?:select\w*|choos\w*|chosen|return form)\b", question, re.I):
        return None
    insufficient = ("INSUFFICIENT_EVIDENCE", "There is no current shared return draft for this explanation.", [])
    assigned = case.ca_id if scope.actor_role == "CA" else case.client_id
    if case.id != scope.case_id or scope.actor_id != assigned or case.ca_id != scope.organization_id:
        return insufficient
    draft = latest_draft(session, case)
    if not draft:
        if VALIDATION.search(question):
            current = context(session, case)
            if current.ready:
                message = "An approved computation is available. Generate a draft to validate the return declarations."
            else:
                message = "The return needs a current CA-approved computation before Velora can validate draft fields."
            return "ANSWERED", message + " [1]", [{"space": "CASE_RETURN_READINESS", "case_id": case.id,
                                                   "assessment_year": case.assessment_year,
                                                   "computation_status": current.computation_status}]
        return insufficient
    state = draft_status(draft, context(session, case), review_events(session, draft))
    if state["stale"] or scope.actor_role != "CA" and not state["finalization"]:
        return insufficient
    record = draft.record
    form = record["form"]
    citation = {"space": "RETURN_DRAFT", "case_id": case.id, "draft_id": draft.id, "draft_version": draft.version,
                "assessment_year": record["assessment_year"], **record["versions"]}
    source_key = form.replace("-", "")
    official = []
    for item in record["statutory_sources"]:
        if item.get("id") in {source_key + "_SCHEMA", source_key + "_VALIDATION", "NOTIFIED_FORMS"}:
            official.append({"space": "OFFICIAL", "assessment_year": record["assessment_year"],
                             "source_id": item["id"], "url": item["url"]})
    if FORM.search(question):
        eligibility = next(item for item in record["eligibility"] if item["form"] == form)
        explanation = f"The draft uses {form}. Its stored eligibility decision is {eligibility['status'].lower().replace('_', ' ')}."
        scheme = record["computation"].get("presumptive")
        if scheme:
            explanation += f" The approved computation uses Section {scheme['scheme']} on verified receipts."
        else:
            explanation += " The approved computation is for supported ordinary income of a resident individual."
        return "ANSWERED", explanation + " [1] [2]", [citation, *official]
    if VALIDATION.search(question):
        blocking = [item["message"] for item in record["validation"]["findings"]
                    if item["severity"] == "BLOCKING" or (item["severity"] == "REVIEW"
                    and item["id"] not in state["acknowledged_findings"])]
        if state["correction_requests"]:
            blocking.append("The assigned CA recorded a correction request. Review the case inbox and draft history.")
        message = " ".join(blocking[:8]) if blocking else "The current draft has no outstanding validation findings."
        return "ANSWERED", message + " [1]", [citation, *official]
    key = next((field for pattern, field in FIELDS if re.search(pattern, question, re.I)
                or re.search(r"\b" + field + r"\b", question, re.I)), None)
    field = record["fields"].get(key)
    if field and field["value"] is not None:
        evidence = record["evidence_groups"]
        support = {group: evidence.get(group, []) for group in field["provenance"]["evidence_groups"]}
        citation |= {"field": key, "official_paths": field["official_paths"]}
        if scope.actor_role == "CA":
            citation["support"] = support
        return ("ANSWERED", f"{field['label']} is INR {field['value']} in the stored draft, from "
                f"financial profile v{citation['financial_version']} and computation v{citation['computation_version']}. [1] [2]",
                [citation, *official])
    if re.search(r"\b(?:computation|populat\w*|map\w*)\b", question, re.I):
        return ("ANSWERED", f"The draft links each mapped amount to the stored computation v{citation['computation_version']} "
                "and its reconciliation evidence. Gross total income, allowable deductions, taxable income and the tax "
                "balance each have distinct return field references. [1] [2]", [citation, *official])
    return insufficient
