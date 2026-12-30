# M4 return field mapping: independent reference (AY 2026–27, schema v1.1)

This document maps each Velora value to its official ITR JSON path, based on independent reading of the v1.1 schemas, the v1.0 validation rules and the v1.2 utility formulas. It covers the supported scope only. The last column compares the mapping with Codex's `velora/return_mapping.py` (`ay2026-27-return-v1`) as observed on 30-Dec-2026 by running it on QA fixtures (`tests/test_m4qa_schema.py`).

Path prefixes: `R1 = /ITR/ITR1/` and `R4 = /ITR/ITR4/`. `ID1 = R1 ITR1_IncomeDeductions/` and `ID4 = R4 IncomeDeductions/`. `TC1 = R1 ITR1_TaxComputation/` and `TC4 = R4 TaxComputation/`.

## 1. Integer and rounding policy (proposed)

Every amount field in both schemas is a JSON `integer`. M3 keeps exact paise. Proposed policy:

| Field family | Rule | Basis |
| --- | --- | --- |
| Income and deduction amounts that are inputs (salary components, interest, receipts, VI-A claims) | Must already be whole rupees in evidence. If they carry paise, block with a declaration finding rather than rounding silently. | Form 16, 26AS and bank figures are in rupees. A silent conversion would fabricate a value. |
| `TotalIncome` | Section 288A: discard paise, then round to the nearest ₹10. | Statute, ITR-1 rule 24, utility `ROUND(…, −1)` |
| `TotalTaxPayable` (slab tax) | `ROUND(x, 0)`, half away from zero. **Unverified** because the utility fills this cell by macro. | Utility pattern elsewhere. Q3 in the research document. |
| `Rebate87A` | Recompute from the rounded `TotalTaxPayable` and `TotalIncome` with the utility formula. Rebate and marginal relief are combined. | Utility `AO177` |
| `TaxPayableOnRebate`, `EducationCess`, `GrossTaxLiability` | `ROUND(x, 0)` on the integer cells in sequence | Utility formulas; ITR-1 rules 25 and 26 |
| Interest 234A/B/C and fee 234F | Already whole rupees (Rule 119A base is a multiple of ₹100; fee is fixed) | Statute |
| `BalTaxPayable` / `RefundDue` | `ROUND(difference of the integer cells, −1)` | Utility; ITR-1 rules 105 and 106 |
| 44AD `PersumptiveInc44AD6Per` / `8Per` | Round each floor **up** to the next rupee if it has paise, and require the CA's allocation to be at least that value | Rules 5 and 6 require "≥ 6% / 8%". Rounding down would breach them. |

**D1:** this policy makes `BalTaxPayable`/`RefundDue` follow the utility. The statutory M3 balance can differ by up to ₹10 (fixture `ROUND-PARITY-D1`). The handoff asks for a CA policy decision and requires the internal report to show both figures whenever they differ.

## 2. Identity, filing status and verification

| Velora value | ITR-1 path | ITR-4 path | Notes | Codex |
| --- | --- | --- | --- | --- |
| Surname / first / middle name | `R1 PersonalInfo/AssesseeName/*` | same under `R4` | Surname required (max 75), first and middle names max 25 | Agrees |
| PAN | `PersonalInfo/PAN` | same | `[A-Z]{5}[0-9]{4}[A-Z]`. Must equal the audited intake PAN. | Agrees and blocks a mismatch |
| DOB | `PersonalInfo/DOB` | same | Max 2026-03-31. Must agree with the age category: born on or before 01-04-1966 counts as a senior (rules 13 and 15). | Agrees |
| Employer category | `PersonalInfo/EmployerCategory` | same | `NA` only when there is no salary (rule 210) | Agrees |
| Status | — | `PersonalInfo/Status` | `I` / `H` / `F`. Velora supports only `I`. | Agrees (`I`) |
| Address | `PersonalInfo/Address/*` | same | `PinCode`, `MobileNo` and `CountryCodeMobile` are **integers**. `StateCode` covers 01–37 and 99. | Agrees |
| `SecondaryAdd` | required `Y`/`N` | required | | Agrees |
| Return section | `FilingStatus/ReturnFileSec` | same | 11 when filed by the due date, otherwise 12 (139(4)). Revised returns are out of scope. | Agrees |
| Regime | `FilingStatus/OptOutNewTaxRegime` (`Y` = old) | Form 10-IEA fields below | ITR-1 old regime requires 139(1) (rule 151) | Agrees |
| Form 10-IEA | — | `FilingStatus/Form10IEAEarlierAYOldRegime`, `F10IEACurrAYOldRegime`, `F10IEADateCurrAYOldTax`, `F10IEAAckNoCurrAYOldTax` (15-digit integer), and the withdrawal equivalents | Current-year date must be on or before 31-Aug-2026 (rules 228 and 353–364) | Agrees |
| Due date | `FilingStatus/ItrFilingDueDate` = `2026-07-31` | = `2026-08-31` | Pattern-pinned | Agrees |
| Representative | `FilingStatus/AsseseeRepFlg` (+ `AssesseeRep` if `Y`) | same | Out of scope when `Y` | Agrees (blocks `Y`) |
| Verification | `Verification/Declaration/{AssesseeVerName, FatherName, AssesseeVerPAN}`, `Capacity` `S`, `Place` | same (`Capacity` also allows K and P) | | Agrees |
| Creation metadata | `CreationInfo/*`, `Form_ITR1/*` | `CreationInfo/*`, `Form_ITR4/*` | `SWCreatedBy` needs an ITD-assigned `SW########`. `SchemaVer`/`FormVer` = `Ver1.0`. | **Gap**, by design. The official export gate covers it. |

## 3. Income and deductions

| Velora value (M3 field) | ITR-1 | ITR-4 | Notes | Codex |
| --- | --- | --- | --- | --- |
| Gross salary or pension (`income.gross_salary_pension`) | `ID1 GrossSalary` = `Salary` + `PerquisitesValue` + `ProfitsInSalary` | `ID4 GrossSalary` | Rule 59. Components come from Form 16 or the CA. | Agrees |
| Net salary | `ID1 NetSalary` | `ID4 NetSalary` | Equals gross when no Section 10 allowance is claimed (allowances are out of scope) | Agrees |
| Standard deduction | `DeductionUs16`, `DeductionUs16ia` | same | 75,000 new / 50,000 old, capped at salary | Agrees |
| Income from salary | `IncomeFromSal` | same | Rule 62 | Agrees |
| Bank interest | `ID1 IncomeOthSrc`, with `OthersInc/OthersIncDtlsOthSrc[]` items `SAV` and `IFD` | `ID4 IncomeOthSrc` | The 80TTA base is savings interest only | Agrees |
| Presumptive income | — | `ID4 IncomeFromBusinessProf` | Equals 44AD total + 44ADA total | Agrees |
| Heads that do not apply | `IncomeOthSrc` = 0 | `GrossSalary`, `NetSalary`, `DeductionUs16`, `IncomeFromSal`, `IncomeOthSrc`, `TotalIncomeChargeableUnHP` = 0 | **These are required by the schema even when zero.** | **Gap:** NOT_APPLICABLE values are left out of the projection, so the required fields are missing |
| GTI | `GrossTotIncome`, `GrossTotIncomeIncLTCG112A` (equal; no 112A) | same | | Agrees |
| Chapter VI-A claimed / allowed | `UsrDeductUndChapVIA/Section80C, 80TTA, 80TTB`; `DeductUndChapVIA/…`; totals | same (**ITR-4 has no `Section80GGA`**) | **Every section is required**, so unclaimed ones must be 0. Under the new regime the allowed values are 0 (rule 146). | **Gap:** unclaimed sections are left out |
| Section 80C instruments | `Schedule80C/Schedule80CDtls[]{IdentificationNo, Amount}`, `TotalAmt` | same | | Agrees |
| Total income | `TotalIncome` (max 51,25,000) | same | 288A | Agrees |

## 4. Schedule BP (ITR-4)

M3 receipt buckets map onto the official E-lines as follows:

| M3 receipt bucket | 44AD line | 44ADA line | Rule |
| --- | --- | --- | --- |
| `ACCOUNT_PAYEE_CHEQUE_DRAFT`, `ECS` or `RULE_6ABBA` received from 01-Apr-2025 up to the day **before** the due date | E1a `GrsTrnOverBank` | E3a `GrsTrnOverBank44ADA` | 44AD(1); utility label |
| `CASH` or `NON_ACCOUNT_PAYEE_CHEQUE_DRAFT` received in FY 2025–26 | E1b `GrsTotalTrnOverInCash` | E3b `GrsTotalTrnOverInCash44ADA` | Proviso to 44AD(1); rule 237 |
| Everything else: `OTHER`, `OUTSTANDING`, and digital receipts on or after the due date | E1c `GrsTrnOverAnyOthMode` | E3c `GrsTrnOverAnyOthMode44ADA` | E1 = E1a + E1b + E1c (rules 239 and 240). Q5 is open. |
| Cash received **after** 31-Mar-2026 | Needs CA review | Needs CA review | Not cash "received during the year" for the 5% test, but still part of turnover |
| Total | E1 `GrsTotalTrnOver` (max 3 crore) | E3 `GrsReceipt` (max 75 lakh) | |
| Income | E2a `PersumptiveInc44AD6Per` ≥ 6% of E1a; E2b `PersumptiveInc44AD8Per` ≥ 8% of (E1b + E1c); E2 `TotPersumptiveInc44AD` = E2a + E2b ≤ E1 | `TotPersumptiveInc44ADA` ≥ 50% of E3 and ≤ E3 | Rules 5–8, 13 and 14 |
| Business code and name | `NatOfBus44AD[]{CodeAD, NameOfBusiness, Description}` | `NatOfBus44ADA[]{CodeADA, …}` | Codes from the schema enums | Agrees |
| Financial particulars | `FinanclPartclrOfBusiness/{SundryCreditors, Inventories, SundryDebtors, CashInHand}` | same | Rule 139 | Agrees |

Codex agrees with this bucket mapping, including CA review for post-year cash. Codex blocks profit above receipts (rules 8 and 13) and checks both E2a and E2b floors.

## 5. Tax computation, payments and refund

| Value | ITR-1 | ITR-4 | Codex |
| --- | --- | --- | --- |
| Slab tax | `TC1 TotalTaxPayable` | `TC4 TotalTaxPayable` | Agrees when whole rupees; **left out when it has paise** |
| 87A rebate + marginal relief | `Rebate87A` | same | Agrees (combined) |
| After rebate, cess, gross | `TaxPayableOnRebate`, `EducationCess`, `GrossTaxLiability` | same | **Left out when cess has paise**, which happens whenever tax after rebate is not a multiple of ₹25, i.e. in most taxable cases. |
| Section 89 / net | `Section89` = 0, `NetTaxLiability` | same | Agrees (blocks Section 89 = yes) |
| Interest and fee | `IntrstPay/{IntrstPayUs234A, …B, …C, LateFilingFee234F}`; `TotalIntrstPay` (ITR-1 only) | `IntrstPay/*` | Agrees |
| Total due | `TotTaxPlusIntrstPay` | same | Left out when it has paise |
| Taxes paid | `TaxPaid/TaxesPaid/{AdvanceTax, TDS, TCS, SelfAssessmentTax, TotalTaxesPaid}` | same | Agrees |
| Balance and refund | `TaxPaid/BalTaxPayable`, `Refund/RefundDue` | same | Uses the statutory M3 figure (D1) |
| Bank accounts | `Refund/BankAccountDtls/AddtnlBankDetails[]` (`UseForRefund` is the string `"true"`/`"false"`) | same | Agrees; blocks unless exactly one account is nominated for a refund |
| TDS on salary | `TDSonSalaries/TDSonSalary[]` + `TotalTDSonSalaries` | same | Agrees |
| Other TDS | `TDSonOthThanSals/TDSonOthThanSal[]` | `TDSonOthThanSals/TDSonOthThanSalDtls[]` (different item shape, with `HeadOfIncome`) | Agrees |
| TCS | `ScheduleTCS/TCS[]` | same | Agrees |
| Challans | `TaxPayments/TaxPayment[]` | `ScheduleIT/TaxPayment[]` | Agrees. Advance tax = challans dated in FY 2025–26; self-assessment = dated from 01-Apr-2026 (rules 108–111). |

## 6. Codex input patterns stricter than the schema (compatibility notes)

| Input | Velora pattern | Official schema | Effect |
| --- | --- | --- | --- |
| BSR code | `^[0-9]{7}$` | `[0-9]{3}[0-9A-Z]{4}` | Rejects valid alphanumeric BSR codes. Low impact. |
| TDS section | `^[0-9]{2,3}[A-Z0-9]{0,5}$` | Enum including codes such as `4BB` | Rejects a few official codes outside the supported scope |
| Mobile | 10 digits | 5–10 digits | Domestic numbers only, which is fine for this scope |
