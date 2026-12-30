"""NARROW AY 2026-27 new-regime arithmetic preview, not a return computation.
Input is CA-confirmed ordinary TOTAL TAXABLE income (not gross income).
No deductions, special-rate income, surcharge, interest, late fees, credits or
final refund/payable calculation. Do not use for filing. See docs/research.md.
"""
from decimal import Decimal
D = Decimal

def round_ten(amount: Decimal) -> int:
    # Ignore paise then round the rupee amount; supported positive numbers only.
    return ((int(amount) + 5) // 10) * 10

def preview_new_regime_tax(taxable_income: int, *, resident_individual: bool, ordinary_income_only: bool) -> dict:
    if type(taxable_income) is not int or taxable_income < 0 or taxable_income > 5_000_000 or not resident_individual or not ordinary_income_only:
        raise ValueError("Unsupported preview: resident individual, ordinary taxable income up to ₹50 lakh only.")
    income = D(round_ten(D(taxable_income)))
    prior = D(0)
    tax = D(0)
    breakdown = []
    for ceiling, rate in [(400000,"0"),(800000,".05"),(1200000,".10"),(1600000,".15"),(2000000,".20"),(2400000,".25"),(5000000,".30")]:
        amount = max(D(0), min(income, D(ceiling)) - prior)
        value = amount * D(rate)
        if amount:
            breakdown.append({"lower": int(prior), "upper": ceiling, "rate": str(D(rate)*100), "amount": str(value)})
        tax += value
        prior = D(ceiling)
    rebate = min(tax, D(60000)) if income <= 1200000 else D(0)
    marginal_relief = max(D(0), tax - (income - 1200000)) if income > 1200000 else D(0)
    after_relief = tax - rebate - marginal_relief
    cess = after_relief * D(".04")
    return {"assessment_year": "2026-27", "regime": "NEW", "taxable_income_rounded_rupees": int(income),
            "slab_breakdown": breakdown, "tax_before_relief": str(tax),
            "rebate_87a": str(rebate), "rebate_marginal_relief": str(marginal_relief),
            "cess": str(cess), "tax_before_credits_and_interest_rupees": round_ten(after_relief + cess),
            "status": "ILLUSTRATIVE_PREVIEW_ONLY"}
