"""Self assessment payment and interest calculations for the supported cases."""

from datetime import date, timedelta

from .tax_rules import AY_START, CREDIT_NAMES, D, FY_END, FY_START, ZERO, exemption, round10, rupees

INSTALMENTS = ((date(2025, 6, 15), 15, 12, 3), (date(2025, 9, 15), 45, 36, 3),
               (date(2025, 12, 15), 75, 75, 3), (date(2026, 3, 15), 100, 100, 1))


def months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month + 1 if end >= start else 0


def interest(base, count: int):
    return (max(ZERO, base) // 100 * 100) * count / 100


def dated_payments(records: list[dict], value, start: date, end: date) -> list[tuple] | None:
    if value is None or any(not row["payment_date"] for row in records):
        return None
    refs = [row["event_reference"] for row in records if row.get("event_reference")]
    if len(refs) != len(set(refs)):
        return None
    entries = [(date.fromisoformat(row["payment_date"]), D(row["amount"])) for row in records]
    if sum((amount for _, amount in entries), ZERO) != value or any(
        not start <= paid <= end for paid, _ in entries
    ):
        return None
    return entries


def settlements(tax, rounded_income, gross_total, age: str, regime: str, declarations: dict,
                credits: dict, records: dict, *, presumptive: bool) -> tuple[dict, list[str]]:
    """A missing component propagates to the balance. Results use the declared filing date."""
    reasons = []
    filing = declarations.get("filing_date")
    due = declarations.get("filing_due_date")
    filing = date.fromisoformat(filing) if filing else None
    due = date.fromisoformat(due) if due else None
    required = declarations.get("required_to_file")
    dates_ok = (filing and due and AY_START <= filing <= date(2026, 12, 31)
                and AY_START <= due <= date(2026, 12, 31))
    advance = dated_payments(records.get("advance_tax", []), credits["advance_tax"], FY_START, FY_END)
    sat = dated_payments(records.get("self_assessment_tax", []), credits["self_assessment_tax"],
                         AY_START, filing) if dates_ok else None
    withholding = (credits["tds"] + credits["tcs"]
                   if credits["tds"] is not None and credits["tcs"] is not None else None)
    assessed = max(ZERO, tax - withholding) if withholding is not None else None
    if withholding is None:
        reasons.append("WITHHOLDING_CREDITS_UNKNOWN")
    if advance is None:
        reasons.append("ADVANCE_TAX_EVIDENCE")
    if not dates_ok:
        reasons.append("FILING_DATES")
    if sat is None:
        reasons.append("SELF_ASSESSMENT_TAX_EVIDENCE")
    a = b = c = fee = None
    schedule = []
    late = dates_ok and filing > due
    if dates_ok:
        if not late:
            a = fee = ZERO
        else:
            if required is None or (required is False and gross_total > exemption(regime, age)):
                reasons.append("FILING_OBLIGATION")
            else:
                fee = D(1000 if rounded_income <= 500_000 else 5000) if required else ZERO
            if assessed is not None and advance is not None and sat is not None:
                prepaid = sum((value for paid, value in sat if paid <= due), ZERO)
                a = interest(assessed - credits["advance_tax"] - prepaid, months(due + timedelta(days=1), filing))
    if assessed is not None and advance is not None:
        no_advance_obligation = assessed < 10_000 or (age != "UNDER_60" and not presumptive)
        if no_advance_obligation:
            b = c = ZERO
        else:
            shortfall = assessed - credits["advance_tax"]
            if credits["advance_tax"] >= assessed * D(".9"):
                b = ZERO
            elif dates_ok and sat is not None and not any(paid < filing and value for paid, value in sat):
                b = interest(shortfall, months(AY_START, filing))
            else:
                reasons.append("234B_INTERIM_PAYMENTS_OR_DATES")
            c = ZERO
            for deadline, target, tolerance, count in INSTALMENTS[-1:] if presumptive else INSTALMENTS:
                received = sum((amount for paid, amount in advance if paid <= deadline), ZERO)
                base = max(ZERO, assessed * target / 100 - received)
                amount = interest(base, count) if received < assessed * tolerance / 100 else ZERO
                schedule.append({"due_date": deadline.isoformat(), "target_percent": target,
                                 "advance_paid": rupees(received), "interest": rupees(amount)})
                c += amount
            if c and declarations.get("ordinary_interest_rules_apply") is not True:
                reasons.append("234C_SPECIAL_TIMING_REVIEW")
                c = None
                schedule = []
    components = (a, b, c, fee)
    payable = refund = None
    if all(value is not None for value in (*components, *credits.values())) and not reasons:
        balance = tax + sum(components, ZERO) - sum(credits.values(), ZERO)
        payable, refund = round10(max(ZERO, balance)), round10(max(ZERO, -balance))
    return ({"credits": {name: rupees(credits[name]) for name in CREDIT_NAMES},
             "interest_234a": rupees(a), "interest_234b": rupees(b), "interest_234c": rupees(c),
             "instalments_234c": schedule, "fee_234f": rupees(fee),
             "tax_payable": rupees(payable), "refund": rupees(refund)}, reasons)
