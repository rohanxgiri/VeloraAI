"""Complete, synthetic AY 2026-27 return documents used to exercise the schema and rule checks.

Amounts come from hand-worked fixtures (LATE-01 and 44AD-01), expressed as the v1.2 utility
would fill integer fields. Identifiers are synthetic and formatted only to satisfy patterns:
``SW99999999`` is not an assigned software ID and the PAN, TAN, IFSC and BSR values are fictitious.
These documents demonstrate schema conformance only. They have never been accepted by the
e-filing utility or portal and must never be uploaded.
"""

from __future__ import annotations

import copy

ZERO_VIA = ("Section80C", "Section80CCC", "Section80CCDEmployeeOrSE", "Section80CCD1B", "Section80CCDEmployer",
            "Section80D", "Section80DD", "Section80DDB", "Section80E", "Section80EE", "Section80EEA", "Section80EEB",
            "Section80G", "Section80GG", "Section80GGA", "Section80GGC", "Section80U", "Section80TTA", "Section80TTB",
            "AnyOthSec80CCH", "TotalChapVIADeductions")


def _common(form: str, due: str) -> dict:
    return {
        "CreationInfo": {"SWVersionNo": "1.0", "SWCreatedBy": "SW99999999", "JSONCreatedBy": "SW99999999",
                         "JSONCreationDate": "2026-12-30", "IntermediaryCity": "Pune", "Digest": "-"},
        f"Form_{form}": {"FormName": form[:3] + "-" + form[3:], "Description": "Synthetic QA document - not for filing",
                         "AssessmentYear": "2026", "SchemaVer": "Ver1.0", "FormVer": "Ver1.0"},
        "PersonalInfo": {
            "AssesseeName": {"FirstName": "Synthetic", "SurNameOrOrgName": "Taxpayer"},
            "PAN": "ZZZPZ9999Z",
            "Address": {"ResidenceNo": "1 Example House", "LocalityOrArea": "Synthetic Ward",
                        "CityOrTownOrDistrict": "Pune", "StateCode": "19", "CountryCode": "91", "PinCode": 411001,
                        "CountryCodeMobile": 91, "MobileNo": 9999900000, "EmailAddress": "qa@example.invalid"},
            "SecondaryAdd": "N", "DOB": "1990-05-12", "EmployerCategory": "OTH",
        },
        "FilingStatus": {"ReturnFileSec": 11, "SeventhProvisio139": "N", "AsseseeRepFlg": "N", "ItrFilingDueDate": due},
        "TaxPaid": {"TaxesPaid": {"AdvanceTax": 0, "TDS": 0, "TCS": 0, "SelfAssessmentTax": 0, "TotalTaxesPaid": 0},
                    "BalTaxPayable": 0},
        "Refund": {"RefundDue": 0, "BankAccountDtls": {"AddtnlBankDetails": [
            {"IFSCCode": "ZZZZ0DEMO01", "BankName": "Synthetic Test Bank", "BankAccountNo": "SIM001234567",
             "AccountType": "SB", "UseForRefund": "true"}]}},
        "Verification": {"Declaration": {"AssesseeVerName": "Synthetic Taxpayer", "FatherName": "Synthetic Parent",
                                         "AssesseeVerPAN": "ZZZPZ9999Z"}, "Capacity": "S", "Place": "Pune"},
    }


def itr1_late01() -> dict:
    """Fixture LATE-01: salary 13,75,000, new regime, TDS 60,000, filed 31-Dec-2026 (Section 139(4))."""
    r = _common("ITR1", "2026-07-31")
    r["FilingStatus"].update(ReturnFileSec=12, OptOutNewTaxRegime="N")
    zero = dict.fromkeys(ZERO_VIA, 0)
    r["ITR1_IncomeDeductions"] = {
        "GrossSalary": 1375000, "Salary": 1375000, "PerquisitesValue": 0, "ProfitsInSalary": 0, "NetSalary": 1375000,
        "DeductionUs16": 75000, "DeductionUs16ia": 75000, "IncomeFromSal": 1300000, "IncomeOthSrc": 0,
        "GrossTotIncome": 1300000, "GrossTotIncomeIncLTCG112A": 1300000, "UsrDeductUndChapVIA": dict(zero),
        "DeductUndChapVIA": dict(zero), "TotalIncome": 1300000,
    }
    r["ITR1_TaxComputation"] = {
        "TotalTaxPayable": 75000, "Rebate87A": 0, "TaxPayableOnRebate": 75000, "EducationCess": 3000,
        "GrossTaxLiability": 78000, "Section89": 0, "NetTaxLiability": 78000, "TotalIntrstPay": 8429,
        "IntrstPay": {"IntrstPayUs234A": 900, "IntrstPayUs234B": 1620, "IntrstPayUs234C": 909, "LateFilingFee234F": 5000},
        "TotTaxPlusIntrstPay": 86429,
    }
    r["TaxPaid"]["TaxesPaid"].update(TDS=60000, SelfAssessmentTax=26430, TotalTaxesPaid=86430)
    r["TDSonSalaries"] = {"TDSonSalary": [{"EmployerOrDeductorOrCollectDetl": {
        "TAN": "PNEZ99999Z", "EmployerOrDeductorOrCollecterName": "Synthetic Employer"},
        "IncChrgSal": 1300000, "TotalTDSSal": 60000}], "TotalTDSonSalaries": 60000}
    r["TaxPayments"] = {"TaxPayment": [{"BSRCode": "0999999", "DateDep": "2026-12-31", "SrlNoOfChaln": 1,
                                        "Amt": 26430}], "TotalTaxPayments": 26430}
    return {"ITR": {"ITR1": r}}


def itr4_44ad01() -> dict:
    """Fixture 44AD-01: 44AD turnover 2.5 crore (4% cash), income 15,20,000, advance tax 1,01,088."""
    r = _common("ITR4", "2026-08-31")
    r["PersonalInfo"].update(EmployerCategory="NA", Status="I")
    r["FilingStatus"].update(Form10IEAEarlierAYOldRegime="N")
    zero = dict.fromkeys((k for k in ZERO_VIA if k != "Section80GGA"), 0)  # ITR-4 has no 80GGA field
    r["IncomeDeductions"] = {
        "IncomeFromBusinessProf": 1520000, "GrossSalary": 0, "NetSalary": 0, "DeductionUs16": 0, "IncomeFromSal": 0,
        "TotalIncomeChargeableUnHP": 0, "IncomeOthSrc": 0, "GrossTotIncome": 1520000,
        "GrossTotIncomeIncLTCG112A": 1520000, "UsrDeductUndChapVIA": dict(zero), "DeductUndChapVIA": dict(zero),
        "TotalIncome": 1520000,
    }
    r["TaxComputation"] = {
        "TotalTaxPayable": 108000, "Rebate87A": 0, "TaxPayableOnRebate": 108000, "EducationCess": 4320,
        "GrossTaxLiability": 112320, "Section89": 0, "NetTaxLiability": 112320,
        "IntrstPay": {"IntrstPayUs234A": 0, "IntrstPayUs234B": 0, "IntrstPayUs234C": 112, "LateFilingFee234F": 0},
        "TotTaxPlusIntrstPay": 112432,
    }
    r["TaxPaid"]["TaxesPaid"].update(AdvanceTax=101088, TotalTaxesPaid=101088)
    r["TaxPaid"]["BalTaxPayable"] = 11340
    r["ScheduleIT"] = {"TaxPayment": [{"BSRCode": "0999999", "DateDep": "2026-03-15", "SrlNoOfChaln": 2,
                                       "Amt": 101088}], "TotalTaxPayments": 101088}
    r["ScheduleBP"] = {
        "NatOfBus44AD": [{"NameOfBusiness": "Synthetic Traders", "CodeAD": "09021", "Description": "Retail"}],
        "PersumptiveInc44AD": {"GrsTotalTrnOver": 25000000, "GrsTrnOverBank": 24000000, "GrsTotalTrnOverInCash": 1000000,
                               "GrsTrnOverAnyOthMode": 0, "PersumptiveInc44AD6Per": 1440000,
                               "PersumptiveInc44AD8Per": 80000, "TotPersumptiveInc44AD": 1520000},
        "FinanclPartclrOfBusiness": {"SundryCreditors": 0, "Inventories": 0, "SundryDebtors": 0, "CashInHand": 0,
                                     "TotCapLiabilities": 0, "TotalAssets": 0},
    }
    return {"ITR": {"ITR4": r}}


def mutate(document: dict, path: str, value) -> dict:
    """Return a deep copy with ``path`` (slash separated, list indices allowed) set or, for ``...``, removed."""
    doc = copy.deepcopy(document)
    *parents, leaf = path.split("/")
    node = doc
    for key in parents:
        node = node[int(key)] if key.isdecimal() else node[key]
    if value is ...:
        del node[int(leaf) if leaf.isdecimal() else leaf]
    elif leaf.isdecimal():
        node[int(leaf)] = value
    else:
        node[leaf] = value
    return doc
