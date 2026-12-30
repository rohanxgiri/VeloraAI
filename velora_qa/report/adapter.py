"""Proposed adapter from a Velora M4 draft record (plain JSON) to ``ReportInput``.

It depends only on the JSON shape stored in ``return_drafts.record`` and on the lifecycle dict
returned by ``velora.return_case.draft_status``, never on ORM classes. Amounts are copied from
draft fields as stored; none is derived. A finalized draft that has since become stale is
rendered as a DRAFT with review status STALE, so a superseded figure is never presented as final.

Assumption for Codex to confirm: every evidence reference in a draft comes from a CA-confirmed
reconciliation snapshot, so it is labelled CA_VERIFIED, or SUPERSEDED once the draft is stale.
Contact, bank and address fields are never read.
"""

from __future__ import annotations

from datetime import datetime

from .contract import ReportInput

INCOME = ("gross_salary", "salary_standard_deduction", "salary_taxable", "bank_interest", "presumptive_income",
          "gross_total_income")
PRESUMPTIVE = ("business_qualifying_receipts", "business_fy_cash", "business_remaining_receipts", "business_receipts",
               "business_profit_6", "business_profit_8", "presumptive_income")
TAX = ("slab_tax", "section_87a_rebate", "section_87a_marginal_relief", "tax_after_rebate", "surcharge", "cess",
       "gross_tax_liability", "section_89_amount", "net_tax_liability", "interest_234a", "interest_234b",
       "interest_234c", "fee_234f", "tax_plus_interest_fees")
PAYMENTS = ("credit_tds", "credit_tcs", "credit_advance_tax", "credit_self_assessment_tax", "total_tax_credits")
EMPHASIS = {"gross_total_income", "deductions_allowed", "taxable_income", "gross_tax_liability",
            "tax_plus_interest_fees", "total_tax_credits", "business_receipts", "presumptive_income"}
SEVERITY = {"BLOCKING": "BLOCKING", "REVIEW": "WARNING", "INFO": "INFO"}


def _evidence(record: dict, stale: bool) -> tuple[list[dict], dict[str, list[str]]]:
    rows, by_group, seen = [], {}, {}
    for group, items in record.get("evidence_groups", {}).items():
        for item in items:
            doc = item.get("document_id")
            revision = item.get("document_revision") or item.get("revision")
            if not doc or not revision:
                continue
            pages = item.get("pages") or ([item["page"]] if item.get("page") else [])
            key = (group, doc, revision, pages[0] if pages else None)
            if key not in seen:
                seen[key] = f"E{len(seen) + 1}"
                rows.append({"ref_id": seen[key], "document_label": f"{group.replace('_', ' ').capitalize()} evidence",
                             "document_type": group.upper()[:60], "revision": int(revision),
                             "page": int(pages[0]) if pages else None,
                             "status": "SUPERSEDED" if stale else "CA_VERIFIED"})
            by_group.setdefault(group, [])
            if seen[key] not in by_group[group]:
                by_group[group].append(seen[key])
    return rows, by_group


def _line(field: dict, refs: dict[str, list[str]]) -> dict:
    evidence = [ref for group in field["provenance"].get("evidence_groups", []) for ref in refs.get(group, [])]
    note = None if field["state"] not in {"MISSING", "UNKNOWN"} else field["state"].replace("_", " ").capitalize()
    return {"label": field["label"], "amount": field["value"], "note": note, "emphasis": field["key"] in EMPHASIS,
            "evidence_refs": list(dict.fromkeys(evidence))[:20]}


def _lines(record: dict, keys, refs) -> list[dict]:
    fields = record["fields"]
    return [_line(fields[key], refs) for key in keys if key in fields and fields[key]["state"] != "NOT_APPLICABLE"]


def from_velora_draft(record: dict, state: dict, *, draft_version: int, report_id: str, generated_at: datetime,
                      display_name: str | None = None) -> ReportInput:
    fields = record["fields"]
    final = bool(state.get("finalization")) and not state.get("stale")
    stale = bool(state.get("stale"))
    evidence, refs = _evidence(record, stale)
    deductions = [key for key in fields if key.startswith("allowed_")] + ["deductions_allowed", "taxable_income"]
    presumptive = record["computation"].get("presumptive")
    decision = state.get("finalization") or state.get("approval")
    review_status = ("STALE" if stale else "FINALIZED" if state.get("finalization") else
                     {"APPROVED": "APPROVED", "CHANGES_REQUESTED": "CHANGES_REQUESTED"}.get(state.get("status"),
                                                                                           "AWAITING_CA_REVIEW"))
    citations, cited = [], set()
    for item in record.get("statutory_sources", []):
        cid = str(item.get("id") or item.get("rule_id") or "")[:64]
        if not cid or cid in cited:
            continue
        cited.add(cid)
        url = item.get("url")
        citations.append({"citation_id": cid, "title": str(item.get("authority") or item.get("title") or cid)[:300],
                          "reference": str(item.get("verified_use") or item.get("reference") or cid)[:300],
                          "version_or_date": str(item.get("version") or item.get("published") or "AY 2026-27")[:300],
                          "url": url if isinstance(url, str) and url.startswith("https://") else None})
    acknowledged = state.get("acknowledged_findings", {})
    findings = [{"code": item["id"][:64], "severity": SEVERITY[item["severity"]], "message": item["message"][:300],
                 "acknowledged_by_ca": item["severity"] == "REVIEW" and item["id"] in acknowledged}
                for item in record["validation"]["findings"]]
    schema = record["validation"].get("schema") or {}
    limitations = ["Internal summary prepared from the stored Velora draft. Official JSON export remains blocked."]
    if stale and state.get("finalization"):
        limitations.insert(0, "This finalized draft was superseded by later inputs. Use the current draft.")
    return ReportInput.model_validate({
        "meta": {"report_id": report_id, "status": "FINAL" if final else "DRAFT", "draft_version": draft_version,
                 "generated_at": generated_at, "ruleset_version": record["versions"]["tax_rules_version"],
                 "computation_version": record["versions"]["computation_version"],
                 "mapping_version": record["mapping_version"],
                 "official_schema": f"{record['form']} schema v{schema.get('version')} ({schema.get('status')})"
                 if schema else None},
        "taxpayer": {"display_name": display_name or fields.get("self_verification_name", {}).get("value")
                     or fields["last_name"]["value"], "pan": fields["pan"]["value"],
                     "assessment_year": record["assessment_year"], "taxpayer_type": "INDIVIDUAL",
                     "residential_status": "RESIDENT_ORDINARILY_RESIDENT"},
        "return_form": record["form"], "regime": fields["regime"]["value"],
        "regime_basis": f"Section {fields['filing_section']['value']}", "filing_due_date": fields["filing_due_date"]["value"],
        "income": _lines(record, [k for k in INCOME if not (presumptive and k == "presumptive_income")]
                         + (["presumptive_income"] if presumptive else []), refs),
        "presumptive": {"scheme": presumptive["scheme"], "lines": _lines(record, PRESUMPTIVE, refs)} if presumptive else None,
        "deductions": _lines(record, deductions, refs), "tax": _lines(record, TAX, refs),
        "payments": _lines(record, PAYMENTS, refs),
        "outcome": {"tax_payable": fields["tax_payable"]["value"], "refund": fields["refund"]["value"]},
        "findings": findings, "evidence": evidence, "citations": citations,
        "review": {"status": review_status, "reviewer_label": "Assigned CA" if decision else None,
                   "reviewed_at": decision["created_at"] if decision else None,
                   "approved_computation_version": record["versions"]["computation_version"]
                   if state.get("approval") else None},
        "limitations": limitations,
    })
