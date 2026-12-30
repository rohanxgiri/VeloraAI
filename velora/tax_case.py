"""Bind the deterministic engine to scoped evidence, declarations and stored computations."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CaseRow, DocumentRow, iso_time
from .financial_models import ConsolidatedFactRow, FinancialSnapshotRow, ReconciliationGroupRow
from .reconciliation import digest, latest_snapshot, money
from .register_artifacts import TAX_REGISTER, register_digest
from .tax_eligibility import eligibility, finding
from .tax_models import TaxComputationRow, TaxDeclarationRow, TaxReviewRow
from .tax_payments import settlements
from .tax_presumptive import business_regime_option, presumptive_income
from .tax_rules import CREDIT_NAMES, D, FILING_DUE_DATES, VERSION, ZERO, income_breakdown, ordinary_tax, round10

RULES = ("FINANCE2025", "S115BAC", "S16IA", "S87A", "OLD_SLABS_CESS", "S288AB",
         "CHAPTER_VIA", "CREDIT", "S208_211", "S234ABC", "S234F", "R119A", "S139_DUE")


def latest_declaration(session: Session, case: CaseRow) -> TaxDeclarationRow | None:
    return session.scalar(select(TaxDeclarationRow).where(TaxDeclarationRow.case_id == case.id)
                          .order_by(TaxDeclarationRow.version.desc()).limit(1))


def latest_computation(session: Session, case: CaseRow) -> TaxComputationRow | None:
    return session.scalar(select(TaxComputationRow).where(TaxComputationRow.case_id == case.id)
                          .order_by(TaxComputationRow.version.desc()).limit(1))


def source_refs(record: dict) -> list[dict]:
    d = record["declarations"]
    deduction_refs = [ref for item in d.get("deductions") or [] for ref in item["sources"]]
    return (record.get("sources", []) + deduction_refs + (d.get("presumptive") or {}).get("sources", [])
            + (d.get("business_election") or {}).get("sources", []))


def current_sources(session: Session, case: CaseRow, refs: list[dict]) -> list[str]:
    ids = {ref["document_id"] for ref in refs}
    if not ids:
        return []
    docs = {doc.id: doc for doc in session.scalars(select(DocumentRow).where(
        DocumentRow.case_id == case.id, DocumentRow.id.in_(ids), DocumentRow.status == "CA_VERIFIED",
        DocumentRow.assessment_year == case.assessment_year,
    ))}
    invalid = set()
    for ref in refs:
        doc = docs.get(ref["document_id"])
        if (not doc or ref["revision"] != doc.revision
                or (ref.get("page") is not None and ref["page"] > doc.processing["page_count"])):
            invalid.add(ref["document_id"])
    return sorted(invalid)


def amount(totals: dict, field: str) -> D | None:
    value = totals.get(field, {})
    return D(value["value"]) if value.get("status") == "VERIFIED" else None


def declared_income(totals: dict, field: str, exists: bool | None) -> D | None:
    value = amount(totals, field)
    if exists is False and value in (None, ZERO):
        return ZERO
    return value if exists is True else None


def payment_records(session: Session, financial_id: str | None) -> dict:
    result = {"advance_tax": [], "self_assessment_tax": []}
    if financial_id is None:
        return result
    rows = session.execute(select(ReconciliationGroupRow, ConsolidatedFactRow).join(
        ConsolidatedFactRow, ReconciliationGroupRow.id == ConsolidatedFactRow.group_id
    ).where(ReconciliationGroupRow.snapshot_id == financial_id,
            ReconciliationGroupRow.category.in_(result)).order_by(ReconciliationGroupRow.key))
    for group, fact in rows:
        result[group.category].append({"payment_date": group.identity["payment_date"],
                                       "event_reference": group.identity["event_reference"],
                                       "amount": money(fact.amount_minor), "sources": fact.provenance})
    return result


def regime_option(regime: str, d: dict) -> str:
    if d.get("business") not in (None, "NONE"):
        return business_regime_option(regime, d)
    if regime == "NEW":
        return "AVAILABLE"
    if d.get("old_regime_option") == "UNAVAILABLE":
        return "UNAVAILABLE"
    filing, due = d.get("filing_date"), d.get("filing_due_date")
    if d.get("business") == "NONE" and filing and due and filing > due:
        return "UNAVAILABLE"
    if d.get("old_regime_option") is None or not (filing and due):
        return "UNCONFIRMED"
    return "AVAILABLE"


@dataclass
class TaxContext:
    case: CaseRow
    declaration: TaxDeclarationRow | None
    financial: FinancialSnapshotRow | None
    invalid_sources: list[str]
    payments: dict

    @property
    def declarations(self) -> dict:
        return self.declaration.record["declarations"] if self.declaration else {}

    @property
    def financial_profile(self) -> dict:
        return self.financial.profile if self.financial else {}

    @property
    def key(self) -> str:
        return digest({"case": self.case.id, "financial": self.financial.id if self.financial else None,
                       "declaration": self.declaration.id if self.declaration else None, "rules": VERSION,
                       "profile_revision": self.case.profile_revision, "invalid_sources": self.invalid_sources,
                       "source_register": register_digest(TAX_REGISTER)})

    def evaluate(self, regime: str | None) -> dict:
        d = self.declarations
        due = FILING_DUE_DATES[self.case.target_form].isoformat()
        wrong_due = d.get("filing_due_date") not in (None, due)
        if wrong_due:
            d = d | {"filing_due_date": None}
        finance = self.financial_profile
        totals = finance.get("totals", {})
        reasons = []

        def issue(key, text, rule="FINANCIAL_PROFILE", category="REVIEW"):
            reasons.append(finding(key, text, rule, category))

        if self.invalid_sources:
            issue("DECLARATION_SOURCE_CHANGED", "Reconfirm statutory declarations against current approved sources.",
                  "RULE12", "REVIEW")
        if not self.declaration:
            issue("CA_DECLARATION", "Record the assigned CA's statutory declarations and supporting basis.",
                  "RULE12", "REVIEW")
        for key in ("salary", "interest", "business"):
            declared = d.get(key)
            if key == "business" and declared is not None:
                declared = declared != "NONE"
            intake = self.case.facts.get(key)
            if declared is not None and intake is not declared:
                issue(f"PROFILE_{key.upper()}", f"Align the intake profile and CA declaration for {key}.")
        if d.get("residence") == "ROR" and d.get("taxpayer_type") == "INDIVIDUAL":
            if self.case.facts.get("resident_individual") is not True:
                issue("PROFILE_RESIDENCE", "Align the intake profile with the CA's residence and taxpayer type.")
        if finance.get("reconciliation_status") != "RECONCILED":
            issue("RECONCILIATION", "Resolve financial evidence and reconciliation blockers first.")
        for key in finance.get("missing_evidence", []):
            issue(f"EVIDENCE_{key}", f"Supply or verify evidence for {key.replace('_', ' ')}.",
                  "FINANCIAL_PROFILE", "EVIDENCE")
        salary = declared_income(totals, "salary_income", d.get("salary"))
        bank = declared_income(totals, "bank_interest", d.get("interest"))
        age = d.get("age")
        if age is None and d.get("taxpayer_type") == "INDIVIDUAL":
            issue("AGE", "Confirm the taxpayer's age category for FY 2025–26.", "OLD_SLABS_CESS", "DECLARATION")
        claims = d.get("deductions")
        if claims is None:
            issue("DEDUCTION_REVIEW", "Record the evidenced deduction claims or confirm there are none.",
                  "CHAPTER_VIA", "DECLARATION")
        if d.get("additional_exemptions_or_deductions") is None:
            issue("EXEMPTION_REVIEW", "Confirm whether any additional deductions or exemptions apply.",
                  "CHAPTER_VIA", "DECLARATION")
        elif d["additional_exemptions_or_deductions"]:
            issue("ADDITIONAL_DEDUCTIONS", "Additional deductions or exemptions need CA referral.",
                  "CHAPTER_VIA", "UNSUPPORTED")
        income = gti = total = presumptive = None
        presumptive_issues = []
        scheme = d.get("business")
        business_income = ZERO if scheme == "NONE" else None
        if scheme in {"44AD", "44ADA"}:
            presumptive, presumptive_issues = presumptive_income(
                scheme, d, amount(totals, "business_turnover"), amount(totals, "professional_receipts"))
            if presumptive:
                business_income = D(presumptive["declared_presumptive_income"])
        if (salary is not None and bank is not None and business_income is not None and age
                and claims is not None and regime):
            income, gti, total, mismatches = income_breakdown(salary, bank, business_income, claims, age, regime)
            for section in mismatches:
                issue(f"DEDUCTION_{section}", f"Review the {section} deduction evidence and taxpayer category.",
                      "CHAPTER_VIA", "EVIDENCE")
            if mismatches:
                total = None
        candidates = [eligibility(self.case.assessment_year, form, d, round10(total) if total is not None else None,
                                  presumptive_issues)
                      for form in ("ITR-1", "ITR-4")]
        target = next(item for item in candidates if item["form"] == self.case.target_form)
        if target["status"] != "STATUTORILY_ELIGIBLE":
            reasons.extend(target["reasons"])
        if regime is None:
            issue("REGIME_ELECTION", "The CA must confirm the applicable regime.", "S115BAC", "REVIEW")
        elif regime_option(regime, d) != "AVAILABLE":
            issue("REGIME_ELECTION", "The requested regime requires a valid, confirmed statutory election.", "S115BAC")
        computation = None
        if not reasons and income is not None:
            tax, before_credits = ordinary_tax(round10(total), regime, age)
            credit_inputs = {}
            for key in CREDIT_NAMES:
                observed = amount(totals, key)
                declared = d.get("credit_status", {}).get(key)
                if declared == "NONE" and observed in (None, ZERO):
                    credit_inputs[key] = ZERO
                elif declared == "RECONCILED" and observed is not None:
                    credit_inputs[key] = observed
                else:
                    credit_inputs[key] = None
                    issue(f"CREDIT_{key.upper()}", f"Confirm tax credit completeness and evidence for {key}.",
                          "CREDIT", "EVIDENCE")
            credit_scope = d.get("credit_status", {})
            if len(credit_scope) == len(CREDIT_NAMES):
                any_credits = any(value == "RECONCILED" for value in credit_scope.values())
                if self.case.facts.get("tax_credits") is not any_credits:
                    issue("PROFILE_TAX_CREDITS", "Align the intake credit profile with the CA's credit declarations.", "CREDIT")
            paid, payment_issues = settlements(before_credits, round10(total), gti, age, regime, d,
                                               credit_inputs, self.payments, presumptive=presumptive is not None)
            for key in payment_issues:
                issue(key, key.replace("_", " ").capitalize() + " requires CA confirmation.",
                      "S234ABC" if key not in {"FILING_OBLIGATION", "FILING_DATES"} else "S234F",
                      "DECLARATION" if key in {"FILING_OBLIGATION", "FILING_DATES"} else "REVIEW")
            if wrong_due:
                issue("FILING_DUE_DATE_REVIEW", f"Confirm the supported ordinary deadline of {due} or refer the exception.",
                      "S139_DUE", "REVIEW")
            relevant_rules = [*RULES, *target["rules"]]
            if presumptive:
                relevant_rules += ["S" + scheme, "FORM10IEA"]
            if reasons:
                paid.update(tax_payable=None, refund=None)
            computation = {"status": "PARTIAL_PREVIEW" if reasons else "COMPLETE_PREVIEW",
                           "regime": regime, "income": income, "tax": tax, "settlement": paid,
                           "presumptive": presumptive, "rules": relevant_rules}
        return {"candidate_forms": candidates, "target_eligibility": target["status"],
                "issues": list({(item["key"], item["rule"]): item for item in reasons}.values()),
                "computation": computation}


def context(session: Session, case: CaseRow, financial: FinancialSnapshotRow | None = None) -> TaxContext:
    declaration = latest_declaration(session, case)
    current = financial or latest_snapshot(session, case.id)
    invalid = current_sources(session, case, source_refs(declaration.record)) if declaration else []
    payments = payment_records(session, current.id) if current and declaration else {}
    return TaxContext(case, declaration, current, invalid, payments)


def review_status(session: Session, row: TaxComputationRow, current: TaxContext) -> tuple[str, TaxReviewRow | None]:
    review = session.get(TaxReviewRow, row.id)
    if row.input_digest != current.key:
        return "STALE", review
    if review:
        return ("APPROVED" if review.decision == "APPROVE" else "REJECTED"), review
    return ("AWAITING_CA_REVIEW" if row.record["result"]["status"] == "COMPLETE_PREVIEW" else "PARTIAL_PREVIEW"), None


def computation_view(session: Session, row: TaxComputationRow, current: TaxContext) -> dict:
    status, review = review_status(session, row, current)
    return {"id": row.id, "version": row.version, "rules_version": row.rules_version, "status": status,
            "created_at": iso_time(row.created_at), **row.record,
            "ca_review": {"decision": review.decision, "reason": review.reason, "reviewer": review.actor_id,
                          "reviewed_at": iso_time(review.created_at)} if review else None}


def readiness(session: Session, current: TaxContext, assessment: dict | None = None) -> dict:
    result = assessment if assessment is not None else current.evaluate(current.declarations.get("regime"))
    evidence = current.case.snapshot.get("readiness") == "EVIDENCE_READY_FOR_CA"
    reconciled = current.financial_profile.get("reconciliation_status") == "RECONCILED"
    eligible = result["target_eligibility"] == "STATUTORILY_ELIGIBLE" and not current.invalid_sources
    latest = latest_computation(session, current.case)
    status = review_status(session, latest, current)[0] if latest else None
    ready = bool(result["computation"] and result["computation"]["status"] == "COMPLETE_PREVIEW")
    stage = "COMPUTATION_READY" if ready else "COMPUTATION_BLOCKED"
    if ready and status in {"AWAITING_CA_REVIEW", "APPROVED", "REJECTED"}:
        stage = f"COMPUTATION_{status}"
    return {"stage": stage, "evidence_ready": evidence, "financial_reconciliation_ready": reconciled,
            "eligibility_verified": eligible, "tax_computation_ready": ready and status != "REJECTED",
            "return_generation_ready": False, "filing_ready": False,
            "declaration_version": current.declaration.version if current.declaration else 0,
            "financial_snapshot_version": current.financial.version if current.financial else None,
            "computation_version": latest.version if latest else None, "computation_status": status,
            "rules_version": VERSION, "issues": result["issues"]}


def notification_findings(state: dict) -> list[dict]:
    findings = [{"code": "TAX_CA_ACTION", "key": item["key"], "recipients": ["CA"], "message": item["reason"],
                 "context": {"rule": item["rule"]}} for item in state["issues"]]
    if any(item["key"] == "RECEIPT_SOURCES" for item in state["issues"]):
        findings.append({"code": "TAX_CLIENT_EVIDENCE", "key": "RECEIPT_SOURCES", "recipients": ["CLIENT"],
                         "message": "Provide the receipt ledger or discuss equivalent evidence with the assigned CA."})
    if state["computation_status"] == "STALE":
        findings.append({"code": "TAX_CA_ACTION", "key": "STALE_COMPUTATION", "recipients": ["CA"],
                         "message": "Evidence, declarations or rules changed. Rebuild and review the computation."})
    if state["computation_status"] == "AWAITING_CA_REVIEW":
        findings.append({"code": "TAX_CA_ACTION", "key": "COMPUTATION_REVIEW", "recipients": ["CA"],
                         "message": "The complete computation preview requires approval by the assigned CA."})
    if state["computation_status"] == "REJECTED":
        findings.append({"code": "TAX_CA_ACTION", "key": "REJECTED_COMPUTATION", "recipients": ["CA"],
                         "message": "Review the rejected computation, correct the inputs and create a new preview."})
    return findings
