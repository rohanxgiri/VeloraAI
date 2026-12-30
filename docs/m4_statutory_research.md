# M4 statutory research: ITR-1 and ITR-4 for AY 2026–27

Independent research by the secondary QA agent. It covers the Velora prototype scope: resident individuals with salary or pension, bank interest, and Section 44AD or 44ADA presumptive income. Research date: 30 December 2026. Statements are marked **Verified** when an official artifact was read, or **Unresolved** when the official text was not obtained or is ambiguous. Nothing here is legal advice. A CA must confirm each conclusion before filing.

## 1. Artifacts and versions

All artifacts are for assessment year 2026–27, which is financial year 2025–26. I checked every hash against a locally downloaded copy. Direct file URLs are listed in Velora's source register, `docs/return-sources-ay2026-27.json` on the main branch. The hashes here match that register where both record the same file.

| Artifact | Version and date | SHA-256 | Status |
| --- | --- | --- | --- |
| ITR-1 JSON schema (`ITR-1_2026_Main_V1.1.json`) | v1.1, first published 15-May-2026, latest 30-Jun-2026 | `6a0ef9f64065431879dcc724869d8455a640bcf11279d1818eb19f11448ce763` | Current on the downloads page on 30-Dec-2026 |
| ITR-4 JSON schema (`ITR-4_2026_Main_V1.1.json`) | v1.1, 30-Jun-2026 | `5e9af50083ad92faa684a02ae51693189b43df16b92c1da5a184026fc5cdc2ac` | Current |
| ITR-1 schema change document | v1.1, 30-Jun-2026 | `86fd1bcf287877b5a4c8ff091cc57ddcfd51d21fc41260eacec4ca070811b393` | Read |
| ITR-4 schema change document | v1.1, 30-Jun-2026 | `7c0d26879efa589e4a387bcd980a516c58ab52d91990d437b6cddc1a9e7695a5` | Read |
| CBDT ITR-1 validation rules | v1.0, 15-May-2026 (PDF created 14-May-2026) | `fd0e447af6c0a6ed43c29697722c4d469f42d5e7a0bad54e21bd4600803a100a` | Read |
| CBDT ITR-4 validation rules | v1.0, 15-May-2026 | `769a8f71aa22c4f9a9e052006e8423a78c4cb130d33088fcdfdeaca9aae126f4` | Read |
| Excel utility ITR-1 (`ITR1_AY_26-27_V1.2.xlsm`) | v1.2, 31-Jul-2026 | `556f86939c4d9d9772ce0e2cdf916f109712442777f4582330023539a39eb872` (extracted workbook) | Formulas read with macros not run |
| Excel utility ITR-4 (`ITR4_AY_26-27_V1.2.xlsm`) | v1.2, 01-Sep-2026 | `a293ede9dd00378f7637134478dafe538949da1e527900a9690c7886e6c76467` (extracted workbook) | Formulas read with macros not run |
| Common offline utility (Windows) | 1.2.6, 22-Dec-2026. Mac edition 1.2.5, 16-Oct-2026 | `c236b447ad4702f760337da24fc295d2c4c32db46f4bbe23b25928cdbee45874` | Not installed and not run |
| Notification 45/2026, G.S.R. 226(E): Income-tax (Second Amendment) Rules, 2026 | 30-Mar-2026, in force from 31-Mar-2026 | `b7ca15d6ca15c16ac8ad8c62cce86bc4b50b9208bcc07370298bff8515911964` | Read: form headers and Rule 12 amendments |
| CBDT Circular 07/2026 | 28-Sep-2026 | not retained | Read: extends audit-case due dates only |

**Version notes**
- In both v1.1 schema files, `SchemaVer` and `FormVer` are pinned to the pattern `Ver1.0`. A return built against v1.1 still writes `Ver1.0`. **Verified** in the schema files.
- The v1.1 change documents alter only the `ExemptIncAgriOthUs10` / `ExemptUs10` `SubCategory` enum and its `Description`. Velora maps neither field. **Verified.**
- No AY 2025–26 or earlier artifact was used. The schemas pin `AssessmentYear` to `"2026"` and `ItrFilingDueDate` to `"2026-07-31"` (ITR-1) or `"2026-08-31"` (ITR-4).

## 2. Form eligibility (Rule 12 as amended by Notification 45/2026)

| Condition | ITR-1 | ITR-4 | Velora M3 behaviour | Status |
| --- | --- | --- | --- | --- |
| Assessee | Resident individual, not RNOR | Resident individual, HUF, or firm other than an LLP | Individual only for computation. HUF and firm are referred to a CA. | Verified |
| Total income limit | ≤ ₹50 lakh | ≤ ₹50 lakh | Blocks above ₹50 lakh | Verified |
| House property | Up to **two** properties (changed from one) | Up to two | 1–2 properties need CA referral; 3 or more block | Verified |
| Section 112A long-term gains | ≤ ₹1.25 lakh | ≤ ₹1.25 lakh | Up to ₹1.25 lakh needs referral; above blocks | Verified |
| Agricultural income | ≤ ₹5,000 | ≤ ₹5,000 | 1–5,000 needs referral; above blocks | Verified |
| Presumptive income | Not allowed | Sections 44AD, 44ADA, 44AE | 44AD and 44ADA supported; 44AE needs referral | Verified |
| Company director, unlisted equity, deferred ESOP tax, assets outside India | Excluded | Excluded | Blocks both forms | Verified |
| TDS under Section 194N | Excluded | **Not listed** in the ITR-4 header | Checked for ITR-1 only | Verified |
| Brought-forward or carry-forward loss; foreign income or signing authority | Excluded (ITR-1 FAQ) | Not found in the ITR-4 header or FAQ text obtained | Blocks both forms | **Unresolved for ITR-4.** M3's choice is conservative. The full Rule 12(1)(ca) proviso text was not obtained. |

## 3. Computation rules verified for the supported scope

| Topic | Rule | Source | Status |
| --- | --- | --- | --- |
| New regime slabs | 0 / 5 / 10 / 15 / 20 / 25 / 30% with breaks at ₹4, 8, 12, 16, 20 and 24 lakh | Section 115BAC(1A) as amended by the Finance Act 2025 | Verified |
| Old regime slabs | Basic exemption ₹2.5 lakh, ₹3 lakh (age 60–79), ₹5 lakh (80 or over); then 5% / 20% / 30% | Finance Act 2025, First Schedule | Verified |
| Standard deduction, Section 16(ia) | ₹75,000 new regime, ₹50,000 old regime | Schema `DeductionUs16ia` max is 75,000; ITR-1 rules 112 and 215 | Verified |
| Section 87A | New regime: total income ≤ ₹12 lakh, up to ₹60,000, with marginal relief above ₹12 lakh. Old regime: total income ≤ ₹5 lakh, up to ₹12,500. | Section 87A; ITR-1 rules 191 and 192; ITR-4 rules 51, 227 and 229 | Verified |
| Marginal relief in the return | No separate field. Rebate and relief are combined in `Rebate87A` (schema max 60,000). | Utility formula for ITR-1 `AO177` | Verified |
| Cess | 4% on tax after rebate; no surcharge up to ₹50 lakh | Finance Act 2025 | Verified |
| Rounding | Total income (288A) and tax, interest and refund (288B) to the nearest ₹10 after discarding paise; a 5 rounds up | Sections 288A and 288B | Verified |
| Chapter VI-A under the new regime | Nil for all sections the forms list except 80CCD(2) and 80CCH | ITR-1 rules 146 and 153–175 | Verified |
| 80TTA and 80TTB | 80TTA ≤ ₹10,000 and not for seniors (DOB on or before 01-04-1966). 80TTB ≤ ₹50,000 and seniors only. | ITR-1 rules 11, 13, 14 and 15 | Verified |
| Interest | 234A, 234B (90% rule) and 234C at 1% per month. Rule 119A: part months count in full; the base is rounded down to ₹100. Presumptive income uses a single 234C instalment. | Sections 234A/B/C; Rule 119A; Section 211(1)(b) | Verified |
| Advance tax exemptions | None if tax is below ₹10,000 (Section 208); none for a resident senior without business income (Section 207(2)) | Sections 207 and 208 | Verified |
| Fee under Section 234F | ₹5,000, or ₹1,000 if total income ≤ ₹5 lakh | Section 234F | Verified |
| Old regime when filing late | Non-business individuals must file under Section 139(1) to use the old regime | ITR-1 note and rule 151 | Verified |
| Form 10-IEA for business income | Must be filed before the Section 139(1) due date. The acknowledgement number and date are entered in the return. | ITR-4 FAQ; ITR-4 rules 228 and 353–364 | Verified |
| 44AD | 6% of qualifying digital receipts received by the due date and 8% of the rest. Limit ₹2 crore, or ₹3 crore where cash receipts are ≤ 5%. Five-year lock-out after opting out. | Section 44AD; ITR-4 rules 5–12, 237 and 239 | Verified |
| 44ADA | 50% minimum. Limit ₹50 lakh, or ₹75 lakh where cash receipts are ≤ 5%. Not available to an HUF. | Section 44ADA; ITR-4 rules 13–17, 212, 238 and 240 | Verified |
| Declared profit above receipts | Rejected (Category A) | ITR-4 rules 8 (44AD) and 13 (44ADA) | Verified. See D2 in `m4_independent_validation.md`. |

## 4. Due dates and filing windows

- Section 139(1) due dates: **31-Jul-2026** for ITR-1 and **31-Aug-2026** for non-audit ITR-4 cases. The schemas pin these values. **Verified.**
- Circular 07/2026 extends only the audit-case date, from 31-Oct-2026 to 21-Nov-2026. Non-audit cases get no extension. **Verified.**
- The belated (139(4)) and revised (139(5)) window closes on **31-Dec-2026**, the day after this research was done. ITR validation rules 324 and 328 add a Section 234I fee for revised returns filed after 31-Dec-2026. M3 refuses to calculate for filing dates after 31-Dec-2026. **Verified.**
- Return section codes: `ReturnFileSec` 11 = 139(1) and 12 = 139(4). **Verified** in the schema enum descriptions.

## 5. Official utility behaviour relevant to Velora (v1.2 workbooks, formulas only)

These utility rules come from reading the v1.2 workbook formulas. Macros were not run, so the cells that macros fill remain unverified.

- `TotalIncome = ROUND(MAX(0, GTI − VI-A), −1)`.
- New-regime `Rebate87A = IF(TI ≤ 12,00,000, MIN(tax, 60,000), IF(tax > TI − 12,00,000, tax − (TI − 12,00,000), 0))`.
- `TaxPayableOnRebate = ROUND(tax − rebate, 0)`; `EducationCess = ROUND(TaxPayableOnRebate × 4%, 0)`; `GrossTaxLiability = ROUND(sum, 0)`.
- On the Taxes Paid sheet: `BalTaxPayable = ROUND(MAX(0, TotTaxPlusIntrstPay − TotalTaxesPaid), −1)`, and `RefundDue` is the mirror image.
- **Consequence:** the utility rounds cess to a whole rupee before it applies 288B to the balance. Because the statute applies 288B to the exact amount, the two methods can differ by ₹10. See D1.
- The ITR-1 `TotTaxPlusIntrstPay` cell (`AO191`) adds 234A, B, C and F but not 234I. That conflicts with its own label and with ITR-1 rule 27. This only matters for revised returns.
- The ITR-4 Schedule BP labels test "(E1b + E1c) ≤ 5% of E1" for the ₹3 crore limit, combining cash with other modes. The statute and rule 237 test cash only. **Unresolved:** it is not known which test the portal applies. M3 follows the statute.
- `TotalTaxPayable` (slab tax) and the 234 interest cells are filled by VBA, which was not inspected. **Unresolved:** the utility's rounding of slab tax that carries paise, such as ₹60,001.50.

## 6. Unresolved questions

| # | Question | Impact | Next step |
| --- | --- | --- | --- |
| Q1 | Are brought-forward losses and foreign income or signing authority statutory exclusions for **ITR-4**? | M3 may wrongly turn away an eligible ITR-4 filer. This is conservative and safe. | Read the full text of Rule 12(1)(ca) as amended by Notification 45/2026. |
| Q2 | For 44AD's ₹3 crore limit, does the portal test cash only (statute, rule 237) or cash plus other modes (utility label)? | A filer with large "other mode" receipts could be rejected by the portal. | Test with the offline utility 1.2.6 before export. |
| Q3 | How does the utility round slab tax that carries paise in `TotalTaxPayable` (VBA)? | Field differences of ₹1 that cascade into cess. | Run the utility on the NEW-03 and NEW-04 fixtures. |
| Q4 | Should D1 parity (utility rounding against statutory rounding) follow the utility or the statute? | Up to ₹10 difference in `BalTaxPayable` or `RefundDue`. | A CA policy decision. See `m4_agent_handoff.md`. |
| Q5 | Whether an E1c "any other mode" receipt received electronically after the due date should be classified as E1a or E1c. | The 6% / 8% split and rules 5 and 6. | CA confirmation; the current proposal treats it as E1c. |
