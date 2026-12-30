"""Evaluate the two notified forms separately from the supported calculation scope."""

from .tax_rules import AY, D, FORM_LIMIT

FORM_EXCLUSIONS = {
    "foreign_income_assets_or_signing_authority": "Foreign income, assets or signing authority.",
    "carried_or_carryforward_loss": "Brought forward or carry forward losses.",
    "company_director": "Company directorship.",
    "unlisted_equity": "Unlisted equity holding.",
    "deferred_esop": "Deferred employee stock option tax.",
    "special_rate_or_prohibited_income": "Special rate or otherwise prohibited income.",
    "other_form_exclusion": "Another exclusion under Rule 12 or the notified form.",
}
REQUIRED = (
    "taxpayer_type", "residence", "salary", "interest", "business", "house_properties", "capital_gains",
    "agricultural_income", "other_ordinary_income", *FORM_EXCLUSIONS,
)


def finding(key: str, text: str, rule: str, category: str = "REVIEW") -> dict:
    return {"key": key, "reason": text, "rule": rule, "category": category}


def eligibility(year: str, form: str, d: dict, ordinary_income, presumptive_issue=None) -> dict:
    notified = "RULE12_" + form.replace("-", "")
    required = (*REQUIRED, "section_194n") if form == "ITR-1" else REQUIRED
    missing = [] if year != AY else [finding(key, f"Confirm {key.replace('_', ' ')}.", notified, "DECLARATION")
                                     for key in required if d.get(key) is None]
    ineligible = [finding(key, reason, notified) for key, reason in FORM_EXCLUSIONS.items() if d.get(key)]
    outside = []

    def block(assertion, key, reason):
        if assertion:
            ineligible.append(finding(key, reason, notified))

    def defer(assertion, key, reason):
        if assertion:
            outside.append(finding(key, reason, notified, "UNSUPPORTED"))

    if year != AY:
        defer(True, "assessment_year", "The ruleset covers AY 2026–27.")
        return {"form": form, "status": "OUTSIDE_PROTOTYPE", "rules": [notified], "reasons": outside,
                "missing_declarations": [], "unsupported_scenarios": outside}

    taxpayer = d.get("taxpayer_type")
    business = d.get("business")
    block(d.get("residence") in {"RNOR", "NON_RESIDENT"}, "residence", "The form requires ordinary residence.")
    if form == "ITR-1":
        block(taxpayer not in {None, "INDIVIDUAL"}, "taxpayer_type", "ITR-1 is for individuals.")
        block(business not in {None, "NONE"}, "business", "Business or professional income is excluded from ITR-1.")
        block(d.get("section_194n"), "section_194n", "Tax deducted under Section 194N excludes ITR-1.")
    else:
        block(taxpayer == "OTHER", "taxpayer_type", "ITR-4 requires an eligible individual, HUF or non-LLP firm.")
        block(taxpayer == "HUF" and business == "44ADA", "business", "Section 44ADA does not cover HUFs.")
        block(business in {"NONE", "OTHER"}, "business", "ITR-4 requires qualifying presumptive income.")
        defer(taxpayer in {"HUF", "RESIDENT_NON_LLP_FIRM"}, "taxpayer_type", "Entity computation needs CA referral.")
        defer(business == "44AE", "business", "Section 44AE computation needs CA referral.")
        if presumptive_issue:
            for issue in presumptive_issue:
                if issue["category"] == "INELIGIBLE":
                    ineligible.append(issue)
                elif issue["category"] in {"EVIDENCE", "DECLARATION"}:
                    missing.append(issue)
                else:
                    outside.append(issue)
    block((d.get("house_properties") or 0) > 2, "house_properties", "More than two house properties.")
    defer((d.get("house_properties") or 0) in {1, 2}, "house_properties", "House property calculation needs CA referral.")
    block(d.get("capital_gains") == "OTHER", "capital_gains", "Gains other than permitted Section 112A gains.")
    if d.get("capital_gains") == "112A_ONLY":
        gain = d.get("section_112a_gain")
        if gain is None:
            missing.append(finding("section_112a_gain", "Confirm the Section 112A gain.", notified, "DECLARATION"))
        else:
            block(D(gain) > 125_000, "section_112a_gain", "Section 112A gains exceed INR 125,000.")
            defer(D(gain) <= 125_000, "capital_gains", "Section 112A gains need CA referral.")
    agricultural = D(d["agricultural_income"]) if d.get("agricultural_income") is not None else None
    block(agricultural is not None and agricultural > 5000, "agricultural_income", "Agricultural income exceeds INR 5,000.")
    defer(agricultural is not None and 0 < agricultural <= 5000, "agricultural_income", "Agricultural income needs CA referral.")
    defer(d.get("other_ordinary_income"), "other_ordinary_income", "Other ordinary sources need CA referral.")
    defer(d.get("additional_exemptions_or_deductions"), "additional_claims",
          "Additional exemptions or deductions need CA referral.")
    for income, scope in (("salary", "ordinary_salary_pension_only"), ("interest", "ordinary_bank_interest_only")):
        if d.get(income) and d.get(scope) is None:
            missing.append(finding(scope, f"Confirm the {income} income category.", notified, "DECLARATION"))
        defer(d.get(income) and d.get(scope) is False, scope, f"The disclosed {income} category needs CA referral.")
    declared_total = d.get("form_total_income_excluding_112a")
    if outside or ordinary_income is None:
        if outside and declared_total is not None:
            ordinary_income = D(declared_total)
        elif not ineligible:
            missing.append(finding("form_total_income", "Confirm total income within the form limit.", notified,
                                   "DECLARATION" if outside else "EVIDENCE"))
    block(ordinary_income is not None and ordinary_income > FORM_LIMIT, "form_total_income", "Total income exceeds INR 50 lakh.")
    if ineligible:
        status = "STATUTORILY_INELIGIBLE"
    elif missing:
        status = "INSUFFICIENT_INFORMATION"
    elif outside:
        status = "OUTSIDE_PROTOTYPE"
    else:
        status = "STATUTORILY_ELIGIBLE"
    return {"form": form, "status": status, "rules": [notified], "reasons": ineligible + outside + missing,
            "missing_declarations": [item for item in missing if item["category"] == "DECLARATION"],
            "unsupported_scenarios": outside}
