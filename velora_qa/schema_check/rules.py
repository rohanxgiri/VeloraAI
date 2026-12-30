"""Cross-field checks for AY 2026-27 ITR-1 / ITR-4 JSON that the JSON schema cannot express.

Each check is tagged with the CBDT validation rule (v1.0, 15-May-2026) it implements, e.g.
``ITR1-VR24``. Checks that follow from the form layout or the official v1.2 utility formulas
rather than from a numbered rule are tagged ``DERIVED-...`` or ``UTILITY-...``; treat those as
compatibility signals, not as statements of an official rule. A check whose inputs are absent
reports NOT_EVALUATED, never PASS. Nothing here proves acceptance by the e-filing utility.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

MISSING = object()
FY_START, FY_END = "2025-04-01", "2026-03-31"
SENIOR_DOB_CUTOFF = "1966-04-01"  # born on or before: 60 or more during FY 2025-26 (ITR-1 rules 13 and 15)
NEW_REGIME_ALLOWED = {"Section80CCDEmployer", "AnyOthSec80CCH", "TotalChapVIADeductions"}
SUPPORTED_SECTIONS = {
    "ITR1": {"CreationInfo", "Form_ITR1", "PersonalInfo", "FilingStatus", "ITR1_IncomeDeductions", "ITR1_TaxComputation",
             "TaxPaid", "Refund", "Schedule80C", "TDSonSalaries", "TDSonOthThanSals", "ScheduleTCS", "TaxPayments",
             "Verification"},
    "ITR4": {"CreationInfo", "Form_ITR4", "PersonalInfo", "FilingStatus", "IncomeDeductions", "TaxComputation", "TaxPaid",
             "Refund", "Schedule80C", "TDSonSalaries", "TDSonOthThanSals", "ScheduleTCS", "ScheduleIT", "Verification",
             "ScheduleBP"},
}


@dataclass(frozen=True)
class Result:
    rule: str
    status: str  # PASS, FAIL, NOT_EVALUATED, UNSUPPORTED
    message: str

    def as_dict(self) -> dict:
        return {"rule": self.rule, "status": self.status, "message": self.message}


def get(doc, path: str, default=MISSING):
    node = doc
    for key in path.split("/"):
        if isinstance(node, dict) and key in node:
            node = node[key]
        elif isinstance(node, list) and key.isdecimal() and int(key) < len(node):
            node = node[int(key)]
        else:
            return default
    return node


def excel_round(value: Decimal, digits: int = 0) -> Decimal:
    return Decimal(value).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)


class Checker:
    def __init__(self, document: dict):
        itr = document.get("ITR", {})
        self.form = next((key for key in ("ITR1", "ITR4") if key in itr), None)
        self.r = itr.get(self.form, {}) if self.form else {}
        self.income = "ITR1_IncomeDeductions" if self.form == "ITR1" else "IncomeDeductions"
        self.tax = "ITR1_TaxComputation" if self.form == "ITR1" else "TaxComputation"
        self.results: list[Result] = []

    def v(self, path, default=MISSING):
        return get(self.r, path, default)

    def num(self, path, default=MISSING):
        value = self.v(path, default)
        return value if value is MISSING else Decimal(value)

    def add(self, rule, ok, message, *inputs):
        if any(item is MISSING for item in inputs):
            self.results.append(Result(rule, "NOT_EVALUATED", "inputs absent: " + message))
        else:
            self.results.append(Result(rule, "PASS" if ok() else "FAIL", message))

    def equal(self, rule, left_path, right, message, *inputs):
        left = self.num(left_path)
        self.add(rule, lambda: left == right(), message, left, *inputs)

    # ---------------------------------------------------------------------------------------
    def run(self) -> list[Result]:
        if self.form is None:
            return [Result("FORM", "FAIL", "no ITR1 or ITR4 element")]
        self.identity_rules()
        self.salary_rules()
        self.deduction_rules()
        self.tax_rules()
        self.payment_rules()
        if self.form == "ITR4":
            self.business_rules()
        self.unsupported_sections()
        return self.results

    def identity_rules(self):
        f = self.form
        self.add(f"{f}-AY", lambda: self.v(f"Form_{f}/AssessmentYear") == "2026", "AssessmentYear is 2026",
                 self.v(f"Form_{f}/AssessmentYear"))
        due = "2026-07-31" if f == "ITR1" else "2026-08-31"
        rule = "ITR1-DUE" if f == "ITR1" else "ITR4-VR234"
        self.add(rule, lambda: self.v("FilingStatus/ItrFilingDueDate") == due, f"ItrFilingDueDate is {due}",
                 self.v("FilingStatus/ItrFilingDueDate"))
        pan, ver = self.v("PersonalInfo/PAN"), self.v("Verification/Declaration/AssesseeVerPAN")
        self.add("DERIVED-VERIFICATION-PAN", lambda: self.v("Verification/Capacity") != "S" or pan == ver,
                 "self-verification PAN equals the return PAN", pan, ver)
        flag = self.v("FilingStatus/AsseseeRepFlg")
        self.add(f"{f}-VR294" if f == "ITR1" else "DERIVED-REPRESENTATIVE",
                 lambda: flag != "Y" or self.v("FilingStatus/AssesseeRep") is not MISSING,
                 "representative details accompany AsseseeRepFlg=Y", flag)
        gross = self.num(f"{self.income}/GrossSalary", Decimal(0))
        category = self.v("PersonalInfo/EmployerCategory")
        self.add("ITR1-VR210" if f == "ITR1" else "DERIVED-EMPLOYER-CATEGORY",
                 lambda: gross == 0 or category != "NA", "EmployerCategory is not NA when salary is reported", category)
        if f == "ITR1":
            opt_out, section = self.v("FilingStatus/OptOutNewTaxRegime"), self.v("FilingStatus/ReturnFileSec")
            self.add("ITR1-VR151", lambda: opt_out != "Y" or section == 11,
                     "the old regime (OptOutNewTaxRegime=Y) requires a return under Section 139(1)", opt_out, section)

    def salary_rules(self):
        i = self.income + "/"
        if self.num(i + "GrossSalary", Decimal(0)) == 0:
            return
        parts = [self.num(i + k, Decimal(0)) for k in ("Salary", "PerquisitesValue", "ProfitsInSalary")]
        self.equal("ITR1-VR59" if self.form == "ITR1" else "DERIVED-GROSS-SALARY", i + "GrossSalary",
                   lambda: sum(parts), "GrossSalary = 17(1) + 17(2) + 17(3)")
        exempt = self.num(i + "AllwncExemptUs10/TotalAllwncExemptUs10", Decimal(0))
        self.equal("DERIVED-NET-SALARY", i + "NetSalary", lambda: self.num(i + "GrossSalary") - exempt,
                   "NetSalary = GrossSalary - Section 10 exempt allowances")
        ded16 = sum(self.num(i + k, Decimal(0)) for k in ("DeductionUs16ia", "EntertainmentAlw16ii",
                                                         "EntertainmntalwncUs16ii", "ProfessionalTaxUs16iii"))
        self.equal("DERIVED-DEDUCTION-16", i + "DeductionUs16", lambda: ded16, "DeductionUs16 = 16(ia) + 16(ii) + 16(iii)")
        net, d16 = self.num(i + "NetSalary"), self.num(i + "DeductionUs16")
        self.equal("ITR1-VR62" if self.form == "ITR1" else "DERIVED-INCOME-FROM-SALARY", i + "IncomeFromSal",
                   lambda: max(Decimal(0), net - d16), "IncomeFromSal = NetSalary - DeductionUs16", net, d16)
        regime_new = self.regime() == "NEW"
        limit = 75000 if regime_new else 50000
        sd = self.num(i + "DeductionUs16ia")
        self.add("ITR1-VR112/215" if self.form == "ITR1" else "DERIVED-16IA", lambda: sd <= limit,
                 f"standard deduction within INR {limit:,} for the {'new' if regime_new else 'old'} regime", sd,
                 None if self.regime() else MISSING)

    def regime(self):
        if self.form == "ITR1":
            flag = self.v("FilingStatus/OptOutNewTaxRegime")
            return None if flag is MISSING else ("OLD" if flag == "Y" else "NEW")
        old = self.v("FilingStatus/F10IEACurrAYOldRegime")
        earlier = self.v("FilingStatus/Form10IEAEarlierAYOldRegime")
        withdrawn = self.v("FilingStatus/F10IEACurrAYNewRegime")
        if old == "Y" or (earlier == "Y" and withdrawn != "Y"):
            return "OLD"
        return "NEW" if earlier is not MISSING else None

    def deduction_rules(self):
        i = self.income + "/"
        allowed = self.v(i + "DeductUndChapVIA")
        if allowed is MISSING:
            self.results.append(Result("DEDUCTIONS", "NOT_EVALUATED", "DeductUndChapVIA absent"))
            return
        sections = {k: Decimal(v) for k, v in allowed.items() if k != "TotalChapVIADeductions" and isinstance(v, int)}
        total = self.num(i + "DeductUndChapVIA/TotalChapVIADeductions")
        self.add("DERIVED-VIA-TOTAL", lambda: total == sum(sections.values()), "TotalChapVIADeductions = sum of sections", total)
        gti = self.num(i + "GrossTotIncome")
        self.add("ITR1-VR17/18" if self.form == "ITR1" else "DERIVED-VIA-GTI", lambda: total <= max(gti, Decimal(0)),
                 "deductions do not exceed gross total income", total, gti)
        dob = self.v("PersonalInfo/DOB")
        tta, ttb = sections.get("Section80TTA", Decimal(0)), sections.get("Section80TTB", Decimal(0))
        self.add("ITR1-VR13" if self.form == "ITR1" else "DERIVED-80TTA-AGE", lambda: tta == 0 or dob > SENIOR_DOB_CUTOFF,
                 "80TTA is not claimed by a senior citizen", dob)
        self.add("ITR1-VR15" if self.form == "ITR1" else "DERIVED-80TTB-AGE", lambda: ttb == 0 or dob <= SENIOR_DOB_CUTOFF,
                 "80TTB is claimed only by a senior citizen", dob)
        if self.regime() == "NEW":
            barred = {k: v for k, v in sections.items() if k not in NEW_REGIME_ALLOWED and v}
            self.add("ITR1-VR146" if self.form == "ITR1" else "DERIVED-NEW-REGIME-VIA", lambda: not barred,
                     "no Chapter VI-A deduction barred by Section 115BAC" + (f" (found {sorted(barred)})" if barred else ""))
        heads = [self.num(i + k, Decimal(0)) for k in ("IncomeFromSal", "TotalIncomeChargeableUnHP", "IncomeOthSrc")]
        if self.form == "ITR4":
            heads.append(self.num(i + "IncomeFromBusinessProf", Decimal(0)))
        self.equal("DERIVED-GTI", i + "GrossTotIncome", lambda: sum(heads), "GrossTotIncome = sum of heads")
        self.equal("ITR1-VR24" if self.form == "ITR1" else "DERIVED-TOTAL-INCOME", i + "TotalIncome",
                   lambda: excel_round(max(Decimal(0), gti - total), -1),
                   "TotalIncome = GTI - deductions, rounded under Section 288A", gti, total)
        ti = self.num(i + "TotalIncome")
        self.add("ITR1-VR117" if self.form == "ITR1" else "DERIVED-FORM-LIMIT", lambda: ti <= 5_000_000,
                 "total income within INR 50 lakh", ti)

    def tax_rules(self):
        t = self.tax + "/"
        tax, rebate = self.num(t + "TotalTaxPayable"), self.num(t + "Rebate87A")
        on_rebate, cess = self.num(t + "TaxPayableOnRebate"), self.num(t + "EducationCess")
        gross, sec89 = self.num(t + "GrossTaxLiability"), self.num(t + "Section89", Decimal(0))
        ti = self.num(self.income + "/TotalIncome")
        regime = self.regime()
        rule = {"ITR1": ("ITR1-VR25", "ITR1-VR26", "ITR1-VR27"), "ITR4": ("ITR4-VR52-54",) * 3}[self.form]
        self.add(rule[0], lambda: on_rebate == max(Decimal(0), tax - rebate), "TaxPayableOnRebate = tax - 87A", on_rebate, tax, rebate)
        self.add(rule[1], lambda: gross == on_rebate + cess, "GrossTaxLiability = tax after rebate + cess", gross, on_rebate, cess)
        self.add("UTILITY-CESS", lambda: cess == excel_round(on_rebate * Decimal("0.04")),
                 "EducationCess = ROUND(4% of tax after rebate, 0) as the v1.2 utility computes it", cess, on_rebate)
        self.equal("DERIVED-NET-TAX", t + "NetTaxLiability", lambda: gross - sec89, "NetTaxLiability = gross - Section 89", gross)
        pay = self.v(t + "IntrstPay")
        if pay is not MISSING:
            interest = sum(Decimal(pay.get(k, 0)) for k in ("IntrstPayUs234A", "IntrstPayUs234B", "IntrstPayUs234C",
                                                             "LateFilingFee234F", "FeeFurnish234I"))
            if self.form == "ITR1":
                self.equal("DERIVED-TOTAL-INTEREST", t + "TotalIntrstPay", lambda: interest,
                           "TotalIntrstPay = 234A + 234B + 234C + 234F + 234I")
            net = self.num(t + "NetTaxLiability")
            self.equal(rule[2], t + "TotTaxPlusIntrstPay", lambda: net + interest,
                       "TotTaxPlusIntrstPay = net tax + interest and fees", net)
            fee, late = Decimal(pay.get("LateFilingFee234F", 0)), self.v("FilingStatus/ReturnFileSec")
            self.add("DERIVED-234F-SECTION", lambda: fee == 0 or late != 11,
                     "no Section 234F fee on a return under Section 139(1)", late)
            self.add("DERIVED-234F-AMOUNT", lambda: fee in (0, Decimal(1000 if ti <= 500000 else 5000)),
                     "Section 234F fee is 1,000 up to INR 5 lakh total income, otherwise 5,000", ti)
        if regime == "NEW":
            self.add("ITR1-VR191" if self.form == "ITR1" else "ITR4-VR227",
                     lambda: rebate == 0 or ti <= 1_270_590, "no new-regime 87A rebate above INR 12,70,590", rebate, ti)
            self.add("DERIVED-87A-NEW", lambda: rebate == expected_87a_new(ti, tax),
                     "Rebate87A equals the new-regime rebate plus marginal relief", rebate, ti, tax)
        elif regime == "OLD":
            self.add("ITR1-VR192" if self.form == "ITR1" else "ITR4-VR51/229",
                     lambda: rebate == (min(tax, Decimal(12500)) if ti <= 500000 else 0),
                     "old-regime 87A is min(tax, 12,500) up to INR 5 lakh and nil above", rebate, ti, tax)
        if self.form == "ITR4":
            status = self.v("PersonalInfo/Status")
            self.add("ITR4-VR50", lambda: status == "I" or rebate == 0, "no 87A rebate for an HUF or firm", status, rebate)

    def payment_rules(self):
        paid = self.v("TaxPaid/TaxesPaid")
        if paid is MISSING:
            self.results.append(Result("PAYMENTS", "NOT_EVALUATED", "TaxPaid absent"))
            return
        n = {k: Decimal(paid.get(k, 0)) for k in ("AdvanceTax", "TDS", "TCS", "SelfAssessmentTax")}
        total = self.num("TaxPaid/TaxesPaid/TotalTaxesPaid")
        self.add("DERIVED-TOTAL-TAXES-PAID", lambda: total == sum(n.values()), "TotalTaxesPaid = sum of credits", total)
        tds = sum(self.num(path, Decimal(0)) for path in ("TDSonSalaries/TotalTDSonSalaries",
                                                           "TDSonOthThanSals/TotalTDSonOthThanSals",
                                                           "ScheduleTDS3Dtls/TotalTDS3Details"))
        self.add("ITR1-VR103" if self.form == "ITR1" else "DERIVED-TDS-SCHEDULES", lambda: n["TDS"] == tds,
                 "TDS equals the TDS schedules")
        self.add("DERIVED-TCS-SCHEDULE", lambda: n["TCS"] == self.num("ScheduleTCS/TotalSchTCS", Decimal(0)),
                 "TCS equals Schedule TCS")
        key = "TaxPayments" if self.form == "ITR1" else "ScheduleIT"
        rows = self.v(key + "/TaxPayment", [])
        advance = sum(Decimal(r["Amt"]) for r in rows if FY_START <= r.get("DateDep", "") <= FY_END)
        sat = sum(Decimal(r["Amt"]) for r in rows if r.get("DateDep", "") > FY_END)
        early = [r for r in rows if r.get("DateDep", "9") < FY_START]
        self.add("ITR1-VR108-111" if self.form == "ITR1" else "DERIVED-CHALLAN-DATES",
                 lambda: advance == n["AdvanceTax"] and sat == n["SelfAssessmentTax"] and not early,
                 "advance tax = challans dated in FY 2025-26; self-assessment tax = challans dated from 1-Apr-2026")
        due = self.num(self.tax + "/TotTaxPlusIntrstPay")
        bal, refund = self.num("TaxPaid/BalTaxPayable"), self.num("Refund/RefundDue")
        self.add("ITR1-VR105/106" if self.form == "ITR1" else "DERIVED-BALANCE",
                 lambda: bal == excel_round(max(Decimal(0), due - total), -1)
                 and refund == excel_round(max(Decimal(0), total - due), -1),
                 "BalTaxPayable / RefundDue = ROUND(difference, -1) as the v1.2 utility computes them", due, total, bal, refund)
        accounts = self.v("Refund/BankAccountDtls/AddtnlBankDetails", [])
        nominated = sum(1 for row in accounts if row.get("UseForRefund") == "true")
        self.add("DERIVED-REFUND-ACCOUNT", lambda: refund == 0 or nominated == 1,
                 "one bank account is nominated for a refund", refund)

    def business_rules(self):
        bp = "ScheduleBP/"
        ad = self.v(bp + "PersumptiveInc44AD")
        if ad is not MISSING:
            total, bank = Decimal(ad.get("GrsTotalTrnOver", 0)), Decimal(ad.get("GrsTrnOverBank", 0))
            cash, other = Decimal(ad.get("GrsTotalTrnOverInCash", 0)), Decimal(ad.get("GrsTrnOverAnyOthMode", 0))
            six, eight = ad.get("PersumptiveInc44AD6Per", MISSING), ad.get("PersumptiveInc44AD8Per", MISSING)
            income = Decimal(ad.get("TotPersumptiveInc44AD", 0))
            self.add("ITR4-VR239", lambda: total == bank + cash + other, "E1 = E1a + E1b + E1c")
            self.add("ITR4-VR5", lambda: Decimal(six) * 100 >= bank * 6, "E2a is at least 6% of E1a", six)
            self.add("ITR4-VR6", lambda: Decimal(eight) * 100 >= (cash + other) * 8, "E2b is at least 8% of E1b + E1c", eight)
            self.add("ITR4-VR7", lambda: income == Decimal(six) + Decimal(eight), "E2 = E2a + E2b", six, eight)
            self.add("ITR4-VR8", lambda: income <= total, "44AD income does not exceed turnover")
            self.add("ITR4-VR9", lambda: total <= 30_000_000, "turnover within INR 3 crore")
            self.add("ITR4-VR237", lambda: total <= 20_000_000 or cash * 100 <= total * 5,
                     "above INR 2 crore, cash receipts are within 5%")
            self.add("DERIVED-44AD-CODE", lambda: bool(self.v(bp + "NatOfBus44AD", [])), "a 44AD business code is reported")
        ada = self.v(bp + "PersumptiveInc44ADA")
        if ada is not MISSING:
            total, bank = Decimal(ada.get("GrsReceipt", 0)), Decimal(ada.get("GrsTrnOverBank44ADA", 0))
            cash, other = Decimal(ada.get("GrsTotalTrnOverInCash44ADA", 0)), Decimal(ada.get("GrsTrnOverAnyOthMode44ADA", 0))
            income = Decimal(ada.get("TotPersumptiveInc44ADA", 0))
            self.add("ITR4-VR240", lambda: total == bank + cash + other, "E3 = E3a + E3b + E3c")
            self.add("ITR4-VR13", lambda: income <= total, "44ADA income does not exceed gross receipts")
            self.add("ITR4-VR14", lambda: income * 2 >= total, "44ADA income is at least 50% of gross receipts")
            self.add("ITR4-VR238", lambda: total <= 5_000_000 or cash * 100 <= total * 5,
                     "above INR 50 lakh, cash receipts are within 5%")
            status = self.v("PersonalInfo/Status")
            self.add("ITR4-VR212", lambda: status != "H", "no 44ADA for an HUF", status)
        if ad is not MISSING or ada is not MISSING:
            fin = self.v(bp + "FinanclPartclrOfBusiness")
            needed = ("SundryCreditors", "Inventories", "SundryDebtors", "CashInHand")
            self.add("ITR4-VR139", lambda: all(k in fin for k in needed),
                     "financial particulars (creditors, inventories, debtors, cash) are reported", fin)
            parts = sum(Decimal(get(self.r, p, 0)) for p in (bp + "PersumptiveInc44AD/TotPersumptiveInc44AD",
                                                            bp + "PersumptiveInc44ADA/TotPersumptiveInc44ADA",
                                                            bp + "PersumptiveInc44AE/IncChargeableUnderBus"))
            self.equal("DERIVED-BUSINESS-INCOME", self.income + "/IncomeFromBusinessProf", lambda: parts,
                       "IncomeFromBusinessProf = presumptive incomes")
        flag = self.v("FilingStatus/F10IEACurrAYOldRegime")
        if flag == "Y":
            date, ack = self.v("FilingStatus/F10IEADateCurrAYOldTax"), self.v("FilingStatus/F10IEAAckNoCurrAYOldTax")
            self.add("ITR4-VR228/353", lambda: date is not MISSING and ack is not MISSING
                     and "2026-04-01" <= date <= "2026-08-31",
                     "current-year Form 10-IEA date and acknowledgement are reported, dated by the due date")

    def unsupported_sections(self):
        allowed = SUPPORTED_SECTIONS[self.form]
        for name in sorted(set(self.r) - allowed):
            self.results.append(Result("VELORA-SCOPE", "UNSUPPORTED", f"{name} is outside the Velora M4 supported scope"))
        i = self.income + "/"
        for path in ("PropertyDetails", "AllwncExemptUs10", "ExemptIncAgriOthUs10", "DeductionUs57iia"):
            if self.v(i + path) not in (MISSING, 0, [], {}):
                self.results.append(Result("VELORA-SCOPE", "UNSUPPORTED", f"{path} is outside the Velora M4 supported scope"))
        if self.num(self.tax + "/Section89", Decimal(0)) > 0:
            self.results.append(Result("VELORA-SCOPE", "UNSUPPORTED", "Section 89 relief needs CA referral (Form 10E)"))
        if self.v("ScheduleBP/PersumptiveInc44AE") is not MISSING:
            self.results.append(Result("VELORA-SCOPE", "UNSUPPORTED", "Section 44AE is outside the Velora M4 supported scope"))


def expected_87a_new(ti: Decimal, tax: Decimal) -> Decimal:
    if ti <= 1_200_000:
        return min(tax, Decimal(60000))
    return max(Decimal(0), tax - (ti - 1_200_000))


def check_return(document: dict) -> list[Result]:
    return Checker(document).run()


def summary(results: list[Result]) -> dict:
    counts: dict[str, int] = {}
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
    return counts
