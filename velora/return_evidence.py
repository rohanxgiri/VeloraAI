"""Verify a draft's document references within its authorized case."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import DocumentRow


def evidence_status(session: Session, case_id: str, year: str, record: dict) -> list[dict]:
    refs = {}
    groups = list(record["evidence_groups"].values()) + [row["sources"] for row in record["credit_schedule"]]
    for group in groups:
        for item in group:
            doc_id = item.get("document_id")
            revision = item.get("document_revision", item.get("revision"))
            pages = tuple(item.get("pages", []) or ([item["page"]] if item.get("page") else []))
            refs[(doc_id, revision, item.get("field"), pages)] = None
    if not refs:
        return []
    ids = {doc_id for doc_id, _, _, _ in refs if doc_id}
    by_id = {doc.id: doc for doc in session.scalars(select(DocumentRow).where(
        DocumentRow.case_id == case_id, DocumentRow.id.in_(ids)))}
    result = []
    for doc_id, revision, field, pages in refs:
        doc = by_id.get(doc_id)
        status = "UNAVAILABLE"
        if doc and doc.revision != revision:
            status = "SUPERSEDED"
        elif doc:
            page_count = doc.processing.get("page_count") or 0
            field_data = doc.processing.get("fields", {}).get(field, {})
            approved = doc.status == "CA_VERIFIED" and doc.assessment_year == year and bool(doc.review)
            field_verified = not field or (field_data.get("validation_status") == "VALID"
                                          and field_data.get("verification_status") in {"CONFIRMED", "CORRECTED"})
            status = ("CA_VERIFIED" if approved and field_verified and all(1 <= page <= page_count for page in pages)
                      else "NOT_VERIFIED")
        # A reference outside the case cannot disclose even the other document's ID.
        result.append({"document_id": doc_id if doc else None, "revision": revision, "field": field,
                       "pages": list(pages), "status": status})
    return result
