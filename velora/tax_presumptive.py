"""Sections 44AD and 44ADA for a reconciled current-year receipt base."""

from datetime import date

from .tax_eligibility import finding
from .tax_rules import AY_START, D, FY_END, FY_START, ZERO, rupees

CASH = {"CASH", "NON_ACCOUNT_PAYEE_CHEQUE_DRAFT"}
QUALIFYING = {"ACCOUNT_PAYEE_CHEQUE_DRAFT", "ECS", "RULE_6ABBA"}


def presumptive_income(scheme: str, declarations: dict, turnover, professional_receipts) -> tuple[dict | None, list]:
    inputs = declarations.get("presumptive") or {}
    reasons = []

    def issue(key, reason, category="DECLARATION"):
        reasons.append(finding(key, reason, "S" + scheme, category))

    if not inputs:
        issue("PRESUMPTIVE_DECLARATION", "Record the business eligibility, receipt classifications and declared profit.")
        return None, reasons
    kind = inputs.get("business_kind")
    base = turnover if scheme == "44AD" else professional_receipts
    competing_base = professional_receipts if scheme == "44AD" else turnover
    if competing_base not in (None, ZERO):
        issue("MIXED_BUSINESS_SCHEMES", "The other reconciled receipt category requires its own reconciliation and calculation.",
              "UNSUPPORTED")
    if scheme == "44AD":
        if kind is None:
            issue("BUSINESS_CATEGORY", "Confirm the eligible business category.")
        elif kind != "ELIGIBLE_BUSINESS":
            issue("BUSINESS_CATEGORY", "The declared business type cannot use Section 44AD.", "INELIGIBLE")
        if inputs.get("history_44ad_reviewed") is not True:
            issue("44AD_HISTORY", "Review prior participation and confirm the year of any disqualifying break.")
        elif inputs.get("disqualifying_44ad_break_ay_start", 0) and inputs["disqualifying_44ad_break_ay_start"] >= 2021:
            issue("44AD_LOCKOUT", "AY 2026–27 falls in the five assessment years after the confirmed break.", "INELIGIBLE")
        if inputs.get("claims_44ad_excluded_deduction") is not False:
            excluded = inputs.get("claims_44ad_excluded_deduction")
            issue("44AD_DEDUCTION_RESTRICTION", "Confirm no disqualifying deduction under Section 44AD was claimed."
                  if excluded is None else "The claimed deduction excludes use of Section 44AD.",
                  "DECLARATION" if excluded is None else "INELIGIBLE")
    else:
        if kind is None or not inputs.get("profession"):
            issue("PROFESSION", "Confirm the specified profession under Section 44AA(1).")
        elif kind != "SPECIFIED_PROFESSION":
            issue("PROFESSION", "Section 44ADA requires a specified profession.", "INELIGIBLE")
        elif inputs["profession"] == "OTHER":
            issue("PROFESSION", "The profession requires independent verification against the notified list.", "UNSUPPORTED")
    if base is None or base <= 0:
        issue("RECEIPT_BASE", "Verify positive annual turnover or professional receipts for the selected scheme.", "EVIDENCE")
    if not inputs.get("sources"):
        issue("RECEIPT_SOURCES", "Attach a current CA-verified receipt ledger or equivalent evidence.", "EVIDENCE")
    buckets = inputs.get("receipt_buckets")
    if buckets is None:
        issue("RECEIPT_CLASSIFICATION", "Confirm the payment modes, receipt dates and any outstanding turnover.")
    declared = inputs.get("declared_profit")
    if declared is None:
        issue("PRESUMPTIVE_PROFIT", "Confirm the actual presumptive income declaration, including any higher profit.")
    due = declarations.get("filing_due_date")
    due = date.fromisoformat(due) if due else None
    if scheme == "44AD" and (not due or due < AY_START):
        issue("44AD_RECEIPT_CUTOFF", "Confirm the applicable Section 139(1) due date for receipt classification.")
    if reasons:
        return None, reasons

    cash, qualifying = ZERO, ZERO
    total = sum((D(row["amount"]) for row in buckets), ZERO)
    if total != base:
        issue("RECEIPTS_DONT_RECONCILE", "The receipt classification total must match verified turnover or gross receipts.",
              "EVIDENCE")
    for row in buckets:
        paid = date.fromisoformat(row["received_on"]) if row["received_on"] else None
        if paid and paid < FY_START:
            issue("RECEIPTS_PRIOR_PERIOD", "Pre-FY amounts require separate receipt and accrual review.", "UNSUPPORTED")
        if paid and FY_START <= paid <= FY_END and row["mode"] in CASH:
            cash += D(row["amount"])
        if scheme == "44AD" and paid and FY_START <= paid < due and row["mode"] in QUALIFYING:
            qualifying += D(row["amount"])
    base_limit, raised_limit = (2_00_00_000, 3_00_00_000) if scheme == "44AD" else (50_00_000, 75_00_000)
    cash_within_limit = cash * 100 <= base * 5
    applicable_limit = raised_limit if cash_within_limit else base_limit
    if base > applicable_limit:
        issue("PRESUMPTIVE_RECEIPT_LIMIT", "Verified receipts exceed the scheme limit for the confirmed FY cash share.",
              "INELIGIBLE")
    minimum = (qualifying * D(".06") + (base - qualifying) * D(".08")
               if scheme == "44AD" else base * D(".50"))
    profit = D(declared)
    if profit < minimum:
        issue("PROFIT_BELOW_MINIMUM", "The declared profit is below the presumptive minimum. Refer for books or audit review.",
              "INELIGIBLE")
    if profit > base:
        rule_number = 8 if scheme == "44AD" else 13
        reasons.append(finding("PROFIT_EXCEEDS_RECEIPTS",
            f"AY 2026–27 ITR-4 validation rule {rule_number} rejects declared profit above verified receipts. "
            "Reconcile the receipts and profit or refer the case for another return form.",
            "ITR4_VALIDATION", "INELIGIBLE"))
    if reasons:
        return None, reasons
    return {"scheme": scheme, "verified_receipts": rupees(base), "cash_or_deemed_cash_during_fy": rupees(cash),
            "cash_within_five_percent": cash_within_limit, "receipt_limit": rupees(D(applicable_limit)),
            "qualifying_6_percent_base": rupees(qualifying) if scheme == "44AD" else None,
            "remaining_8_percent_base": rupees(base - qualifying) if scheme == "44AD" else None,
            "minimum_presumptive_income": format(minimum, "f"), "declared_presumptive_income": rupees(profit),
            "sources": inputs["sources"]}, []


def business_regime_option(regime: str, declarations: dict) -> str:
    election = declarations.get("business_election")
    if not election:
        return "UNCONFIRMED"
    action, prior = election["action"], election["prior_state"]
    due, filed = declarations.get("filing_due_date"), election["filed_on"]
    return_date = declarations.get("filing_date")
    if action != "NONE":
        if not due or not filed or not return_date or filed < AY_START.isoformat() or filed > min(due, return_date):
            return "UNCONFIRMED"
        if (action, prior) not in {("OPT_OUT_OF_NEW", "DEFAULT_NEW"), ("WITHDRAW_OLD", "CONTINUING_OLD")}:
            return "UNAVAILABLE"
    selected = "OLD" if action == "OPT_OUT_OF_NEW" or (prior == "CONTINUING_OLD" and action == "NONE") else "NEW"
    return "AVAILABLE" if selected == regime else "UNAVAILABLE"
