"""AY 2026-27 rules for ordinary income under the Income-tax Act, 1961."""

from datetime import date
from decimal import Decimal

D = Decimal
AY = "2026-27"
VERSION = "ay2026-27-m3-v3"
FY_START = date(2025, 4, 1)
FY_END = date(2026, 3, 31)
AY_START = date(2026, 4, 1)
FILING_DUE_DATES = {"ITR-1": date(2026, 7, 31), "ITR-4": date(2026, 8, 31)}
FORM_LIMIT = D(5_000_000)
ZERO = D(0)
NEW_SLABS = ((400_000, 0), (800_000, 5), (1_200_000, 10), (1_600_000, 15),
             (2_000_000, 20), (2_400_000, 25), (None, 30))
OLD_EXEMPTION = {"UNDER_60": 250_000, "60_TO_79": 300_000, "80_PLUS": 500_000}
CREDIT_NAMES = ("tds", "tcs", "advance_tax", "self_assessment_tax")


def rupees(value: Decimal | None) -> str | None:
    return format(value.quantize(D(".01")), "f") if value is not None else None


def round10(value: Decimal) -> Decimal:
    """Sections 288A/B discard paise, then round the rupee amount to ten."""
    return D((int(max(ZERO, value)) + 5) // 10 * 10)


def exemption(regime: str, age: str) -> int:
    return NEW_SLABS[0][0] if regime == "NEW" else OLD_EXEMPTION[age]


def income_breakdown(salary: Decimal, interest: Decimal, business: Decimal, claims: list[dict],
                     age: str, regime: str) -> tuple[dict, Decimal, Decimal, list[str]]:
    standard = min(salary, D(75_000 if regime == "NEW" else 50_000))
    gti = salary - standard + interest + business
    deductions = []
    used = ZERO
    issues = []
    for claim in sorted(claims, key=lambda item: item["section"]):
        section, amount = claim["section"], D(claim["eligible_amount"])
        cap = D(150_000) if section == "80C" else D(10_000 if section == "80TTA" else 50_000)
        mismatch = ((section == "80TTA" and age != "UNDER_60") or
                    (section == "80TTB" and age == "UNDER_60") or
                    (section != "80C" and amount > interest))
        reason = None
        if regime == "NEW":
            allowed = ZERO
            reason = "This deduction is unavailable under Section 115BAC."
        elif mismatch:
            allowed = ZERO
            issues.append(section)
            reason = "The claim conflicts with the verified age category or aggregate bank interest."
        else:
            allowed = min(amount, cap, gti - used)
            if allowed < amount:
                reason = "Restricted by the section limit or remaining gross total income."
        used += allowed
        deductions.append({"section": section, "claimed": rupees(amount), "allowed": rupees(allowed),
                           "reason": reason, "sources": claim["sources"]})
    total = gti - used
    return ({"gross_salary_pension": rupees(salary), "ordinary_bank_interest": rupees(interest),
             "presumptive_income": rupees(business), "gross_income": rupees(salary + interest + business),
             "standard_deduction_16ia": rupees(standard), "gross_total_income": rupees(gti),
             "deductions": deductions, "deductions_total": rupees(used),
             "total_income_before_rounding": rupees(total), "total_taxable_income": rupees(round10(total))},
            gti, total, issues)


def ordinary_tax(taxable: Decimal, regime: str, age: str) -> tuple[dict, Decimal]:
    bands = NEW_SLABS if regime == "NEW" else ((exemption(regime, age), 0), (500_000, 5),
                                                (1_000_000, 20), (None, 30))
    prior, tax, rows = ZERO, ZERO, []
    for ceiling, rate in bands:
        part = max(ZERO, min(taxable, D(ceiling) if ceiling is not None else taxable) - prior)
        if part:
            value = part * rate / 100
            rows.append({"lower": int(prior), "upper": ceiling, "percent": rate,
                         "taxable_at_rate": rupees(part), "tax": rupees(value)})
            tax += value
        if ceiling is not None:
            prior = D(ceiling)
    limit, maximum = (1_200_000, 60_000) if regime == "NEW" else (500_000, 12_500)
    rebate = min(tax, D(maximum)) if taxable <= limit else ZERO
    relief = max(ZERO, tax - (taxable - limit)) if regime == "NEW" and taxable > limit else ZERO
    # Both supported forms cap ordinary income at INR 50 lakh. Above that scope surcharge is unresolved.
    surcharge = ZERO if taxable <= FORM_LIMIT else None
    cess = (tax - rebate - relief) * D(".04") if surcharge is not None else None
    before_credits = tax - rebate - relief + cess if cess is not None else None
    return ({"slabs": rows, "tax_before_rebate": rupees(tax), "rebate_87a": rupees(rebate),
             "rebate_marginal_relief_87a": rupees(relief), "surcharge": rupees(surcharge),
             "health_and_education_cess": rupees(cess), "tax_before_credits_and_interest": rupees(before_credits)},
            before_credits)
