"""Deterministic internal ITR mapping from approved computation and CA declarations."""

from datetime import date
from decimal import Decimal
from hashlib import sha256

from .return_schema import MAPPING_VERSION, check_projection, return_sources
from .tax_case import source_refs as tax_source_refs
from .tax_presumptive import CASH, QUALIFYING
from .tax_rules import AY, FY_END, FY_START, CREDIT_NAMES, round10

D = Decimal
ZERO = D(0)
CREDIT_FIELDS = {"tds": "TDS", "tcs": "TCS", "advance_tax": "AdvanceTax", "self_assessment_tax": "SelfAssessmentTax"}
ABSENT = object()


def rupees(value) -> str:
    return format(D(value), ".2f")


class Mapping:
    def __init__(self, form: str, versions: dict, references: dict):
        self.form = form
        self.prefix = "/ITR/" + form.replace("-", "") + "/"
        self.income = "ITR1_IncomeDeductions" if form == "ITR-1" else "IncomeDeductions"
        self.tax = "ITR1_TaxComputation" if form == "ITR-1" else "TaxComputation"
        self.versions = versions
        self.references = references
        self.fields = {}
        self.projection = {}
        self.findings = {}

    def find(self, key, severity, message, field=None, rule=None):
        self.findings[key] = {"id": key, "severity": severity, "message": message, "field": field, "rule": rule}

    def field(self, key, label, value, origin, path=None, *, sources=(), money=False, official=ABSENT):
        state = origin
        if value is None and origin != "NOT_APPLICABLE":
            state = "MISSING" if origin == "DECLARED" else "UNKNOWN"
        elif money and value is not None:
            value = rupees(value)
            state = "ZERO" if D(value) == 0 else origin
        if official is ABSENT:
            official = value
            if money and value is not None:
                amount = D(value)
                if amount == int(amount):
                    official = int(amount)
                else:
                    official = None
                    self.find("fractional_official_values", "REVIEW",
                              "Review the exact statutory amounts. Utility whole-rupee fields can change the balance or refund.")
        paths = [self.prefix + item for item in ([path] if isinstance(path, str) else path or [])]
        self.fields[key] = {"key": key, "label": label, "state": state, "value": value, "official_paths": paths,
                            "provenance": {"origin": origin, "evidence_groups": list(sources), **self.versions}}
        for ref in paths:
            self.projection[ref] = {"field": key, "value": official}

    def declared(self, key, label, value, path=None, *, required=True, money=False, official=ABSENT):
        self.field(key, label, value, "DECLARED", path, sources=("return_declarations",),
                   money=money, official=official)
        if required and value is None:
            self.find("missing_" + key, "BLOCKING", f"Confirm {label.lower()}.", key)

    def computed(self, key, label, value, path=None, *, sources=(), applies=True):
        self.field(key, label, value if applies else None, "COMPUTED" if applies else "NOT_APPLICABLE",
                   path, sources=sources, money=True)
        if applies and value is None:
            self.find("unknown_" + key, "BLOCKING", f"{label} is unknown. Recheck the approved computation.", key)

    def schedule_value(self, key, path, value, *, money=False):
        if money and value is not None:
            amount = D(value)
            if amount != int(amount):
                self.find("fractional_official_values", "REVIEW",
                          "Review the exact statutory amounts. Utility whole-rupee fields can change the balance or refund.")
                return
            value = int(amount)
        if value is not None:
            full_path = self.prefix + path
            self.fields[key]["official_paths"].append(full_path)
            self.projection[full_path] = {"field": key, "value": value}

    def finish(self):
        schema = check_projection(self.form, self.projection)
        if schema["status"] != "VERIFIED_ARTIFACT":
            self.find("official_schema_unverified", "REVIEW",
                      "The pinned official schema was unavailable or did not match. Acknowledge the limited internal validation.",
                      rule="ITR_SCHEMA")
        for item in schema["failures"]:
            field = item["field"]
            token = sha256(item["path"].encode()).hexdigest()[:16]
            self.find("schema_" + token, "BLOCKING", "The mapped field violates the pinned AY schema.",
                      field, "ITR_SCHEMA")
        self.find("official_export_blocked", "INFO",
                  "Official JSON export requires a separate complete mapping and utility validation.")
        return schema


def identity_fields(mapping: Mapping, d: dict, tax_declarations: dict, expected_pan: str | None):
    for key, label, path in (
        ("first_name", "First name", "PersonalInfo/AssesseeName/FirstName"),
        ("middle_name", "Middle name", "PersonalInfo/AssesseeName/MiddleName"),
        ("last_name", "Taxpayer surname", "PersonalInfo/AssesseeName/SurNameOrOrgName"),
        ("pan", "Taxpayer PAN", "PersonalInfo/PAN"),
        ("date_of_birth", "Date of birth", "PersonalInfo/DOB"),
        ("employer_category", "Employer category", "PersonalInfo/EmployerCategory"),
        ("father_name", "Father's name for self declaration", "Verification/Declaration/FatherName"),
        ("verification_place", "Place of verification", "Verification/Place"),
    ):
        mapping.declared(key, label, d.get(key), path, required=key not in {"first_name", "middle_name"})
    pan = d.get("pan")
    if not expected_pan:
        mapping.find("case_identity_missing", "BLOCKING", "Confirm the taxpayer PAN in the audited intake profile.", "pan")
    elif pan is not None and pan != expected_pan:
        mapping.find("pan_mismatch", "BLOCKING", "The draft PAN differs from the verified case profile.", "pan")
    if dob := d.get("date_of_birth"):
        born = date.fromisoformat(dob)
        cutoff = date(FY_END.year, 4, 1)
        years = cutoff.year - born.year - ((cutoff.month, cutoff.day) < (born.month, born.day))
        age = "UNDER_60" if years < 60 else "60_TO_79" if years < 80 else "80_PLUS"
        if born > FY_END or age != tax_declarations.get("age"):
            mapping.find("age_mismatch", "BLOCKING", "The date of birth differs from the computation age category.",
                         "date_of_birth")
    is_salary = tax_declarations.get("salary")
    if d.get("employer_category") and (d["employer_category"] == "NA") == is_salary:
        mapping.find("employer_category_mismatch", "BLOCKING", "Employer category conflicts with supported salary evidence.",
                     "employer_category")
    address = d.get("address") or {}
    for key, label, field in (
        ("residence_number", "Residence number", "ResidenceNo"), ("locality", "Locality", "LocalityOrArea"),
        ("city", "Town or district", "CityOrTownOrDistrict"), ("state_code", "Domestic state code", "StateCode"),
        ("pin_code", "Postal PIN code", "PinCode"), ("mobile", "Domestic mobile number", "MobileNo"),
        ("email", "Email address", "EmailAddress"),
    ):
        value = address.get(key)
        mapping.declared(key, label, value, "PersonalInfo/Address/" + field,
                         official=int(value) if value and key in {"pin_code", "mobile"} else value)
    if address:
        mapping.field("country_code", "Country code for the declared domestic address", "91", "DECLARED",
                      "PersonalInfo/Address/CountryCode", sources=("return_declarations",))
        mapping.field("mobile_country_code", "Domestic mobile country code", 91, "DECLARED",
                      "PersonalInfo/Address/CountryCodeMobile", sources=("return_declarations",))
    for key, label, path, referral in (
        ("alternate_contact_applies", "Alternate address applicability", "PersonalInfo/SecondaryAdd", True),
        ("aadhaar_applicable", "Aadhaar declaration applicability", None, False),
        ("representative_filing", "Representative filing applicability", "FilingStatus/AsseseeRepFlg", True),
        ("seventh_proviso_139", "Section 139 seventh proviso applicability", "FilingStatus/SeventhProvisio139", True),
        ("section_89_relief", "Section 89 relief applicability", None, True),
    ):
        value = d.get(key)
        mapping.declared(key, label, value, path, official=None if value is None else "Y" if value else "N")
        if referral and value is True:
            mapping.find("unsupported_" + key, "BLOCKING", f"{label} requires CA referral in this prototype.", key)
    if d.get("last_name") and d.get("representative_filing") is False:
        name = " ".join(d[key] for key in ("first_name", "middle_name", "last_name") if d.get(key))
        mapping.field("self_verification_name", "Self verification name", name, "DECLARED",
                      "Verification/Declaration/AssesseeVerName", sources=("return_declarations",))
        mapping.field("self_verification_pan", "Self verification PAN", pan, "DECLARED",
                      "Verification/Declaration/AssesseeVerPAN", sources=("return_declarations",))
        mapping.field("verification_capacity", "Verification capacity", "SELF", "DECLARED", "Verification/Capacity",
                      sources=("return_declarations",), official="S")


def filing_fields(mapping: Mapping, return_details: dict, declarations: dict, regime: str):
    filing, due = declarations["filing_date"], declarations["filing_due_date"]
    mapping.field("filing_due_date", "Ordinary filing deadline", due, "DECLARED", "FilingStatus/ItrFilingDueDate",
                  sources=("tax_declarations",))
    mapping.field("calculation_filing_date", "Filing date used for computation", filing, "DECLARED",
                  sources=("tax_declarations",))
    mapping.field("filing_section", "Return section", "139(1)" if filing <= due else "139(4)", "COMPUTED",
                  "FilingStatus/ReturnFileSec", sources=("tax_declarations",), official=11 if filing <= due else 12)
    path = "FilingStatus/OptOutNewTaxRegime" if mapping.form == "ITR-1" else None
    mapping.field("regime", "Confirmed tax regime", regime, "DECLARED", path,
                  sources=("tax_declarations",), official="Y" if regime == "OLD" else "N")
    election = declarations.get("business_election")
    if not election or mapping.form != "ITR-4":
        return
    mapping.field("taxpayer_status", "Verified taxpayer type", declarations.get("taxpayer_type"), "DECLARED",
                  "PersonalInfo/Status", sources=("tax_declarations",), official="I")
    prior, action = election["prior_state"], election["action"]
    mapping.field("business_regime_history", "Business regime history", prior, "DECLARED",
                  "FilingStatus/Form10IEAEarlierAYOldRegime", sources=("tax_declarations",),
                  official="N" if prior == "DEFAULT_NEW" else "Y")
    mapping.field("business_regime_action", "Current business election", action, "DECLARED", sources=("tax_declarations",))
    if prior != "DEFAULT_NEW":
        for key, label, path in (
            ("form_10iea_old_ack", "Earlier old regime acknowledgement", "Form10IEAEarlierAYAckOldRegime"),
            ("form_10iea_old_ay", "Earlier old regime assessment year", "Form10IEAAssYear"),
        ):
            value = return_details.get(key)
            mapping.declared(key, label, value, "FilingStatus/" + path,
                             official=int(value) if value and key.endswith("_ack") else value)
    if prior == "WITHDRAWN_TO_NEW":
        mapping.declared("form_10iea_withdrawal_ay", "Earlier re-entry assessment year",
                         return_details.get("form_10iea_withdrawal_ay"), "FilingStatus/AssYrF10IEANewTaxReg")
        ack = return_details.get("form_10iea_withdrawal_ack")
        mapping.declared("form_10iea_withdrawal_ack", "Earlier re-entry acknowledgement", ack,
                         "FilingStatus/Form10IEAEarlierAYAckNewRegime", official=int(ack) if ack else None)
    if action != "NONE":
        suffix = "OldTax" if action == "OPT_OUT_OF_NEW" else "NewTax"
        filing_flag = "F10IEACurrAYOldRegime" if action == "OPT_OUT_OF_NEW" else "F10IEACurrAYNewRegime"
        mapping.field("form_10iea_date", "Current Form 10-IEA date", election["filed_on"], "DECLARED",
                      "FilingStatus/F10IEADateCurrAY" + suffix, sources=("tax_declarations",))
        mapping.field("form_10iea_applicable", "Current Form 10-IEA declared", True, "DECLARED",
                      "FilingStatus/" + filing_flag, sources=("tax_declarations",), official="Y")
        ack = return_details.get("form_10iea_current_ack")
        mapping.declared("form_10iea_current_ack", "Current Form 10-IEA acknowledgement", ack,
                         "FilingStatus/F10IEAAckNoCurrAY" + suffix, official=int(ack) if ack else None)


def income_fields(mapping: Mapping, d: dict, tax_declarations: dict, income: dict):
    tf = mapping.income + "/"
    salary_exists, interest_exists = tax_declarations["salary"], tax_declarations["interest"]
    salary = D(income["gross_salary_pension"])
    interest = D(income["ordinary_bank_interest"])
    deduction = D(income["standard_deduction_16ia"])
    mapping.computed("gross_salary", "Gross salary and employment pension", salary, tf + "GrossSalary",
                     sources=("salary_income",), applies=salary_exists)
    mapping.computed("net_salary", "Net salary before Section 16", salary, tf + "NetSalary",
                     sources=("salary_income",), applies=salary_exists)
    mapping.computed("salary_taxable", "Income chargeable as salary", salary - deduction, tf + "IncomeFromSal",
                     sources=("salary_income",), applies=salary_exists)
    mapping.computed("salary_standard_deduction", "Section 16 standard deduction", deduction,
                     [tf + "DeductionUs16", tf + "DeductionUs16ia"], sources=("salary_income",), applies=salary_exists)
    if salary_exists:
        parts = d.get("salary_parts") or {}
        for key, label, path in (("salary", "Section 17(1) salary", "Salary"), ("perquisites", "Section 17(2) perquisites",
                                 "PerquisitesValue"), ("profit_in_lieu", "Section 17(3) profits in lieu", "ProfitsInSalary")):
            mapping.declared("salary_" + key, label, parts.get(key), tf + path, money=True)
        if parts and sum(D(value) for value in parts.values()) != salary:
            mapping.find("salary_split_mismatch", "BLOCKING", "Declared salary components must match verified gross salary.",
                         "gross_salary")
    mapping.computed("bank_interest", "Ordinary bank interest", interest, tf + "IncomeOthSrc",
                     sources=("bank_interest",), applies=interest_exists)
    if interest_exists:
        parts = d.get("interest_parts") or {}
        for index, (key, code) in enumerate((("savings", "SAV"), ("deposits", "IFD"))):
            base = tf + f"OthersInc/OthersIncDtlsOthSrc/{index}/"
            mapping.declared("interest_" + key, f"Bank {key} interest", parts.get(key), base + "OthSrcOthAmount", money=True)
            if parts:
                mapping.field("interest_" + key + "_kind", "Interest nature code", code, "DECLARED",
                              base + "OthSrcNatureDesc", sources=("return_declarations",))
        if parts and sum(D(amount) for amount in parts.values()) != interest:
            mapping.find("interest_split_mismatch", "BLOCKING", "Declared bank interest components must match verified interest.",
                         "bank_interest")
        tta = next((item for item in income["deductions"] if item["section"] == "80TTA"), None)
        if parts and tta and D(tta["allowed"]) > D(parts["savings"]):
            mapping.find("interest_deduction_mismatch", "BLOCKING", "Section 80TTA exceeds declared savings interest. Review the tax inputs.",
                         "bank_interest")
    mapping.computed("gross_total_income", "Gross total income", income["gross_total_income"],
                     [tf + "GrossTotIncome", tf + "GrossTotIncomeIncLTCG112A"],
                     sources=("salary_income", "bank_interest", "presumptive_receipts"))
    for claim in income["deductions"]:
        section = claim["section"]
        anchor = "Section" + section
        source = "deduction_" + section
        mapping.references[source] = claim["sources"]
        mapping.field("claimed_" + section.lower(), "Claimed " + section, claim["claimed"], "DECLARED",
                      tf + "UsrDeductUndChapVIA/" + anchor, sources=(source,), money=True)
        mapping.computed("allowed_" + section.lower(), "Allowed " + section, claim["allowed"],
                         tf + "DeductUndChapVIA/" + anchor, sources=(source,))
    deduction_groups = tuple("deduction_" + item["section"] for item in income["deductions"])
    mapping.computed("deductions_claimed", "Total deductions claimed",
                     sum((D(item["claimed"]) for item in income["deductions"]), ZERO),
                     tf + "UsrDeductUndChapVIA/TotalChapVIADeductions", sources=deduction_groups)
    mapping.computed("deductions_allowed", "Total deductions allowed", income["deductions_total"],
                     tf + "DeductUndChapVIA/TotalChapVIADeductions", sources=deduction_groups)
    mapping.computed("taxable_income", "Rounded taxable income", income["total_taxable_income"], tf + "TotalIncome",
                     sources=("salary_income", "bank_interest", "presumptive_receipts", *deduction_groups))
    schedule_deduction_80c(mapping, d, income["deductions"])


def schedule_deduction_80c(mapping: Mapping, details: dict, deductions: list[dict]):
    instruments = details.get("section_80c_instruments", [])
    claim = next((item for item in deductions if item["section"] == "80C" and D(item["allowed"]) > 0), None)
    if claim is None:
        if instruments:
            mapping.find("unexpected_80c_schedule", "BLOCKING", "Remove or reconcile Section 80C details without an allowed claim.",
                         "claimed_80c", "CHAPTER_VIA")
        return
    covered = {(ref["document_id"], ref["revision"]) for ref in claim["sources"]}
    source_group = "return_80c_instruments"
    mapping.references[source_group] = [item["source"] for item in instruments]
    key = "section_80c_schedule"
    mapping.field(key, "Section 80C investment evidence", instruments or None, "DECLARED",
                  sources=("deduction_80C", source_group))
    if sum((D(row["amount"]) for row in instruments), ZERO) != D(claim["claimed"]):
        mapping.find("section_80c_schedule_total", "BLOCKING",
                     "Confirm the Section 80C instrument identifiers and amounts for the approved claim.",
                     key, "CHAPTER_VIA")
    if any((item["source"]["document_id"], item["source"]["revision"]) not in covered for item in instruments):
        mapping.find("section_80c_source_mismatch", "BLOCKING",
                     "Use an evidence revision from the approved Section 80C claim.", key, "CHAPTER_VIA")
    for index, row in enumerate(instruments):
        path = f"Schedule80C/Schedule80CDtls/{index}/"
        mapping.schedule_value(key, path + "IdentificationNo", row["identification_number"])
        mapping.schedule_value(key, path + "Amount", row["amount"], money=True)
    if instruments:
        mapping.schedule_value(key, "Schedule80C/TotalAmt", sum((D(row["amount"]) for row in instruments), ZERO), money=True)


def business_fields(mapping: Mapping, details: dict, declarations: dict, result: dict):
    presumptive = result.get("presumptive")
    if not presumptive:
        return
    business = details.get("business") or {}
    scheme = presumptive["scheme"]
    ad = scheme == "44AD"
    base = "ScheduleBP/PersumptiveInc" + scheme + "/"
    activity = "ScheduleBP/NatOfBus" + scheme + "/0/"
    mapping.declared("business_code", "Business or profession code", business.get("activity_code"),
                     activity + ("CodeAD" if ad else "CodeADA"))
    mapping.declared("business_name", "Trade name", business.get("trade_name"), activity + "NameOfBusiness")
    mapping.declared("business_activity", "Activity description", business.get("activity_name"), activity + "Description")
    for key, label, path in (("creditors", "Sundry creditors", "SundryCreditors"),
                             ("inventory", "Inventories", "Inventories"), ("debtors", "Sundry debtors", "SundryDebtors"),
                             ("cash_in_hand", "Cash in hand", "CashInHand")):
        mapping.declared("business_" + key, label, business.get(key), "ScheduleBP/FinanclPartclrOfBusiness/" + path, money=True)
    receipts = D(presumptive["verified_receipts"])
    declared_profit = D(presumptive["declared_presumptive_income"])
    mapping.computed("business_receipts", "Verified annual receipts", receipts, base + ("GrsTotalTrnOver" if ad else "GrsReceipt"),
                     sources=("presumptive_receipts",))
    mapping.computed("presumptive_income", "Declared presumptive income", declared_profit,
                     [base + "TotPersumptiveInc" + scheme, mapping.income + "/IncomeFromBusinessProf"],
                     sources=("presumptive_receipts", "tax_declarations"))
    cash = D(presumptive["cash_or_deemed_cash_during_fy"])
    paid = declarations["presumptive"]["receipt_buckets"]
    cutoff = declarations["filing_due_date"]
    qualifying = (D(presumptive["qualifying_6_percent_base"]) if ad else sum((D(row["amount"]) for row in paid
        if row["mode"] in QUALIFYING and row["received_on"] and FY_START.isoformat() <= row["received_on"] < cutoff), ZERO))
    later_cash = any(row["mode"] in CASH and row["received_on"] > FY_END.isoformat()
                     and D(row["amount"]) for row in paid)
    if later_cash:
        mapping.find("post_year_cash", "REVIEW", "Review post-year cash classification before relying on these return fields.",
                     "business_receipts")
    mapping.computed("business_fy_cash", "Cash or deemed cash received in the financial year", cash,
                     None if later_cash else base + ("GrsTotalTrnOverInCash" if ad else "GrsTotalTrnOverInCash44ADA"),
                     sources=("presumptive_receipts",))
    mapping.computed("business_qualifying_receipts", "Qualifying receipts by the declared cutoff", qualifying,
                     base + ("GrsTrnOverBank" if ad else "GrsTrnOverBank44ADA"), sources=("presumptive_receipts",))
    mapping.computed("business_remaining_receipts", "Remaining receipts outside the two classified amounts",
                     receipts - cash - qualifying,
                     None if later_cash else base + ("GrsTrnOverAnyOthMode" if ad else "GrsTrnOverAnyOthMode44ADA"),
                     sources=("presumptive_receipts",))
    if declared_profit > receipts:
        mapping.find("presumptive_profit_over_receipts", "BLOCKING", "The return validation rejects declared profit above receipts.",
                     "presumptive_income", "ITR4_VALIDATION")
    if ad:
        six, eight = business.get("profit_at_6_percent"), business.get("profit_at_8_percent")
        for key, label, value, path in (
            ("business_profit_6", "Profit allocated to qualifying receipts", six, "PersumptiveInc44AD6Per"),
            ("business_profit_8", "Profit allocated to the remaining receipts", eight, "PersumptiveInc44AD8Per"),
        ):
            mapping.declared(key, label, value, base + path, money=True)
        if six is not None and eight is not None:
            if (D(six) + D(eight) != declared_profit or D(six) < qualifying * D(".06")
                    or D(eight) < (receipts - qualifying) * D(".08")):
                mapping.find("presumptive_split_mismatch", "BLOCKING",
                             "Allocated profit must meet both statutory floors and sum to the approved profit.",
                             "presumptive_income", "ITR4_VALIDATION")


def settlement_fields(mapping: Mapping, result: dict, d: dict, tax_declarations: dict):
    tax, settlement = result["tax"], result["settlement"]
    prefix = mapping.tax + "/"
    groups = ("salary_income", "bank_interest", "presumptive_receipts", "tax_declarations")
    post_rebate = D(tax["tax_before_rebate"]) - D(tax["rebate_87a"]) - D(tax["rebate_marginal_relief_87a"])
    for key, label, value, path in (
        ("slab_tax", "Slab tax before relief", tax["tax_before_rebate"], "TotalTaxPayable"),
        ("section_87a_rebate", "Section 87A rebate", tax["rebate_87a"], None),
        ("section_87a_marginal_relief", "Section 87A marginal relief", tax["rebate_marginal_relief_87a"], None),
        ("section_87a_combined", "Combined Section 87A reduction", D(tax["rebate_87a"]) + D(tax["rebate_marginal_relief_87a"]), "Rebate87A"),
        ("tax_after_rebate", "Tax after rebate", post_rebate, "TaxPayableOnRebate"),
        ("surcharge", "Surcharge", tax["surcharge"], None),
        ("cess", "Health and education cess", tax["health_and_education_cess"], "EducationCess"),
        ("gross_tax_liability", "Tax and cess before credits and interest", tax["tax_before_credits_and_interest"], "GrossTaxLiability"),
    ):
        mapping.computed(key, label, value, prefix + path if path else None, sources=groups)
    if d.get("section_89_relief") is False:
        mapping.computed("section_89_amount", "Section 89 relief", ZERO, prefix + "Section89", sources=("return_declarations",))
        mapping.computed("net_tax_liability", "Tax after statutory relief", tax["tax_before_credits_and_interest"],
                         prefix + "NetTaxLiability", sources=groups)
    for key, field in CREDIT_FIELDS.items():
        amount = settlement["credits"][key]
        if tax_declarations.get("credit_status", {}).get(key) == "NONE":
            mapping.field("credit_" + key, field + " credit", amount, "DECLARED", "TaxPaid/TaxesPaid/" + field,
                          sources=("tax_declarations", key), money=True)
        else:
            mapping.computed("credit_" + key, field + " credit", amount, "TaxPaid/TaxesPaid/" + field, sources=(key,))
    interest_fields = (("interest_234a", "IntrstPayUs234A"), ("interest_234b", "IntrstPayUs234B"),
                       ("interest_234c", "IntrstPayUs234C"), ("fee_234f", "LateFilingFee234F"))
    for key, path in interest_fields:
        mapping.computed(key, key.replace("_", " ").title(), settlement[key], prefix + "IntrstPay/" + path,
                         sources=(*CREDIT_NAMES, "tax_declarations"))
    total_interest = sum((D(settlement[key]) for key, _ in interest_fields), ZERO)
    if mapping.form == "ITR-1":
        mapping.computed("total_interest_fees", "Total interest and fee", total_interest, prefix + "TotalIntrstPay",
                         sources=(*CREDIT_NAMES, "tax_declarations"))
    mapping.computed("tax_plus_interest_fees", "Tax including interest and fee",
                     D(tax["tax_before_credits_and_interest"]) + total_interest, prefix + "TotTaxPlusIntrstPay",
                     sources=(*groups, *CREDIT_NAMES))
    mapping.computed("total_tax_credits", "Total tax credits and payments",
                     sum((D(settlement["credits"][key]) for key in CREDIT_NAMES), ZERO), "TaxPaid/TaxesPaid/TotalTaxesPaid",
                     sources=CREDIT_NAMES)
    mapping.computed("tax_payable", "Rounded balance payable", settlement["tax_payable"], "TaxPaid/BalTaxPayable",
                     sources=(*groups, *CREDIT_NAMES))
    mapping.computed("refund", "Rounded refund", settlement["refund"], "Refund/RefundDue",
                     sources=(*groups, *CREDIT_NAMES))
    accounts = d.get("bank_accounts")
    mapping.declared("bank_accounts", "Domestic bank account declaration", accounts)
    if accounts is not None:
        nominations = sum(item["use_for_refund"] for item in accounts)
        if nominations > 1 or D(settlement["refund"]) > 0 and nominations != 1:
            mapping.find("refund_account_required", "BLOCKING", "Confirm one eligible bank account for the refund.",
                         "bank_accounts")
        for i, account in enumerate(accounts):
            prefix = f"Refund/BankAccountDtls/AddtnlBankDetails/{i}/"
            for key, path in (("ifsc", "IFSCCode"), ("bank_name", "BankName"), ("account_number", "BankAccountNo"),
                              ("account_type", "AccountType"), ("use_for_refund", "UseForRefund")):
                value = account[key]
                mapping.projection[mapping.prefix + prefix + path] = {"field": "bank_accounts",
                    "value": ("true" if value else "false") if key == "use_for_refund" else value}


def schedule_credits(mapping: Mapping, d: dict, result: dict, groups: list[dict]) -> list[dict]:
    declared = {row["group_id"]: row for row in d.get("credits", [])}
    credit_rows = []
    indices, sums = {}, {}
    expected_groups = {entry["id"] for entry in groups}
    if declared.keys() - expected_groups:
        mapping.find("stale_credit_details", "BLOCKING", "Update credit declarations to the current reconciled events.")
    for entry in groups:
        kind, group_id = entry["category"], entry["id"]
        detail = declared.get(group_id) or {}
        schedule = detail.get("schedule")
        field = "credit_" + kind
        paths_start = len(mapping.fields[field]["official_paths"])
        valid_schedules = {"tds": {"SALARY_TDS", "OTHER_TDS"}, "tcs": {"TCS"},
                           "advance_tax": {"PAYMENT"}, "self_assessment_tax": {"PAYMENT"}}
        if D(entry["amount"]) != 0:
            if kind == "tds":
                expected = ({"name", "income_offered"} if schedule == "SALARY_TDS" else
                            {"name", "income_offered", "tds_section", "income_head"})
                if schedule == "OTHER_TDS" and mapping.form == "ITR-1":
                    expected.add("withholding_base")
            else:
                expected = {"name"} if kind == "tcs" else {"bsr_code", "challan_serial"}
            if schedule not in valid_schedules[kind] or any(detail.get(key) is None for key in expected):
                message = f"Complete and confirm the statutory schedule details for the verified {kind.replace('_', ' ')} event."
                key = "credit_event_" + group_id.replace("-", "")
                mapping.find(key, "BLOCKING", message, field, "CREDIT")
            elif (schedule == "SALARY_TDS" and D(result["income"]["gross_salary_pension"]) <= ZERO
                  or schedule == "OTHER_TDS" and ((detail["income_head"] == "BUSINESS" and mapping.form == "ITR-1")
                                                   or detail["income_head"] == "SALARY")):
                mapping.find("credit_head_" + group_id.replace("-", ""), "BLOCKING",
                             "The credit income head conflicts with the supported return and income sources.", field)
            else:
                index = indices.get(schedule, 0)
                project_credit(mapping, field, entry, detail, index)
                indices[schedule] = index + 1
                sums[schedule] = sums.get(schedule, ZERO) + D(entry["amount"])
        credit_rows.append(entry | {"disclosure": detail or None, "provenance": mapping.versions,
                                    "official_paths": mapping.fields[field]["official_paths"][paths_start:]})
    for kind, value in result["settlement"]["credits"].items():
        if sum((D(row["amount"]) for row in groups if row["category"] == kind), ZERO) != D(value):
            mapping.find("credit_total_" + kind, "BLOCKING", "The reconciled credit schedule differs from the approved computation.",
                         "credit_" + kind, "CREDIT")
    payment_path = "TaxPayments" if mapping.form == "ITR-1" else "ScheduleIT"
    for schedule, field, path in (
        ("SALARY_TDS", "credit_tds", "TDSonSalaries/TotalTDSonSalaries"),
        ("OTHER_TDS", "credit_tds", "TDSonOthThanSals/TotalTDSonOthThanSals"),
        ("TCS", "credit_tcs", "ScheduleTCS/TotalSchTCS"),
        ("PAYMENT", "credit_advance_tax", payment_path + "/TotalTaxPayments"),
    ):
        if schedule in sums:
            mapping.schedule_value(field, path, sums[schedule], money=True)
    return credit_rows


def project_credit(mapping: Mapping, field: str, entry: dict, detail: dict, index: int):
    schedule, identity = detail["schedule"], entry["identity"]
    amount = entry["amount"]
    party = "EmployerOrDeductorOrCollectDetl/"
    if schedule == "SALARY_TDS":
        base = f"TDSonSalaries/TDSonSalary/{index}/"
        values = [(party + "TAN", identity["reporting_entity"], False),
                  (party + "EmployerOrDeductorOrCollecterName", detail["name"], False),
                  ("IncChrgSal", detail["income_offered"], True), ("TotalTDSSal", amount, True)]
    elif schedule == "OTHER_TDS" and mapping.form == "ITR-1":
        base = f"TDSonOthThanSals/TDSonOthThanSal/{index}/"
        values = [(party + "TAN", identity["reporting_entity"], False),
                  (party + "EmployerOrDeductorOrCollecterName", detail["name"], False),
                  ("TDSSection", detail["tds_section"], False), ("DeductedYr", str(FY_START.year), False),
                  ("AmtForTaxDeduct", detail["withholding_base"], True),
                  ("TotTDSOnAmtPaid", amount, True), ("ClaimOutOfTotTDSOnAmtPaid", amount, True)]
    elif schedule == "OTHER_TDS":
        base = f"TDSonOthThanSals/TDSonOthThanSalDtls/{index}/"
        values = [("TANOfDeductor", identity["reporting_entity"], False), ("TDSSection", detail["tds_section"], False),
                  ("HeadOfIncome", "BP" if detail["income_head"] == "BUSINESS" else "OS", False),
                  ("GrossAmount", detail["income_offered"], True), ("TDSClaimed", amount, True)]
    elif schedule == "TCS":
        base = f"ScheduleTCS/TCS/{index}/"
        values = [(party + "TAN", identity["reporting_entity"], False),
                  (party + "EmployerOrDeductorOrCollecterName", detail["name"], False),
                  ("TotalTCS", amount, True), ("AmtTCSClaimedThisYear", amount, True)]
        if mapping.form == "ITR-1":
            values.append(("CollectedYr", str(FY_START.year), False))
    else:
        payment_key = "TaxPayments" if mapping.form == "ITR-1" else "ScheduleIT"
        base = f"{payment_key}/TaxPayment/{index}/"
        values = [("BSRCode", detail["bsr_code"], False), ("DateDep", identity["payment_date"], False),
                  ("SrlNoOfChaln", int(detail["challan_serial"]), False), ("Amt", amount, True)]
    for suffix, value, monetary in values:
        mapping.schedule_value(field, base + suffix, value, money=monetary)


def compose_draft(**inputs) -> dict:
    return compose(**inputs)[0]


def compose(*, computation: dict, versions: dict, declaration: dict | None,
            expected_pan: str | None, groups: list[dict], stale_sources: list[str]) -> tuple[dict, dict]:
    """Return the internal draft record and its unredacted official field projection."""
    form, approved = computation["target_form"], computation["result"]
    declarations = computation["declarations"]["declarations"]
    d = declaration["details"] if declaration else {}
    evidence = {key: total["provenance"] for key, total in computation["financial_totals"].items()}
    evidence["tax_declarations"] = tax_source_refs(computation["declarations"])
    evidence["return_declarations"] = declaration.get("sources", []) if declaration else []
    evidence["presumptive_receipts"] = approved["presumptive"]["sources"] if approved.get("presumptive") else []
    builder = Mapping(form, versions, evidence)
    if not declaration:
        builder.find("return_declaration_missing", "BLOCKING", "Record the CA's return declarations.")
    elif not evidence["return_declarations"]:
        builder.find("declaration_basis_review", "REVIEW", "Confirm the recorded taxpayer declaration basis before approval.")
    if stale_sources:
        builder.find("evidence_revision_changed", "BLOCKING", "One or more declaration sources changed. Reconfirm their revisions.")
    identity_fields(builder, d, declarations, expected_pan)
    filing_fields(builder, d, declarations, approved["regime"])
    income_fields(builder, d, declarations, approved["income"])
    business_fields(builder, d, declarations, approved)
    settlement_fields(builder, approved, d, declarations)
    credits = schedule_credits(builder, d, approved, groups)
    income, totals = approved["income"], computation["financial_totals"]
    for key, amount in (("salary_income", income["gross_salary_pension"]),
                        ("bank_interest", income["ordinary_bank_interest"])):
        total = totals.get(key, {})
        if total.get("status") == "VERIFIED" and D(total["value"]) != D(amount):
            builder.find("finance_mismatch_" + key, "BLOCKING", "Approved income disagrees with the reconciled financial snapshot.")
    if round10(D(income["gross_total_income"]) - D(income["deductions_total"])) != D(income["total_taxable_income"]):
        builder.find("taxable_income_mismatch", "BLOCKING", "Income and deductions do not reconcile to approved taxable income.")
    schema = builder.finish()
    ids = ("NOTIFIED_FORMS", form.replace("-", "") + "_SCHEMA", form.replace("-", "") + "_VALIDATION",
           form.replace("-", "") + "_INSTRUCTIONS")
    official = [{**return_sources()[key], "assessment_year": AY} for key in ids]
    return {"assessment_year": computation["assessment_year"], "form": form, "mapping_version": MAPPING_VERSION,
            "versions": versions, "fields": builder.fields, "evidence_groups": evidence, "declaration": declaration,
            "computation": approved, "eligibility": computation["eligibility"], "credit_schedule": credits,
            "validation": {"findings": list(builder.findings.values()), "schema": schema},
            "statutory_sources": official + computation.get("statutory_sources", [])}, builder.projection
