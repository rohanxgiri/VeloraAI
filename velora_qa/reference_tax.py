"""Clean-room AY 2026-27 reference calculation for the Velora-supported subset.

Written from the statutory text and official validation artifacts listed in
``docs/m4_statutory_research.md``. It imports nothing from ``velora`` and uses
exact rational arithmetic in rupees, so the only rounding is the rounding that a
provision prescribes. It exists to cross-check hand-worked fixture expectations;
it is not a production tax engine and must not be used to file a return.

Scope (mirrors what M3 claims to support, nothing more):
* resident individual (ordinarily resident) under the new or old regime;
* salary or employer pension, ordinary bank interest, Section 44AD/44ADA income;
* old-regime Sections 80C, 80TTA and 80TTB only;
* Sections 234A, 234B, 234C and 234F where self-assessment tax, if any, is paid on
  the filing date; Rule 119A rounding; Sections 288A and 288B rounding.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction as F

FY_START, FY_END, AY_START = date(2025, 4, 1), date(2026, 3, 31), date(2026, 4, 1)
BELATED_LAST_DAY = date(2026, 12, 31)  # Section 139(4) for AY 2026-27

# Finance Act, 2025 First Schedule / Section 115BAC(1A): (upper limit of band, percent)
NEW_BANDS = ((400_000, 0), (800_000, 5), (1_200_000, 10), (1_600_000, 15),
             (2_000_000, 20), (2_400_000, 25), (None, 30))
OLD_EXEMPT = {"UNDER_60": 250_000, "60_TO_79": 300_000, "80_PLUS": 500_000}
ADVANCE_TAX_SCHEDULE = (  # Section 211(1)(a) and 234C(1)(a): date, cumulative %, tolerance %, months
    (date(2025, 6, 15), 15, 12, 3), (date(2025, 9, 15), 45, 36, 3),
    (date(2025, 12, 15), 75, 75, 3), (date(2026, 3, 15), 100, 100, 1),
)
CASH_MODES = {"CASH", "NON_ACCOUNT_PAYEE_CHEQUE_DRAFT"}
BANK_MODES = {"ACCOUNT_PAYEE_CHEQUE_DRAFT", "ECS", "RULE_6ABBA"}


def r288(value: F) -> F:
    """Sections 288A/288B: discard paise, then nearest multiple of ten (five rounds up)."""
    whole = int(max(F(0), value))  # int() truncates the paise of a non-negative amount
    return F((whole + 5) // 10 * 10)


def months_inclusive(start: date, end: date) -> int:
    """Rule 119A(a): a part of a month counts as a full month."""
    if end < start:
        return 0
    return (end.year - start.year) * 12 + (end.month - start.month) + 1


def interest_base(amount: F) -> F:
    """Rule 119A(b): round the amount down to a multiple of one hundred, ignoring any fraction."""
    return F(int(max(F(0), amount)) // 100 * 100)


def slab_tax(total_income: F, regime: str, age: str) -> F:
    bands = NEW_BANDS if regime == "NEW" else (
        (OLD_EXEMPT[age], 0), (500_000, 5), (1_000_000, 20), (None, 30))
    tax, lower = F(0), F(0)
    for upper, rate in bands:
        top = total_income if upper is None else min(total_income, F(upper))
        if top > lower:
            tax += (top - lower) * rate / 100
        if upper is not None:
            lower = max(lower, F(upper))
    return tax


def rebate_87a(total_income: F, tax: F, regime: str) -> tuple[F, F]:
    """Section 87A: (rebate, marginal relief). The ITR schema reports their sum in Rebate87A."""
    if regime == "NEW":
        if total_income <= 1_200_000:
            return min(tax, F(60_000)), F(0)
        return F(0), max(F(0), tax - (total_income - 1_200_000))
    return (min(tax, F(12_500)) if total_income <= 500_000 else F(0)), F(0)


@dataclass(frozen=True)
class Receipt:
    amount: F
    mode: str  # CASH, NON_ACCOUNT_PAYEE_CHEQUE_DRAFT, ACCOUNT_PAYEE_CHEQUE_DRAFT, ECS, RULE_6ABBA, OTHER, OUTSTANDING
    received_on: date | None


@dataclass(frozen=True)
class PresumptiveResult:
    scheme: str
    receipts: F
    cash_in_fy: F
    limit: F
    within_limit: bool
    e1a_bank_before_due: F  # utility E1a / E3a
    e1b_cash: F             # utility E1b / E3b
    e1c_other: F            # utility E1c / E3c
    minimum: F
    declared: F
    meets_minimum: bool
    declared_exceeds_receipts: bool


def presumptive(scheme: str, receipts: list[Receipt], declared: F, due: date) -> PresumptiveResult:
    """Sections 44AD(1) and 44ADA(1) with the cash-share proviso (cash includes non-account-payee
    cheques and drafts). The six percent rate needs a prescribed mode *and* receipt during the FY
    or before the Section 139(1) due date ("before" is read strictly)."""
    total = sum((item.amount for item in receipts), F(0))
    cash = sum((item.amount for item in receipts if item.mode in CASH_MODES and item.received_on
                and FY_START <= item.received_on <= FY_END), F(0))
    bank = sum((item.amount for item in receipts if item.mode in BANK_MODES and item.received_on
                and FY_START <= item.received_on < due), F(0))
    all_cash = sum((item.amount for item in receipts if item.mode in CASH_MODES), F(0))
    other = total - bank - all_cash
    base, raised = (20_000_000, 30_000_000) if scheme == "44AD" else (5_000_000, 7_500_000)
    limit = F(raised) if cash * 100 <= total * 5 else F(base)
    minimum = bank * F(6, 100) + (total - bank) * F(8, 100) if scheme == "44AD" else total / 2
    return PresumptiveResult(scheme, total, cash, limit, total <= limit, bank, all_cash, other,
                             minimum, declared, declared >= minimum, declared > total)


@dataclass(frozen=True)
class Payment:
    paid_on: date
    amount: F


@dataclass
class Inputs:
    regime: str
    age: str = "UNDER_60"
    salary: F = F(0)              # salary or employer pension eligible for Section 16(ia)
    interest: F = F(0)            # ordinary bank interest (all of it)
    savings_interest: F | None = None  # the part that is savings-account interest (80TTA base)
    business: F = F(0)            # presumptive income already determined
    claims: dict = field(default_factory=dict)  # section -> claimed qualifying amount
    tds: F = F(0)
    tcs: F = F(0)
    advance: tuple = ()
    self_assessment: tuple = ()   # supported only when paid on the filing date
    due: date = date(2026, 7, 31)
    filing: date = date(2026, 7, 10)
    required_to_file: bool = True


def compute(inp: Inputs) -> dict:
    """Return every intermediate with exact rational values. ``None`` marks an unsupported part."""
    out: dict = {}
    has_business = inp.business > 0
    standard = min(inp.salary, F(75_000 if inp.regime == "NEW" else 50_000))
    gti = inp.salary - standard + inp.interest + inp.business
    allowed = {}
    remaining = gti
    if inp.regime == "OLD":
        caps = {"80C": F(150_000), "80TTA": F(10_000), "80TTB": F(50_000)}
        for section in ("80C", "80TTA", "80TTB"):
            if section not in inp.claims:
                continue
            claim = F(inp.claims[section])
            if section == "80TTA":
                if inp.age != "UNDER_60":
                    raise ValueError("Section 80TTA(2) excludes senior citizens.")
                claim = min(claim, inp.savings_interest if inp.savings_interest is not None else inp.interest)
            if section == "80TTB":
                if inp.age == "UNDER_60":
                    raise ValueError("Section 80TTB requires a resident senior citizen.")
                claim = min(claim, inp.interest)
            amount = max(F(0), min(claim, caps[section], remaining))
            allowed[section] = amount
            remaining -= amount
    via = sum(allowed.values(), F(0))
    total_income = r288(gti - via)
    tax = slab_tax(total_income, inp.regime, inp.age)
    rebate, relief = rebate_87a(total_income, tax, inp.regime)
    after = tax - rebate - relief
    if total_income > 5_000_000:
        raise ValueError("Above INR 50 lakh surcharge applies and neither form is available.")
    cess = after * F(4, 100)
    liability = after + cess
    out.update(standard_deduction=standard, gross_total_income=gti, deductions=allowed,
               deductions_total=via, total_income=total_income, tax_on_total_income=tax,
               rebate_87a=rebate, marginal_relief_87a=relief, tax_after_rebate=after,
               cess=cess, tax_before_credits=liability)

    window_ok = AY_START <= inp.filing <= BELATED_LAST_DAY
    if not window_ok:
        out.update(interest_234a=None, interest_234b=None, interest_234c=None, fee_234f=None,
                   payable=None, refund=None, unsupported="FILING_DATE_OUTSIDE_SUPPORTED_WINDOW")
        return out
    if any(item.paid_on != inp.filing for item in inp.self_assessment):
        out.update(interest_234a=None, interest_234b=None, interest_234c=None, fee_234f=None,
                   payable=None, refund=None, unsupported="INTERIM_SELF_ASSESSMENT_PAYMENT")
        return out

    advance_total = sum((p.amount for p in inp.advance if FY_START <= p.paid_on <= FY_END), F(0))
    sat_total = sum((p.amount for p in inp.self_assessment), F(0))
    assessed = max(F(0), liability - inp.tds - inp.tcs)  # Section 234B Explanation 1 / 209
    exempt_senior = inp.age != "UNDER_60" and not has_business  # Section 207(2)
    obligation = assessed >= 10_000 and not exempt_senior        # Section 208

    late = inp.filing > inp.due
    a = F(0)
    if late:
        a = interest_base(assessed - advance_total) * months_inclusive(inp.due + timedelta(days=1), inp.filing) / 100
    b = c = F(0)
    schedule = []
    if obligation:
        if advance_total < assessed * F(90, 100):
            b = interest_base(assessed - advance_total) * months_inclusive(AY_START, inp.filing) / 100
        rows = ADVANCE_TAX_SCHEDULE[-1:] if has_business else ADVANCE_TAX_SCHEDULE
        for deadline, target, tolerance, count in rows:
            paid = sum((p.amount for p in inp.advance if p.paid_on <= deadline), F(0))
            charge = F(0)
            if paid < assessed * tolerance / 100:
                charge = interest_base(assessed * target / 100 - paid) * count / 100
            schedule.append((deadline, charge))
            c += charge
    fee = F(0)
    if late and inp.required_to_file:
        fee = F(1_000 if total_income <= 500_000 else 5_000)
    balance = liability + a + b + c + fee - inp.tds - inp.tcs - advance_total - sat_total
    out.update(assessed_tax=assessed, advance_tax_obligation=obligation, interest_234a=a,
               interest_234b=b, interest_234c=c, instalments_234c=schedule, fee_234f=fee,
               balance=balance, payable=r288(balance) if balance > 0 else F(0),
               refund=r288(-balance) if balance < 0 else F(0))
    return out


def excel_round(value: F, digits: int = 0) -> F:
    """Excel ROUND (half away from zero)."""
    scale = F(10) ** digits
    scaled = value * scale
    sign = -1 if scaled < 0 else 1
    whole = int(abs(scaled))
    if abs(scaled) - whole >= F(1, 2):
        whole += 1
    return sign * F(whole) / scale


def utility_field_rounding(result: dict, inp: Inputs, *, tax_on_total_income_rounding: str = "ROUND") -> dict:
    """Re-express a statutory result the way the official v1.2 Excel utility fills integer fields.

    Verified from worksheet formulas (ITR-1 and ITR-4 v1.2): TaxPayableOnRebate =
    ROUND(TotalTaxPayable - Rebate87A, 0); EducationCess = ROUND(TaxPayableOnRebate * 0.04, 0);
    GrossTaxLiability = ROUND(sum, 0); BalTaxPayable and RefundDue = ROUND(..., -1).
    NOT verified: the macro that fills TotalTaxPayable. ``tax_on_total_income_rounding`` states the
    assumption used for that one cell; integer slab tax makes the assumption irrelevant.
    """
    tax = result["tax_on_total_income"]
    tax_cell = excel_round(tax) if tax_on_total_income_rounding == "ROUND" else F(int(tax))
    rebate_cell = (result["rebate_87a"] + result["marginal_relief_87a"])
    if tax_cell != tax:  # recompute the rebate formula on the integer cell, as the workbook does
        ti = result["total_income"]
        if inp.regime == "NEW":
            rebate_cell = (min(tax_cell, F(60_000)) if ti <= 1_200_000
                           else (tax_cell - (ti - 1_200_000) if tax_cell > ti - 1_200_000 else F(0)))
        else:
            rebate_cell = min(tax_cell, F(12_500)) if ti <= 500_000 else F(0)
    on_rebate = excel_round(tax_cell - rebate_cell)
    cess = excel_round(on_rebate * F(4, 100))
    gross = excel_round(on_rebate + cess)
    interest_fee = sum((result[key] for key in ("interest_234a", "interest_234b", "interest_234c", "fee_234f")), F(0))
    total = gross + interest_fee
    paid = inp.tds + inp.tcs + sum((p.amount for p in inp.advance), F(0)) + sum((p.amount for p in inp.self_assessment), F(0))
    return {"TotalTaxPayable": tax_cell, "Rebate87A": rebate_cell, "TaxPayableOnRebate": on_rebate,
            "EducationCess": cess, "GrossTaxLiability": gross, "TotTaxPlusIntrstPay": total,
            "TotalTaxesPaid": paid, "BalTaxPayable": excel_round(max(F(0), total - paid), -1),
            "RefundDue": excel_round(max(F(0), paid - total), -1)}


def as_money(value: F | None) -> str | None:
    """Render an exact rational as a two-decimal string, refusing values needing more precision."""
    if value is None:
        return None
    scaled = value * 100
    if scaled.denominator != 1:
        raise ValueError(f"{value} is not representable in whole paise.")
    whole = scaled.numerator
    sign = "-" if whole < 0 else ""
    return f"{sign}{abs(whole) // 100}.{abs(whole) % 100:02d}"
