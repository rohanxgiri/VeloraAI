# Return field mapping and validation

Mapping `ay2026-27-return-v2` consumes a current approved M3 computation and CA-recorded return declarations. The record includes stable Velora field keys and official JSON pointers where the correspondence has been verified. All amounts in the internal record are decimal INR strings. Official integer field checks run only for exactly representable values. Monetary values with paise are preserved for internal review. [M4C rounding and release gates](m4c.md)

| Internal values | Source and rule | Official field groups |
| --- | --- | --- |
| PAN, name, DOB, employer category, contact, representative and self verification | CA declaration, verified case identity, computation age bracket | `PersonalInfo`, `FilingStatus`, `Verification` |
| Original or belated section, due date, regime and Form 10-IEA | Approved planned filing date, statutory deadline and approved election. CA provides applicable election references. | `FilingStatus` |
| Gross salary and net salary, taxable salary, standard deduction, salary components | Reconciled Form 16 or equivalent, M3 Section 16 result, declared Section 17 breakdown | ITR-1 `ITR1_IncomeDeductions` or ITR-4 `IncomeDeductions` |
| Bank interest and nature codes `SAV` and `IFD` | Verified interest aggregate and confirmed savings versus deposit split | `IncomeOthSrc`, `OthersInc` |
| Presumptive receipts, profit, business particulars and declared activity | Reconciled turnover or professional receipts, approved profit and receipt classification, confirmed codes, four core financial particulars and 44AD profit split | ITR-4 `ScheduleBP`, `IncomeFromBusinessProf` |
| Chapter VI-A claims and allowances | Approved individual Section 80C, 80TTA and 80TTB values and evidence. Section 80C instruments tie to the approved document revision. | `UsrDeductUndChapVIA`, `DeductUndChapVIA`, `Schedule80C` |
| Gross total and rounded taxable income | The approved gross total and allowable deduction, rechecked against Section 288A rounding | `GrossTotIncome`, `GrossTotIncomeIncLTCG112A`, `TotalIncome` |
| Slab tax, combined Section 87A relief, cess, net tax and Sections 234A/B/C and 234F | Approved M3 breakdown. The internal record also distinguishes the ordinary rebate from marginal relief. | ITR-1 `ITR1_TaxComputation` or ITR-4 `TaxComputation` |
| Withholding and payments | Reconciled TDS, TCS, advance tax and self-assessment events. Supplemental TAN-linked details or BSR, date and challan serial complete supported row projections. | `TaxPaid`, `TDSonSalaries`, `TDSonOthThanSals`, `ScheduleTCS`, `TaxPayments` or `ScheduleIT` |
| Balance due or refund and account nomination | Approved Section 288B amounts and declared bank accounts. A refund requires one nominated account. | `TaxPaid.BalTaxPayable`, `Refund` |

The field API returns `DECLARED`, `COMPUTED`, `ZERO`, `NOT_APPLICABLE`, `MISSING` or `UNKNOWN`. A zero retains its provenance origin. An inapplicable category carries a null amount. Declaration and credit details have their own source links. Evidence groups resolve to case document IDs, revisions and pages or field locators, with no document text in notification previews.

Draft validation separates blocking errors, mandatory CA reviews and informational findings. Cross-checks cover salary and bank interest totals, Section 80TTA versus savings interest, presumptive receipt and profit splits, approval freshness, PAN and age category, deduction instruments, and credit events versus the computation. Representative filing, an alternate address, a seventh-proviso return or Section 89 relief need referral in this prototype. Cases M3 leaves unsupported cannot enter draft generation.

The published schemas contain further metadata and conditional schedules. The API checks populated field projections against their original definitions. Internal decisions do not depend on generating official creation metadata or transmitting government verification identifiers. Aadhaar applicability is recorded without collecting the identifier. Complete official documents, their field completion and their release gates are described in [M6A](m6a.md) and the [M6A field mapping](m6a_field_mapping.md). [Versioned source register](return-sources-ay2026-27.json)
