"""Read-only tax explanations from case SQL and the versioned official source register."""

import json
import re
from functools import lru_cache

from .register_artifacts import TAX_REGISTER, register_bytes
from .tax_case import context, latest_computation, readiness, review_status
from .tax_rules import AY, VERSION

ELIGIBILITY = re.compile(r"\b(?:eligib\w*|qualif\w*)\b.*\bitr[- ]?[14]\b|\bitr[- ]?[14]\b.*\b(?:eligib\w*|qualif\w*)\b", re.I)
BLOCKERS = re.compile(r"\b(?:prevent\w*|block\w*|missing|readiness)\b.*\b(?:tax|computation)\b|\b(?:tax|computation)\b.*\b(?:block\w*|readiness)\b", re.I)
BREAKDOWN = re.compile(r"\b(?:taxable income|tax liability|tax payable|refund amount|presumptive income|"
                       r"deduction excluded|deduction allowed|tax computation|computation breakdown)\b", re.I)


def source_register() -> dict:
    return _parse_register(register_bytes(TAX_REGISTER))


@lru_cache(maxsize=4)
def _parse_register(raw: bytes) -> dict:
    data = json.loads(raw)
    if data["ruleset"] != VERSION or data["assessment_year"] != AY:
        raise RuntimeError("The statutory source register does not match the computation ruleset.")
    return {item["id"]: item for item in data["sources"]}


def official_citations(ids: list[str]) -> list[dict]:
    sources = source_register()
    return [{"space": "OFFICIAL", "assessment_year": AY, "rule_id": key, "authority": sources[key]["provision"],
             "url": sources[key]["url"], "rules_version": VERSION} for key in dict.fromkeys(ids) if key in sources]


def explain(session, case, claim, question: str) -> tuple[str, str, list[dict]] | None:
    eligibility_match = ELIGIBILITY.search(question)
    blockers_match = BLOCKERS.search(question)
    breakdown_match = BREAKDOWN.search(question)
    if not any((eligibility_match, blockers_match, breakdown_match)):
        return None
    no_evidence = ("INSUFFICIENT_EVIDENCE", "There is no current computation or determination to explain.", [])
    assigned = case.ca_id if claim.actor_role == "CA" else case.client_id
    if case.id != claim.case_id or claim.actor_id != assigned or case.ca_id != claim.organization_id:
        return no_evidence
    current = context(session, case)
    citation = {"space": "CASE_TAX_STATUS", "case_id": case.id, "assessment_year": case.assessment_year,
                "rules_version": VERSION, "declaration_version": current.declaration.version if current.declaration else None,
                "financial_snapshot_version": current.financial.version if current.financial else None}
    if eligibility_match:
        assessment = current.evaluate(current.declarations.get("regime"))
        match = re.search(r"\bitr[- ]?([14])\b", question, re.I)
        form = f"ITR-{match[1]}"
        entry = next(candidate for candidate in assessment["candidate_forms"] if candidate["form"] == form)
        text = f"{form} eligibility for this case is {entry['status'].lower().replace('_', ' ')}. [1]"
        if claim.actor_role == "CA":
            text += " " + " ".join(item["reason"] for item in entry["reasons"][:8])
        if current.invalid_sources:
            text += " Declaration sources changed and require CA verification."
        rules = official_citations(entry["rules"] + [item["rule"] for item in entry["reasons"]]) if case.assessment_year == AY else []
        return "ANSWERED", text + (" [2]" if rules else ""), [citation, *rules]
    if blockers_match:
        state = readiness(session, current)
        if claim.actor_role == "CA":
            message = " ".join(item["reason"] for item in state["issues"][:8])
        else:
            message = "The assigned CA can review the case blockers." if state["issues"] else ""
        rules = official_citations([item["rule"] for item in state["issues"]]) if case.assessment_year == AY else []
        return "ANSWERED", f"The case stage is {state['stage'].lower().replace('_', ' ')}. {message} [1]", [citation, *rules]
    row = latest_computation(session, case)
    if row is None:
        return no_evidence
    status, _ = review_status(session, row, current)
    if status in {"STALE", "REJECTED"} or (claim.actor_role != "CA" and status != "APPROVED"):
        return no_evidence
    result = row.record["result"]
    q = question.lower()
    if "presumptive" in q:
        p = result.get("presumptive")
        if not p:
            return no_evidence
        text = (f"Section {p['scheme']} uses INR {p['verified_receipts']} of verified receipts. "
                f"The calculated minimum is INR {p['minimum_presumptive_income']}, and the CA declared "
                f"INR {p['declared_presumptive_income']}.")
        ids = ["S" + p["scheme"]]
    elif "deduction" in q:
        entries = [item for item in result["income"]["deductions"] if item["reason"]]
        if not entries:
            return no_evidence
        text = " ".join(f"Section {item['section']} allowed INR {item['allowed']}. {item['reason']}" for item in entries)
        ids = ["CHAPTER_VIA", "S115BAC"]
    else:
        income, settlement = result["income"], result["settlement"]
        text = (f"Gross income was INR {income['gross_income']}, with INR {income['standard_deduction_16ia']} "
                f"standard deduction and INR {income['deductions_total']} other deductions. "
                f"Rounded taxable income was INR {income['total_taxable_income']}.")
        if settlement["tax_payable"] is None:
            text += " The balance remains unknown because this is a partial preview."
        else:
            text += f" Tax payable is INR {settlement['tax_payable']} and refund is INR {settlement['refund']}."
        ids = ["S16IA", "S288AB", "S87A"]
    record_citation = citation | {"space": "TAX_COMPUTATION", "computation_id": row.id, "computation_version": row.version,
                                  "review_status": status}
    rules = official_citations(ids)
    return "ANSWERED", f"{text} [1] [2]", [record_citation, *rules]
