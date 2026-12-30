"""Read-only answers grounded in case SQL or validated retrieval citations."""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CaseRow, DocumentRow
from .knowledge import INSTRUCTIONS, Knowledge, Scope, keywords
from .reconciliation import VERIFIED, latest_snapshot
from .return_explain import explain as explain_return
from .structured import MONEY, document_fields
from .tax_explain import explain as explain_tax

KINDS = (
    (r"\bform\s*16\s*a\b", "FORM_16A"), (r"\bform\s*16\b", "FORM_16"),
    (r"\b(?:form\s*26\s*as|26as)\b", "FORM_26AS"), (r"\b(?:ais|annual information statement)\b", "AIS"),
    (r"\binterest certificate\b", "INTEREST_CERTIFICATE"), (r"\bbank statement\b", "BANK_STATEMENT"),
    (r"\b(?:prior return|prior itr)\b", "PRIOR_ITR"), (r"\bturnover summary\b", "TURNOVER_SUMMARY"),
)
METRICS = (
    (r"\btds\b|\btax deducted\b", "tds"),
    (r"\bself[- ]assessment tax\b", "self_assessment_tax"), (r"\badvance tax\b", "advance_tax"),
    (r"\btax credits?\b", "tax_credits"), (r"\bprofessional receipts\b", "professional_receipts"),
    (r"\b(?:turnover|business receipts)\b", "business_turnover"), (r"\binterest\b", "bank_interest"),
    (r"\b(?:salary|salaries|employer income)\b", "salary_income"),
)
LOCATION = re.compile(r"\b(?:stated|shown|printed|certificate|which page|source|where)\b", re.I)
TOTAL = re.compile(r"\b(?:total|reconciled|consolidated|across|combined)\b", re.I)
MUTATION = re.compile(r"(?i)^\s*(?:please\s+)?(?:approve|reject|resolve|change|edit|file|submit|delete|grant|override|finali[sz]e)\b")
UNSUPPORTED = re.compile(r"(?i)\b(?:tax liability|taxable income|calculate my tax|estimated tax due|compute my tax|refund amount)\b")


def response(status: str, answer: str, citations: list[dict] | None = None, *, method="CASE_SQL") -> dict:
    return {"status": status, "answer": answer, "method": method, "citations": citations or []}


def insufficient(method="CASE_SQL") -> dict:
    return response("INSUFFICIENT_EVIDENCE", "There is insufficient evidence to answer this question.", method=method)


def document_citation(case: CaseRow, document: DocumentRow, page: int | None = None, **location) -> dict:
    return {"space": "CASE", "case_id": case.id, "document_id": document.id, "document_revision": document.revision,
            "kind": document.kind, "page": page, "document_status": document.status, **location}


def case_answer(session: Session, case: CaseRow, claim: Scope, question: str) -> dict | None:
    q = question.casefold()
    draft_explanation = explain_return(session, case, claim, question)
    if draft_explanation is not None:
        status, text, citations = draft_explanation
        return response(status, text, citations, method="CASE_RETURN_SQL")
    explanation = explain_tax(session, case, claim, question)
    if explanation is not None:
        status, text, citations = explanation
        return response(status, text, citations, method="CASE_TAX_SQL")
    if UNSUPPORTED.search(q):
        return insufficient()
    if re.search(r"\b(?:missing evidence|required evidence|discrepanc\w*|conflicts?|(?:need|requir)\w* (?:ca )?review|readiness)\b", q):
        financial = latest_snapshot(session, case.id)
        items = [item["message"] for item in case.snapshot.get("blockers", [])
                 if claim.actor_role == "CA" or "CLIENT" in item["recipients"]]
        if financial and claim.actor_role == "CA":
            items.extend(item["reason"] for item in financial.profile["unresolved_conflicts"])
        if not items:
            return insufficient()
        citation = {"space": "CASE_STATUS", "case_id": case.id,
                    "financial_snapshot": financial.version if financial else None}
        return response("ANSWERED", "\n".join(dict.fromkeys(items)) + " [1]", [citation])

    kind = next((value for pattern, value in KINDS if re.search(pattern, q)), None)
    metric = next((value for pattern, value in METRICS if re.search(pattern, q)), None)
    if metric and (TOTAL.search(q) or (not kind and not LOCATION.search(q))):
        financial = latest_snapshot(session, case.id)
        total = financial.profile["totals"].get(metric) if financial else None
        if not total or total["value"] is None:
            return insufficient()
        citation = {"space": "FINANCIAL_SNAPSHOT", "case_id": case.id, "snapshot_version": financial.version,
                    "field": metric, "support": total["provenance"]}
        return response("ANSWERED", f"Verified {metric.replace('_', ' ')} is INR {total['value']}. [1]", [citation])

    listing = (not metric and not kind and re.search(r"\b(?:documents|files|pdfs)\b", q)
               and re.search(r"\b(?:submitted|uploaded|list|supplied|received)\b", q))
    if listing or kind or metric:
        if not listing and claim.actor_role != "CA":
            return insufficient()
        documents = list(session.scalars(select(DocumentRow).join(CaseRow, CaseRow.id == DocumentRow.case_id)
                         .where(CaseRow.id == claim.case_id, CaseRow.ca_id == claim.organization_id,
                                DocumentRow.status != "REJECTED",
                                (CaseRow.ca_id == claim.actor_id if claim.actor_role == "CA"
                                 else CaseRow.client_id == claim.actor_id))
                         .order_by(DocumentRow.created_at, DocumentRow.id)))
        if listing:
            statements = [f"{doc.original_name} ({doc.kind}, {doc.status}) [{i}]"
                          for i, doc in enumerate(documents[:15], 1)]
            if not statements:
                return insufficient()
            if len(documents) > len(statements):
                statements.append("The document list endpoint shows additional entries.")
            return response("ANSWERED", "\n".join(statements), [document_citation(case, doc) for doc in documents[:15]])
        return field_answer(case, documents, kind, metric)
    return None


def field_answer(case: CaseRow, documents: list[DocumentRow], kind: str | None, metric: str | None) -> dict:
    field_sets = {"salary_income": {"gross_salary", "taxable_salary", "ais_reported_salary", "ais_modified_salary"},
                  "bank_interest": {"interest_income", "ais_reported_interest", "ais_modified_interest"},
                  "business_turnover": {"turnover"}, "professional_receipts": {"professional_receipts"},
                  "tax_credits": {"tds", "tax_credits", "advance_tax", "self_assessment_tax"},
                  "tds": {"tds", "ais_reported_tds", "ais_modified_tds"},
                  "advance_tax": {"advance_tax"}, "self_assessment_tax": {"self_assessment_tax"}}
    citations, statements = [], []
    for doc in documents:
        if kind and kind != doc.kind:
            continue
        for field, item in document_fields(doc).items():
            if metric and field not in field_sets[metric]:
                continue
            if not item["sources"] or item["value"] is None:
                continue
            source = item["sources"][0]
            verified = item["verification_status"] in VERIFIED and doc.status == "CA_VERIFIED"
            state = "CA-verified observation" if verified else "Unverified source observation"
            value = f"INR {item['value']}" if field in MONEY else item["value"]
            citations.append(document_citation(case, doc, source["page"], field=field,
                             verification="VERIFIED_OBSERVATION" if verified else "UNVERIFIED_OBSERVATION",
                             location={key: source.get(key) for key in ("start", "end", "box", "space")}))
            statements.append(f"{state} for {field.replace('_', ' ')}: {value} [{len(citations)}]")
            if len(citations) == 12:
                break
        if len(citations) == 12:
            break
    return response("ANSWERED", "\n".join(statements), citations) if citations else insufficient()


def answer(session: Session, case: CaseRow, claim: Scope, question: str, space: str,
           knowledge: Knowledge | None) -> dict:
    if MUTATION.search(question) or INSTRUCTIONS.search(question):
        return response("REFUSED", "The assistant can only answer questions and cite sources.", method="READ_ONLY")
    if space == "CASE":
        structured = case_answer(session, case, claim, question)
        if structured is not None:
            return structured
        if claim.actor_role != "CA":
            return insufficient()
    if knowledge is None:
        return insufficient("LOCAL_RETRIEVAL_UNAVAILABLE")
    candidates = knowledge.search(session, claim, question, space, 6, assistant=True)
    terms = set(keywords(question))
    shortlisted = [
        item for item in candidates
        if item.get("distance", 1.0) < .58 or terms.intersection(keywords(item["heading"] + " " + item["text"]))
    ]
    if not shortlisted:
        return insufficient("LOCAL_RAG")
    passages = [{"id": str(i), "title": item["heading"], "text": item["text"]}
                for i, item in enumerate(shortlisted, 1)]
    selection = knowledge.selector.select(question, passages)
    ids = selection.get("ids")
    lookup = {entry["id"]: related for entry, related in zip(passages, shortlisted, strict=True)}
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 2
            or any(not isinstance(key, str) or key not in lookup for key in ids)):
        return insufficient("LOCAL_RAG")
    picked = [lookup[key] for key in dict.fromkeys(ids)]
    prefix = "Official guidance summary" if space == "OFFICIAL" else "Quoted document text, pending field verification"
    return response("ANSWERED", "\n".join(f"{prefix} [{i}]\n{item['text']}" for i, item in enumerate(picked, 1)),
                    [item["citation"] | {"chunk_id": item["id"], "heading": item["heading"]} for item in picked],
                    method="LOCAL_RAG")
