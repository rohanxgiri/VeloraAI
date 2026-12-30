# M3 calculation validation

## Independent synthetic cases

The [fixture register](benchmarks/m3-calculation-cases.json) contains inputs, independently worked results and statutory rule references. The benchmark runs the deterministic calculation layer with exact decimal arithmetic, outside FastAPI, OCR, retrieval and inference.

| Check | Verified result |
| --- | --- |
| ITR-1 new regime rebate ceiling | INR 1,200,000 taxable income and INR 60,000 rebate |
| ITR-1 new regime marginal relief | INR 61,500 slab tax, INR 51,500 relief and INR 10,400 after cess |
| ITR-1 old regime with Sections 80C and 80TTA | INR 545,000 taxable income and INR 2,360 payable after withholding |
| ITR-1 old regime age 80+ and Section 80TTB | INR 600,000 taxable income and INR 200 rounded refund |
| ITR-1 late filing with Sections 234A, 234B, 234C and 234F | INR 800, 2,400, 2,020 and 5,000 respectively, for INR 50,220 payable |
| ITR-4 Section 44AD with mixed receipts | INR 1,216,000 presumptive minimum and INR 54,600 payable on higher declared profit |
| ITR-4 Section 44ADA at the five-percent boundary | INR 3,750,000 presumptive income and INR 800 refund after withholding |
| Interim self-assessment payment | Section 234B, payable and refund remain unknown |

All eight fixtures passed. Timings and field-level comparisons are in the [raw calculation benchmark](benchmarks/m3-calculation-results.json).

```powershell
$python = '.venv/Scripts/python.exe'
& $python -m velora.benchmark_tax --repeats 50
& $python -m unittest discover -s tests -p test_tax.py -v
& $python -m unittest discover -s tests -v
& $python demo.py
```

To repeat the schema comparison, download the two official v1.1 JSON schemas into a local directory named in `--official-schema-dir`. Save the files as `ITR-1.json` and `ITR-4.json`. The benchmark records SHA-256 and checks the existence of the relevant taxable income, tax liability and presumptive fields. [ITR-1 v1.1 schema](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-06/ITR-1_2026_Main_V1.1.json), [ITR-4 v1.1 schema](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-07/ITR-4_2026_Main_V1.1.json)

```powershell
& $python -m velora.benchmark_tax --official-schema-dir .velora-dev/m3/official `
  --output .velora-dev/m3/calculation-results.json
```

## Offline utility comparison

Both v1.2 official workbooks were downloaded from the Income Tax Department. Excel evaluated the unchanged workbook formulas using synthetic data entered in the unlocked cells, with macros and external link updates disabled. The workbooks were opened read only and closed without saving. These are component comparisons. No return was prepared, exported or submitted. [Official downloads](https://www.incometax.gov.in/iec/foportal/downloads)

| Utility and inputs | Actual matching output |
| --- | --- |
| ITR-1 `Income Details!AO55` set to INR 1,285,000 gross salary | `AO73` INR 75,000 standard deduction and `AO164` INR 1,210,000 taxable income. The tax cell requires the workbook's macro workflow. |
| ITR-4 `BP!I20:I22` set to INR 19,200,000 qualifying receipts, INR 800,000 cash, and zero other. Profit inputs `I24:I25` sum to INR 1,250,000. | `BP!I19` INR 20,000,000 receipts, `I26` INR 1,250,000 profit. The Income Details sheet calculated INR 67,500 slab tax, INR 17,500 rebate relief and INR 52,000 tax with cess. |
| ITR-4 `BP!I38:I41` set to INR 7,125,000 bank receipts, INR 375,000 cash or deemed cash, zero other, INR 3,750,000 declared profit. | `BP!I37` INR 7,500,000 receipts, `I72` INR 3,750,000 profit. The Income Details sheet calculated INR 705,000 slab tax and INR 733,200 with cess. |

The ITR-1 marginal relief arithmetic was independently compared against the Department's published INR 1,210,000 example. The AY-specific validation PDFs were checked for both form income ceilings, the presumptive cash conditions, regime election details and computation fields. The Windows common offline utility archive was inspected. Its unsigned setup executables were not run. Full offline validation, interest, fee, refund, and JSON parity remain unverified. [Department rebate example](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr-2/itr-2-faqs), [ITR-1 validation PDF](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%201_Validation%20Rules_AY%202026-27.pdf), [ITR-4 validation PDF](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%204_Validation%20Rules_AY%202026-27.pdf)

## API and regression verification

M3A passed all six acceptance tests with SQLite and PostgreSQL before work on M3B began. These cases include missing declarations, eligible scenarios outside prototype support, independent slab and interest calculations, duplicate credits, stale approvals and access control. The existing M1B OCR, M2 reconciliation and real model retrieval tests remain in the full suite.

The final Windows regression passed all 51 tests on PostgreSQL 18.4 with pgvector 0.8.2 and local Ollama 0.40.26. SQLite passed 49 tests with two expected skips for PostgreSQL schema isolation and real vector/model integration. The legacy CLI demo matched its stored baseline. The verification database and inference instances used dedicated loopback ports.

For PostgreSQL testing, point `VELORA_TEST_POSTGRES_URL` to a dedicated local PostgreSQL database. Enable pgvector in that database and set `VELORA_TEST_OLLAMA_ORIGIN` to an Ollama loopback server with the Qwen models from the [local knowledge setup](../README.md#enable-local-knowledge-and-the-assistant). The test harness uses disposable schemas. For development SQLite omit both test variables. The real model and PostgreSQL schema isolation tests are skipped in that configuration.

A live Uvicorn run on PostgreSQL with local Ollama enabled exercised both forms from PDF upload through field and document verification, declaration, computation and CA approval. Client questions retrieved the approved deterministic amounts and cited the stored computation. A different client received a case access denial.

Initial acceptance retries corrected a checklist fallback lookup, synthetic field labels, and an expected balance that excluded interest. A second PostgreSQL regression run after the live smoke test exposed schema fallback into a populated namespace. The migration now creates and tracks tables in its selected schema. A regression test reproduces the populated fallback. The official workbook comparison used a second attempt to enter the ITR-4 individual status through its unlocked selection cell.

## Remaining work for M4

Generate an ITR draft only after implementing the form field mapping, checking every output against the official AY schemas, and comparing complete synthetic drafts with the official offline validation workflow. Preserve the ruleset and source references, review the audit and access boundaries for exported artifacts, and keep CA draft approval separate from computation approval. Extend the unsupported calculations only when their statutory inputs, independent expected outcomes and validation are available. Government filing and frontend work are separate milestones.

M4 now implements internal draft preparation and review. Its separate verification report documents the mapped field checks, workbook formula comparisons and remaining official export gate. [M4 verification](m4b.md#verification)
