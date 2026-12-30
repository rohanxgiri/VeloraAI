# M6A offline utility compatibility verification

**Outcome: not performed. No round trip took place, so none is claimed.** On 31 December 2026 the only machine available was the development host. It has no isolated Windows environment. The verification restrictions require stopping in that case, rather than installing the utility or enabling workbook macros on the host. Nothing from the official utilities was executed. No macros were enabled and no host security setting was changed. There was no portal login and nothing was uploaded or submitted.

The pre-execution checks that do not run official code were completed:
- artifact provenance and integrity
- a malware scan
- a static reading of the workbooks

Their results are in [the round-trip record](benchmarks/m6a-utility-roundtrip.json), [the static analysis](benchmarks/m6a-utility-static-analysis.json) and [the field-level discrepancy report](m6a_utility_discrepancies.md). Official export stays disabled for every scenario.

| Scenario | Import | Offline validation | Utility comparison | Regenerated JSON | Static evidence |
| --- | --- | --- | --- | --- | --- |
| `ITR1_SALARY_INTEREST` | Not attempted | Not run | Not run | None | All inputs read by the import. The formula replay agrees on 10 of 10 tax fields. |
| `ITR4_44AD` | Not attempted | Not run | Not run | None | All inputs read by the import. The formula replay agrees on 10 of 10 tax fields. |
| `ITR4_44ADA` | Not attempted | Not run | Not run | None | All inputs read by the import. The formula replay agrees on 10 of 10 tax fields. |

There are no screenshots, because no utility screen was shown.

## Isolation assessment

| Option | Finding |
| --- | --- |
| Windows Sandbox | Not available. The host runs Windows 11 Home Single Language, which does not include it. |
| Hyper-V | Hyper-V Manager is not available on Home. |
| VMware Workstation | Installed, but the only registered virtual machines are Kali Linux. No Windows guest with Excel exists. |
| WSL | Ubuntu and `docker-desktop` only. Neither can run the Windows utility or Excel macros. |

Building a Windows guest needs a Windows installation image, a Windows licence and a licensed Excel 2016 or later. The downloads page says the Excel utilities require "Genuine, licensed Microsoft Excel version 2016 and later with macros enabled". These are the workstation owner's decisions, so none of them was made here.

## Artifact verification

On 31 December 2026, the three AY 2026–27 utilities were downloaded again over HTTPS from `www.incometax.gov.in`, into an empty directory. They were byte-identical to the archives recorded in the [source register](return-sources-ay2026-27.json).

| Artifact | Version on the downloads page | SHA-256 | Signature |
| --- | --- | --- | --- |
| `ITDe-Filing-2026-Setup-1.2.6.zip` | 1.2.6, latest release 22-Dec-2026 | `c236b447…5874` | The MSI and its executable are **not** Authenticode signed |
| `ITR1_AY_26-27_V1.2.zip` | 1.2, latest release 31-Jul-2026 | `1bbcdc4e…588c` | VBA project not signed |
| `ITR4_AY_26-27_V1.2.zip` | 1.2, latest release 01-Sep-2026 | `8d3bdd23…36c0` | VBA project not signed |

- **Published integrity information:** the downloads page publishes sizes and dates only, with no checksums or signatures. Provenance therefore rests on the HTTPS origin and the recorded hashes.
- **Macro trust:** the VBA projects are unsigned, so Excel's "signed macros only" policy cannot single these workbooks out. A per-file unblock or a trusted location inside the virtual machine is required.
- **Malware scan:** a Microsoft Defender custom scan of the folder found no threats. It covered the archives, MSI, unpacked installer files, workbooks and schemas, using engine 4.18.26110.10 and signatures 1.469.40.0 (updated 30-Dec-2026). Real-time protection stayed on.

## Static findings

[`scripts/m6a_static_utility_analysis.py`](../scripts/m6a_static_utility_analysis.py) reads the workbook XML and decompresses the VBA source as data. It then compares the candidates with what the import code reads and what the formulas derive. The extracted ITD source is not stored in this repository. `tests/test_m6a.py` regenerates the analysis whenever the pinned workbooks are present.

### Software identity and creation metadata

- **Software ID.** Both v1.2 workbooks write `SWCreatedBy` and `JSONCreatedBy` as **`SW90002627`**. The ITR-1 code comments date the change to 29-Jan and 11-Feb-2026. The earlier M6A notes named `SW90002526`, which is the previous year's value and now appears only in comments. Velora's refusal list was incomplete as a result. It now refuses `SW90002627`, `SW90002526`, `SW90002425` and `SW90002324`.
- **Version and city.** Both workbooks write `SWVersionNo` as `R3`, and write `IntermediaryCity` as the literal `"Delhi"`. Velora requires the CA to supply the city.
- **Digest.** The generator first writes `Digest: "-"`. It then replaces it with an iterated HMAC-SHA256 of the JSON text, keyed with a secret embedded in the workbook. Velora writes the schema-permitted `-` and does not reproduce, extract or use that key.
- **Import.** The import routines never read `CreationInfo`. The software ID and the digest therefore cannot affect an Excel import. They matter only at upload or submission, which is out of scope, so their acceptance remains unverified.
- **Desktop utility.** Its identity could not be inspected statically, because its configuration is encrypted.

### Import behaviour

- **Accepted files.** The ITR-1 import asks to be run in a blank utility. It accepts any JSON with a top-level `ITR` key, then imports each section under `On Error Resume Next`. A missing or misnamed field is skipped silently, so "the import succeeded" proves nothing by itself. Every field has to be compared.
- **Candidate inputs.** For all three candidates, the import reads every input field: personal information, filing status, declarations, salary, TDS, bank accounts, Schedule BP receipts, interest and Verification (69, 79 and 78 fields).
- **Derived fields.** Fields the import does not read are derived by the workbook: the form header, salary and gross totals, system-allowed Chapter VI-A deductions, total income, the 44AD total, cess, liability, balance and refund. The [discrepancy report](m6a_utility_discrepancies.md) lists them path by path.
- **ITR-1 tax values.** The ITR-1 import writes `TotalTaxPayable`, the 234A and 234B interest and the 234F fee as plain values. The 234C cell is locked and filled by a macro. The utility's **Calculate Tax** step must be run before comparing results; otherwise the utility only shows Velora's values back.
- **ITR-4 tax values.** The ITR-4 import writes `TotalTaxPayable` only when the cell is unlocked. In v1.2 the cell holds the formula `ROUND(TaxCalc!D26,0)`, so the workbook keeps its own slab tax.
- **Processing date.** `DateOfProcessing` is the formula `TODAY()`, which drives the 234B calculation and `JSONCreationDate`. The candidates were prepared for an on-time return under Section 139(1), due 31 July for ITR-1 and 31 August for ITR-4. A utility run on a later system date treats them as belated, with different 234A, 234B and 234F amounts.

### Declarations

The Verification declaration (name, father's name, PAN, capacity and place), `ReturnFileSec`, the regime opt-out, `SeventhProvisio139`, `AsseseeRepFlg` and `ItrFilingDueDate` are all imported. Velora's taxpayer confirmation is an internal control, and it has no counterpart in the utility file. Aadhaar is still not collected, so Aadhaar-applicable cases remain blocked.

### Rounding

| Step | ITR-1 v1.2 | ITR-4 v1.2 | Statute and Velora |
| --- | --- | --- | --- |
| Total income | `ROUND(MAX(0,GTI-VIA),-1)` | Same | Section 288A |
| Slab tax, new regime | Macro: `Round(tempTax + base, 0)`. VBA `Round` rounds half to even, on a Double. | `SUM` of six `ROUND(MAX(0,TI-k)*0.05,0)` layers (k = 4, 8, 12, 16, 20 and 24 lakh) | Exact. Paise kept. |
| Cess, gross and net liability | `ROUND(...,0)` field by field | Same | Exact, as in M3 |
| Total tax plus interest | Gross liability + 234A/B/C/F − Section 89 | Net liability + 234A/B/C/F + 234I | Gross liability + interest |
| Balance and refund | `ROUND(...,-1)` | Same | Section 288B |

The ITR-4 layered formula exceeds the statutory slab tax by up to ₹3, even when the statutory amount is a whole rupee. At ₹8,12,350 the statute gives ₹21,235 and the workbook gives ₹21,236. At ₹24,12,390 the statute gives ₹3,03,717 and the workbook gives ₹3,03,720.

The ITR-1 macro and the ITR-4 formula also round ₹x.50 differently. At ₹4,12,370 the statute gives ₹618.50, the ITR-1 macro ₹618 and the ITR-4 formula ₹619. The [sensitivity table](m6a_utility_discrepancies.md#slab-tax-rounding-sensitivity) gives further examples.

The candidates' incomes are round amounts (₹12,00,000, ₹12,50,000 and ₹37,50,000), so they are not affected. D1 still has three values (₹0, ₹10 and ₹5). The static reading confirms only that the workbook uses `ROUND(...,-1)`, which gives ₹10. Which value the portal expects is unverified.

## Gate changes

- `velora.official_rounding` is now policy `ay2026-27-official-rounding-v2`. It adds `UTILITY_SLAB_ROUNDING_DIVERGENCE`, which applies to ITR-4 under the new regime. It compares the workbook's layered slab tax with the statutory amount, and blocks export when they differ. Both values are shown in `comparison.utility_slab_tax`. ITR-1 needs no new status, because the macro can differ from the statute only when the slab tax has paise, and those cases are already blocked.
- `velora.official_metadata` refuses the active `SW90002627` and every earlier utility identifier.
- The [capability registry](official-export-capabilities-ay2026-27.json) is now version `m6a-2`. It records `utility_round_trip.status: NOT_PERFORMED` with the reason `NO_ISOLATED_WINDOWS_ENVIRONMENT`, links the evidence files with their hashes, and lists the open issues for each scenario. `export` remains `DISABLED` for every scenario. Changing the registry supersedes any snapshot created under the previous version.

## Manual verification procedure

Use a dedicated Windows 10 or 11 virtual machine with genuine, licensed Excel 2016 or later. Disconnect it from the network after copying the files in, and use a snapshot you can revert. Do not do this on a computer that holds real taxpayer data.

1. **Prepare the machine.** Leave Defender and Protected View on, and keep the default macro setting ("Disable VBA macros with notification").
2. **Check the files.** Copy in the three official archives, check their SHA-256 values against the table above, and scan them with Defender. Copy in `docs/m6a_samples/*.candidate.json` and check their hashes against the round-trip record.
3. **Allow macros for the two workbooks only.** Extract them to a dedicated folder. Unblock each workbook individually (Properties → Unblock), or add only that folder as a trusted location. Do not change the global macro setting, and do not edit any formula, VBA module or validation.
4. **Set the date.** Set the virtual machine's clock to 10 July 2026, the candidates' planned filing date (the synthetic fixtures' `filing_date`). The four months of 234B interest in the 44AD and 44ADA candidates correspond to that date. Keep the machine offline so the clock is not corrected automatically.
5. **Import.** For each candidate, open a fresh copy of the applicable workbook (ITR-1 for `ITR1_SALARY_INTEREST`, ITR-4 for the other two), confirm "blank utility", import the JSON, and record any message verbatim. Screenshot the import result.
6. **Calculate and validate.** Run **Calculate Tax**, then **Validate** on every sheet. Record every error and warning, with the sheet and the message. Take screenshots of each validation result.
7. **Compare values.** Compare total income, slab tax, rebate, cess, gross and net liability, the 234A, 234B and 234C interest, the 234F fee, taxes paid, and the balance or refund with the candidate. For ITR-4, also compare the Schedule BP receipts and presumptive income. Use the [discrepancy report](m6a_utility_discrepancies.md) as the checklist.
8. **Regenerate the JSON.** Generate JSON from the utility, but do not upload it. Compare it semantically with the candidate, ignoring key order. Expect `CreationInfo` to differ (the utility's own ID, `R3`, Delhi and its HMAC digest), and do not copy any of it into Velora. Record every other difference.
9. **Optional D1 check.** Repeat with a D1 fixture to observe the utility's balance. Repeat with an ITR-4 income such as ₹8,12,350 to confirm the layered slab tax.
10. **Optional desktop utility check.** Repeat with the desktop utility 1.2.6 in the same virtual machine. It is unsigned, so install it only in the snapshot.
11. **Record the results.** Save the screenshots as `docs/m6a_utility_evidence/<scenario>-<step>.png`. Update `docs/benchmarks/m6a-utility-roundtrip.json` for each scenario with the result of each step, the screenshot list and their SHA-256 hashes. Then set `utility_round_trip` in the registry to `VERIFIED` with the utility name and version, `assessment_year: 2026-27`, `performed_on`, and `evidence_sha256` (the hash of the updated record).
12. **Review before release.** Set `export: ENABLED` only for scenarios with no unexplained discrepancy, after a separate release review. A genuine ITD software registration is still required before any export is available.

Do not log in to the portal, upload, submit or e-verify at any point.

## Remaining blockers

1. No ITD-assigned software identity linked to a registered ERI.
2. The utility round trip has not been performed for any scenario. Acceptance of `Digest: "-"` is unverified.
3. Which value the portal expects for D1 (₹0, ₹10 or ₹5), for slab tax with paise, and for the ITR-4 layered slab tax is unverified.
4. Aadhaar is not collected. The ITR-4 form description is unverified.
5. Today, 31 December 2026, is the last date in Velora's AY 2026–27 filing window (`FILING_WINDOW`). From 1 January 2027, `FILING_WINDOW` refuses every AY 2026–27 official export, whatever this verification finds.
