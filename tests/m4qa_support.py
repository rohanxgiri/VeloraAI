"""Shared helpers for the independent M4 QA tests (not collected as a test module).

Two adapters turn one hand-worked fixture into comparable outputs:
* ``reference_result`` uses only ``velora_qa.reference_tax`` (clean room).
* ``engine_result`` drives the M3 engine through in-memory ``TaxContext`` objects, with no
  database, so it observes exactly what ``velora.tax_case`` would compute for the same inputs.
The expected values in the fixture come from neither adapter.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace

from velora_qa import reference_tax as ref

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = json.loads((ROOT / "velora_qa" / "fixtures" / "independent_cases_ay2026_27.json").read_text("utf-8"))
DUE = {"ITR-1": "2026-07-31", "ITR-4": "2026-08-31"}
DEFAULT_FILING = {"ITR-1": "2026-07-10", "ITR-4": "2026-08-10"}
ENGINE_UNOBSERVABLE = {"assessed_tax", "advance_tax_obligation", "tax_after_rebate"}
CREDITS = ("tds", "tcs", "advance_tax", "self_assessment_tax")


def cases(kind: str = "computation_cases") -> list[dict]:
    return FIXTURES[kind]


def money_equal(actual, expected) -> bool:
    if expected is None or actual is None:
        return actual is expected
    if isinstance(expected, bool):
        return actual is expected
    return Decimal(str(actual)) == Decimal(str(expected))


def base_declarations(form: str = "ITR-1", **changes) -> dict:
    """A complete, eligible CA declaration in the engine's declaration vocabulary."""
    d = {
        "taxpayer_type": "INDIVIDUAL", "residence": "ROR", "age": "UNDER_60", "salary": True, "interest": False,
        "ordinary_salary_pension_only": True, "ordinary_bank_interest_only": True, "business": "NONE",
        "house_properties": 0, "capital_gains": "NONE", "agricultural_income": "0",
        "foreign_income_assets_or_signing_authority": False, "carried_or_carryforward_loss": False,
        "company_director": False, "unlisted_equity": False, "section_194n": False, "deferred_esop": False,
        "special_rate_or_prohibited_income": False, "other_form_exclusion": False, "other_ordinary_income": False,
        "additional_exemptions_or_deductions": False, "deductions": [], "regime": "NEW",
        "old_regime_option": "AVAILABLE", "filing_due_date": DUE[form], "filing_date": DEFAULT_FILING[form],
        "required_to_file": True, "credit_status": dict.fromkeys(CREDITS, "NONE"),
        "ordinary_interest_rules_apply": True,
    }
    return d | changes


def _dec(value) -> Decimal:
    return Decimal(str(value or "0"))


def engine_inputs(case: dict):
    """Build in-memory rows equivalent to a reconciled, CA-declared case."""
    from velora.tax_case import TaxContext  # imported lazily so reference tests never load velora

    form = case["form"]
    scheme = case.get("scheme")
    salary, interest = _dec(case.get("salary")), _dec(case.get("interest"))
    has_salary = salary > 0
    has_interest = interest > 0
    credits = {"tds": _dec(case.get("tds")), "tcs": _dec(case.get("tcs")),
               "advance_tax": sum((_dec(a) for _, a in case.get("advance", [])), Decimal(0)),
               "self_assessment_tax": sum((_dec(a) for _, a in case.get("self_assessment", [])), Decimal(0))}
    d = base_declarations(form, regime=case["regime"], age=case.get("age", "UNDER_60"), salary=has_salary,
                          interest=has_interest, business=scheme or "NONE",
                          filing_date=case.get("filing_date", DEFAULT_FILING[form]),
                          credit_status={k: ("RECONCILED" if v else "NONE") for k, v in credits.items()},
                          deductions=[{"section": s, "eligible_amount": a, "sources": []}
                                      for s, a in case.get("claims", {}).items()])
    totals = {"salary_income": salary, "bank_interest": interest, **credits}
    if scheme:
        receipts = [{"amount": a, "mode": m, "received_on": on} for a, m, on in case["receipts"]]
        base = sum((_dec(a) for a, _, _ in case["receipts"]), Decimal(0))
        totals["business_turnover" if scheme == "44AD" else "professional_receipts"] = base
        kind = {"business_kind": "ELIGIBLE_BUSINESS"} if scheme == "44AD" else {
            "business_kind": "SPECIFIED_PROFESSION", "profession": "ACCOUNTANCY"}
        d["presumptive"] = kind | {"history_44ad_reviewed": True, "claims_44ad_excluded_deduction": False,
                                   "declared_profit": case["declared_profit"], "receipt_buckets": receipts,
                                   "sources": [{"document_id": "qa-ledger", "revision": 1}]}
        d["business_election"] = {"prior_state": "DEFAULT_NEW", "action": "NONE", "filed_on": None, "sources": []}
    facts = {"salary": has_salary, "interest": has_interest, "business": scheme is not None,
             "resident_individual": True, "tax_credits": any(credits.values())}
    profile = {"reconciliation_status": "RECONCILED", "missing_evidence": [],
               "totals": {k: {"status": "VERIFIED", "value": format(v, "f")} for k, v in totals.items()}}
    payments = {"advance_tax": [{"payment_date": on, "amount": a, "event_reference": f"qa-adv-{i}"}
                                for i, (on, a) in enumerate(case.get("advance", []))],
                "self_assessment_tax": [{"payment_date": on, "amount": a, "event_reference": f"qa-sat-{i}"}
                                        for i, (on, a) in enumerate(case.get("self_assessment", []))]}
    row = SimpleNamespace(id="qa-case", target_form=form, assessment_year="2026-27", facts=facts, profile_revision=1)
    declaration = SimpleNamespace(id="qa-declaration", version=1, record={"declarations": d, "sources": []})
    financial = SimpleNamespace(id="qa-financial", version=1, profile=profile)
    return TaxContext(row, declaration, financial, [], payments)


def engine_result(case: dict) -> dict:
    result = engine_inputs(case).evaluate(case["regime"])
    out = {"eligibility": result["target_eligibility"], "issues": {item["key"] for item in result["issues"]},
           "computation": result["computation"]}
    computation = result["computation"]
    if computation is None:
        out["eligible"] = False
        return out
    out["eligible"] = result["target_eligibility"] == "STATUTORILY_ELIGIBLE"
    income, tax, paid = computation["income"], computation["tax"], computation["settlement"]
    out.update(total_income=income["total_taxable_income"], gross_total_income=income["gross_total_income"],
               deductions_total=income["deductions_total"], tax_on_total_income=tax["tax_before_rebate"],
               rebate_87a=tax["rebate_87a"], marginal_relief_87a=tax["rebate_marginal_relief_87a"],
               cess=tax["health_and_education_cess"], tax_before_credits=tax["tax_before_credits_and_interest"],
               interest_234a=paid["interest_234a"], interest_234b=paid["interest_234b"],
               interest_234c=paid["interest_234c"], fee_234f=paid["fee_234f"],
               payable=paid["tax_payable"], refund=paid["refund"])
    if computation.get("presumptive"):
        out.update(receipt_limit=computation["presumptive"]["receipt_limit"],
                   minimum_presumptive_income=computation["presumptive"]["minimum_presumptive_income"])
    return out


def _frac(value) -> Fraction:
    return Fraction(str(value or "0"))


def reference_inputs(case: dict) -> ref.Inputs:
    form = case["form"]
    return ref.Inputs(
        regime=case["regime"], age=case.get("age", "UNDER_60"), salary=_frac(case.get("salary")),
        interest=_frac(case.get("interest")), claims={k: _frac(v) for k, v in case.get("claims", {}).items()},
        tds=_frac(case.get("tds")), tcs=_frac(case.get("tcs")),
        advance=tuple(ref.Payment(date.fromisoformat(on), _frac(a)) for on, a in case.get("advance", [])),
        self_assessment=tuple(ref.Payment(date.fromisoformat(on), _frac(a)) for on, a in case.get("self_assessment", [])),
        due=date.fromisoformat(DUE[form]), filing=date.fromisoformat(case.get("filing_date", DEFAULT_FILING[form])))


def reference_result(case: dict) -> dict:
    inputs = reference_inputs(case)
    out: dict = {}
    if case.get("scheme"):
        receipts = [ref.Receipt(_frac(a), m, date.fromisoformat(on) if on else None) for a, m, on in case["receipts"]]
        p = ref.presumptive(case["scheme"], receipts, _frac(case["declared_profit"]), inputs.due)
        out.update(receipt_limit=p.limit, minimum_presumptive_income=p.minimum)
        blocking = ("PRESUMPTIVE_RECEIPT_LIMIT" if not p.within_limit else
                    "PROFIT_BELOW_MINIMUM" if not p.meets_minimum else
                    "PROFIT_EXCEEDS_RECEIPTS" if p.declared_exceeds_receipts else None)
        if blocking:
            return out | {"eligible": False, "blocking_rule": blocking}
        inputs.business = p.declared
    try:
        computed = ref.compute(inputs)
    except ValueError as exc:
        return out | {"eligible": False, "blocking_rule": str(exc)}
    out.update(computed, eligible=True)
    out["utility"] = ref.utility_field_rounding(computed, inputs) if computed.get("payable") is not None else None
    return out
