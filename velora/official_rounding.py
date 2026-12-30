"""Whole-rupee official representation of an approved statutory computation.

The approved M3 computation keeps exact paise. Every amount in the AY 2026-27 ITR-1 and
ITR-4 schemas is a JSON integer. This module derives the integer representation and
compares it with the statutory result. It never changes the statutory computation.

Authorities used:
- Section 288A: total income is rounded to the nearest multiple of ten (already applied by M3).
- Section 288B: tax payable and refund are rounded to the nearest multiple of ten, after
  discarding paise.
- ITR-1 / ITR-4 v1.2 Excel utility formulas (measured in M4C): cess and gross liability are
  rounded field by field with ROUND(x, 0), and the balance or refund with ROUND(x, -1).
  The ITR-1 utility fills slab tax (TotalTaxPayable) through a VBA macro using VBA Round
  (round half to even). The ITR-4 utility computes new-regime slab tax as six cumulative 5%
  layers above Rs 4, 8, 12, 16, 20 and 24 lakh, each rounded with ROUND(x, 0), so it can
  exceed the statutory slab tax by up to Rs 3 even when the statutory amount is whole.
  Both were read statically from the v1.2 workbooks on 31 December 2026 and not executed.

Outcomes:
- EXACT: every value is already a whole rupee, so both representations are identical.
- UTILITY_ROUNDED_CONSISTENT: intermediate fields are rounded as the utility rounds them,
  and the rounded balance and refund equal the statutory Section 288B amounts.
- SLAB_TAX_ROUNDING_UNVERIFIED: slab tax has paise. Its utility rounding is not established.
- UTILITY_SLAB_ROUNDING_DIVERGENCE: ITR-4 new regime only. The workbook's layered slab tax
  differs from the statutory slab tax. Which value the portal expects is unverified, so the
  export stays blocked.
- ROUNDING_CONFLICT: the utility chain and Section 288B produce different balance or refund
  amounts (finding D1). The export stays blocked.
"""

from decimal import ROUND_HALF_UP, Decimal

D = Decimal
ZERO = D(0)
POLICY_VERSION = "ay2026-27-official-rounding-v2"
ITR4_NEW_REGIME_LAYERS = (400_000, 800_000, 1_200_000, 1_600_000, 2_000_000, 2_400_000)


def excel_round(value: Decimal, digits: int = 0) -> Decimal:
    """Excel ROUND for non-negative and negative values: half away from zero."""
    quantum = D(1).scaleb(-digits)
    sign = -1 if value < 0 else 1
    return sign * abs(value).quantize(quantum, rounding=ROUND_HALF_UP)


def section_288b(value: Decimal) -> Decimal:
    """Discard paise, then round the rupee amount to the nearest ten (five rounds up)."""
    rupees = int(max(ZERO, value))
    return D((rupees + 5) // 10 * 10)


def whole(value) -> bool:
    amount = D(value)
    return amount == amount.to_integral_value()


def itr4_utility_slab_tax(total_income) -> Decimal:
    """New-regime slab tax as the ITR-4 v1.2 workbook computes it (TaxCalc!E10:E15)."""
    income = D(total_income)
    return sum((excel_round(max(ZERO, income - D(floor)) * D("0.05")) for floor in ITR4_NEW_REGIME_LAYERS), ZERO)


def represent(result: dict, form: str | None = None) -> dict:
    """Return the integer fields, the statutory comparison and a status for one computation."""
    tax, settlement = result["tax"], result["settlement"]
    credits = settlement["credits"]
    slab = D(tax["tax_before_rebate"])
    rebate = D(tax["rebate_87a"]) + D(tax["rebate_marginal_relief_87a"])
    cess = D(tax["health_and_education_cess"])
    gross = D(tax["tax_before_credits_and_interest"])
    surcharge = D(tax["surcharge"])
    interest = sum((D(settlement[key]) for key in ("interest_234a", "interest_234b", "interest_234c", "fee_234f")), ZERO)
    paid = sum((D(value) for value in credits.values()), ZERO)
    statutory = {
        "tax_before_rebate": slab, "rebate_87a_combined": rebate, "tax_after_rebate": slab - rebate,
        "health_and_education_cess": cess, "gross_tax_liability": gross, "interest_and_fee": interest,
        "tax_plus_interest": gross + interest, "taxes_paid": paid,
        "balance_payable": D(settlement["tax_payable"]), "refund": D(settlement["refund"]),
    }
    exact_inputs = [slab, rebate, cess, gross, interest, paid, surcharge]
    findings = []
    literal = None
    utility_slab = None
    if form == "ITR-4" and result.get("regime") == "NEW" and whole(slab):
        utility_slab = itr4_utility_slab_tax(result["income"]["total_taxable_income"])
    if surcharge != 0:
        findings.append("SURCHARGE_OUTSIDE_SCOPE")
    if not whole(slab) or not whole(rebate):
        status = "SLAB_TAX_ROUNDING_UNVERIFIED"
        findings.append(status)
        official = None
    else:
        after = max(ZERO, slab - rebate)
        utility_cess = excel_round(after * D("0.04"))
        utility_gross = excel_round(after + utility_cess)
        net = utility_gross  # Section 89 relief is outside the supported scope and declared as zero.
        due = net + interest
        balance = excel_round(max(ZERO, due - paid), -1)
        refund = excel_round(max(ZERO, paid - due), -1)
        official = {
            "TotalTaxPayable": int(slab), "Rebate87A": int(rebate), "TaxPayableOnRebate": int(after),
            "EducationCess": int(utility_cess), "GrossTaxLiability": int(utility_gross), "Section89": 0,
            "NetTaxLiability": int(net), "TotalIntrstPay": int(interest), "TotTaxPlusIntrstPay": int(due),
            "TotalTaxesPaid": int(paid), "BalTaxPayable": int(balance), "RefundDue": int(refund),
        }
        if utility_slab is not None and utility_slab != slab:
            status = "UTILITY_SLAB_ROUNDING_DIVERGENCE"
            findings.append(status)
        elif all(whole(value) for value in exact_inputs):
            status = "EXACT"
        elif balance == statutory["balance_payable"] and refund == statutory["refund"]:
            status = "UTILITY_ROUNDED_CONSISTENT"
        else:
            status = "ROUNDING_CONFLICT"
            findings.append(status)
        # The literal reading of ITR-1 rules 105 and 106 compares the unrounded integer difference.
        literal = {"BalTaxPayable": int(max(ZERO, due - paid)), "RefundDue": int(max(ZERO, paid - due))}
    comparison = {
        "statutory": {key: format(value, ".2f") for key, value in statutory.items()},
        "official": official,
        "literal_rule_105_106": literal,
        "statutory_section_288b": {"BalTaxPayable": int(statutory["balance_payable"]),
                                   "RefundDue": int(statutory["refund"])},
        "utility_slab_tax": None if utility_slab is None else {
            "statutory": int(slab), "itr4_workbook_layers": int(utility_slab)},
    }
    return {"policy_version": POLICY_VERSION, "status": status, "findings": findings,
            "fields": official, "comparison": comparison,
            "exportable": status in {"EXACT", "UTILITY_ROUNDED_CONSISTENT"} and not findings}
