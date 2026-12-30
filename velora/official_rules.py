"""Cross-field checks on a complete official AY 2026-27 ITR-1 or ITR-4 document.

These implement a named subset of the CBDT e-Filing validation rules (v1.0, 15 May 2026) for the
supported scope. A rule that is not listed here is not evaluated. Passing this subset is
necessary for export, but it does not show acceptance by the official utility or portal.
"""

from decimal import Decimal

from .official_rounding import excel_round, section_288b

D = Decimal
ZERO = D(0)
FY_START, FY_END = "2025-04-01", "2026-03-31"
RULESET = "ay2026-27-official-rules-v1"


class Checker:
    def __init__(self, document: dict):
        self.form = "ITR1" if "ITR1" in document.get("ITR", {}) else "ITR4"
        self.root = document["ITR"][self.form]
        self.income = "ITR1_IncomeDeductions" if self.form == "ITR1" else "IncomeDeductions"
        self.tax = "ITR1_TaxComputation" if self.form == "ITR1" else "TaxComputation"
        self.results = []

    def get(self, path: str, default=None):
        node = self.root
        for key in path.split("/"):
            if isinstance(node, list):
                node = node[int(key)] if key.isdecimal() and int(key) < len(node) else None
            elif isinstance(node, dict):
                node = node.get(key)
            else:
                node = None
            if node is None:
                return default
        return node

    def num(self, path: str) -> Decimal:
        return D(self.get(path, 0))

    def rule(self, rule_id: str, passed: bool, description: str):
        self.results.append({"rule": rule_id, "status": "PASS" if passed else "FAIL", "description": description})

    def label(self, itr1: str, itr4: str) -> str:
        return itr1 if self.form == "ITR1" else itr4

    def income_rules(self):
        i = self.income + "/"
        if self.get(i + "Salary") is not None:
            self.rule(self.label("ITR1-59", "ITR4-SALARY"),
                      self.num(i + "GrossSalary") == self.num(i + "Salary") + self.num(i + "PerquisitesValue")
                      + self.num(i + "ProfitsInSalary"), "Gross salary equals the Section 17 components")
        self.rule(self.label("ITR1-62", "ITR4-SALARY-HEAD"),
                  self.num(i + "IncomeFromSal") == max(ZERO, self.num(i + "NetSalary") - self.num(i + "DeductionUs16")),
                  "Income from salary equals net salary less Section 16 deductions")
        heads = self.num(i + "IncomeFromSal") + self.num(i + "IncomeOthSrc") + self.num(i + "TotalIncomeOfHP")
        if self.form == "ITR4":
            heads += self.num(i + "IncomeFromBusinessProf") + self.num(i + "TotalIncomeChargeableUnHP")
        self.rule(self.label("ITR1-22", "ITR4-GTI"), self.num(i + "GrossTotIncome") == heads,
                  "Gross total income equals the supported heads of income")
        for block in ("UsrDeductUndChapVIA", "DeductUndChapVIA"):
            sections = self.get(i + block, {})
            total = sum((D(value) for key, value in sections.items() if key != "TotalChapVIADeductions"), ZERO)
            self.rule(self.label("ITR1-VIA-TOTAL", "ITR4-VIA-TOTAL"),
                      D(sections.get("TotalChapVIADeductions", 0)) == total,
                      f"{block} total equals the sum of its sections")
        senior = (self.get("PersonalInfo/DOB") or "9999") <= "1966-04-01"
        self.rule(self.label("ITR1-13", "ITR4-80TTA-AGE"), senior is False or self.num(i + "DeductUndChapVIA/Section80TTA") == 0,
                  "Section 80TTA is not allowed to a senior citizen")
        self.rule(self.label("ITR1-15", "ITR4-80TTB-AGE"), senior or self.num(i + "DeductUndChapVIA/Section80TTB") == 0,
                  "Section 80TTB is allowed only to a senior citizen")
        allowed = self.num(i + "DeductUndChapVIA/TotalChapVIADeductions")
        gti = self.num(i + "GrossTotIncome")
        self.rule(self.label("ITR1-24", "ITR4-TOTAL-INCOME"),
                  self.num(i + "TotalIncome") == section_288b(max(ZERO, gti - allowed)),
                  "Total income equals gross total income less deductions, rounded under Section 288A")
        new_regime = (self.get("FilingStatus/OptOutNewTaxRegime") == "N" if self.form == "ITR1"
                      else self.get("FilingStatus/F10IEACurrAYOldRegime") != "Y"
                      and self.get("FilingStatus/Form10IEAEarlierAYOldRegime") != "Y")
        if new_regime:
            # Velora supports only Sections 80C, 80TTA and 80TTB, none of which the new regime allows.
            self.rule(self.label("ITR1-146", "ITR4-NEW-REGIME-VIA"), allowed == 0,
                      "No supported Chapter VI-A deduction is allowed under the new regime")

    def tax_rules(self):
        t = self.tax + "/"
        tax, rebate = self.num(t + "TotalTaxPayable"), self.num(t + "Rebate87A")
        after, cess = self.num(t + "TaxPayableOnRebate"), self.num(t + "EducationCess")
        gross, net = self.num(t + "GrossTaxLiability"), self.num(t + "NetTaxLiability")
        self.rule(self.label("ITR1-25", "ITR4-TAX-AFTER-REBATE"), after == max(ZERO, tax - rebate),
                  "Tax after rebate equals tax less the Section 87A rebate")
        self.rule(self.label("ITR1-26", "ITR4-TAX-AND-CESS"), gross == after + cess,
                  "Total tax and cess equals tax after rebate plus cess")
        self.rule("UTILITY-CESS", cess == excel_round(after * D("0.04")),
                  "Cess equals 4% of tax after rebate, rounded as the v1.2 utility rounds it")
        self.rule("NET-TAX", net == gross - self.num(t + "Section89"), "Net tax equals gross tax less Section 89 relief")
        interest = sum((self.num(t + "IntrstPay/" + key) for key in
                        ("IntrstPayUs234A", "IntrstPayUs234B", "IntrstPayUs234C", "LateFilingFee234F", "FeeFurnish234I")),
                       ZERO)
        if self.form == "ITR1":
            self.rule("ITR1-28", self.num(t + "TotalIntrstPay") == interest, "Total interest and fee equals its components")
        self.rule(self.label("ITR1-27", "ITR4-TOTAL-DUE"), self.num(t + "TotTaxPlusIntrstPay") == net + interest,
                  "Total tax, fee and interest equals net tax plus interest and fees")

    def payment_rules(self):
        paid = {key: self.num("TaxPaid/TaxesPaid/" + key) for key in ("AdvanceTax", "TDS", "TCS", "SelfAssessmentTax")}
        total = self.num("TaxPaid/TaxesPaid/TotalTaxesPaid")
        self.rule(self.label("ITR1-104", "ITR4-TAXES-PAID"), total == sum(paid.values(), ZERO),
                  "Total taxes paid equals the sum of credits and payments")
        tds = self.num("TDSonSalaries/TotalTDSonSalaries") + self.num("TDSonOthThanSals/TotalTDSonOthThanSals")
        self.rule(self.label("ITR1-103-TDS", "ITR4-TDS-SCHEDULES"), paid["TDS"] == tds, "TDS equals the TDS schedules")
        self.rule(self.label("ITR1-103-TCS", "ITR4-TCS-SCHEDULE"), paid["TCS"] == self.num("ScheduleTCS/TotalSchTCS"),
                  "TCS equals Schedule TCS")
        rows = self.get(("TaxPayments" if self.form == "ITR1" else "ScheduleIT") + "/TaxPayment", [])
        advance = sum((D(row["Amt"]) for row in rows if FY_START <= row["DateDep"] <= FY_END), ZERO)
        self_assessment = sum((D(row["Amt"]) for row in rows if row["DateDep"] > FY_END), ZERO)
        self.rule(self.label("ITR1-108-111", "ITR4-CHALLANS"),
                  advance == paid["AdvanceTax"] and self_assessment == paid["SelfAssessmentTax"]
                  and all(row["DateDep"] >= FY_START for row in rows),
                  "Advance tax and self-assessment tax equal the dated challans")
        due = self.num(self.tax + "/TotTaxPlusIntrstPay")
        balance, refund = self.num("TaxPaid/BalTaxPayable"), self.num("Refund/RefundDue")
        self.rule(self.label("ITR1-105-106", "ITR4-BALANCE"),
                  balance == excel_round(max(ZERO, due - total), -1) and refund == excel_round(max(ZERO, total - due), -1),
                  "Balance and refund equal the rounded difference as the v1.2 utility computes them")
        self.rule("NOT-BOTH", not (balance and refund), "A return shows either a balance or a refund")
        accounts = self.get("Refund/BankAccountDtls/AddtnlBankDetails", [])
        nominated = sum(1 for row in accounts if row.get("UseForRefund") == "true")
        self.rule("REFUND-ACCOUNT", nominated == 1 if refund else nominated <= 1,
                  "Exactly one bank account is nominated for a refund")

    def business_rules(self):
        if self.form != "ITR4":
            return
        bp = self.get("ScheduleBP", {})
        income = self.num("IncomeDeductions/IncomeFromBusinessProf")
        ad, ada = bp.get("PersumptiveInc44AD"), bp.get("PersumptiveInc44ADA")
        presumptive = ZERO
        if ad:
            bank, cash = D(ad.get("GrsTrnOverBank", 0)), D(ad.get("GrsTotalTrnOverInCash", 0))
            other, total = D(ad.get("GrsTrnOverAnyOthMode", 0)), D(ad.get("GrsTotalTrnOver", 0))
            six, eight = D(ad.get("PersumptiveInc44AD6Per", 0)), D(ad.get("PersumptiveInc44AD8Per", 0))
            profit = D(ad.get("TotPersumptiveInc44AD", 0))
            presumptive += profit
            self.rule("ITR4-239", total == bank + cash + other, "Turnover equals its receipt-mode components")
            self.rule("ITR4-5", six * 100 >= bank * 6, "Profit on qualifying receipts is at least 6%")
            self.rule("ITR4-6", eight * 100 >= (cash + other) * 8, "Profit on other receipts is at least 8%")
            self.rule("ITR4-7", profit == six + eight, "Total 44AD income equals both allocations")
            self.rule("ITR4-8", profit <= total, "44AD income does not exceed turnover")
        if ada:
            bank, cash = D(ada.get("GrsTrnOverBank44ADA", 0)), D(ada.get("GrsTotalTrnOverInCash44ADA", 0))
            other, total = D(ada.get("GrsTrnOverAnyOthMode44ADA", 0)), D(ada.get("GrsReceipt", 0))
            profit = D(ada.get("TotPersumptiveInc44ADA", 0))
            presumptive += profit
            self.rule("ITR4-240", total == bank + cash + other, "Receipts equal their receipt-mode components")
            self.rule("ITR4-13", profit <= total, "44ADA income does not exceed gross receipts")
            self.rule("ITR4-14", profit * 2 >= total, "44ADA income is at least 50% of gross receipts")
        self.rule("ITR4-BP-TOTAL", income == presumptive, "Business income equals the presumptive schedule totals")


def check(document: dict) -> dict:
    checker = Checker(document)
    for step in (checker.income_rules, checker.tax_rules, checker.payment_rules, checker.business_rules):
        step()
    failures = [item for item in checker.results if item["status"] == "FAIL"]
    return {"ruleset": RULESET, "evaluated": len(checker.results), "failures": failures, "results": checker.results,
            "scope": "LISTED_RULES_ONLY"}
