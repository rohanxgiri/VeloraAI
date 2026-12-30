# Velora AI — initial evidence and rule research (29 Dec 2026)
## Product scope
Current prototype: multi-document income-tax return preparation for ITR-1 and ITR-4 (AY 2026-27), local AI, no paid APIs. Long-term: CA financial/compliance workspace (GST, TDS, MCA, reconciliations, reporting, regulatory updates and reminders). The submitted capstone proposal explicitly includes automatic classification, confidence-based review, client-profile requirement mapping, document checklists, missing alerts, deadlines, escalation, CA review and audit trail. RAG and tax calculation are additional prototype requirements. The company workflow and approved evidence policy still need field validation; do not infer that it has approved this starter.

## Sources checked
- Official ITR-1 FAQ: https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/ITR1-FAQ
- Official ITR-4 FAQ: https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr%204-faqs
- Official AY 2026-27 downloads, schema, validations and utility: https://www.incometax.gov.in/iec/foportal/downloads
- Salaried individuals AY 2026-27 rules/slabs/cess: https://www.incometax.gov.in/iec/foportal/help/individual/return-applicable-1
- AY 2026-27 slab and rebate FAQ: https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr-2/itr-2-faqs
- Official Finance Act section 87A amendment: https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/section-20-111
- Official Budget 2026 FAQ, example for rebate marginal relief, same slab inputs: https://www.incometaxindia.gov.in/documents/20117/15766092/FAQs-Budget-2026.pdf (page 66)
- Income rounding 288A: https://www.incometaxindia.gov.in/hi/w/section-288a-58
- Amount payable/refund rounding 288B: https://www.incometaxindia.gov.in/hi/w/section-288b-58

The official FAQs list documents to keep ready as applicable and discuss reconciling AIS and Form 26AS with employer/deductor/bank. ITRs are annexure-less: the application is collecting evidence for preparation, NOT stating every document must be attached to the official return. Rules must be year-specific and validated against the notified form, validation document and offline utility. Some overview pages differ in descriptions of newer eligibility criteria; avoid relying on a general FAQ as the sole rule source. Prototype explicitly excludes house property, capital gains, foreign income, special-rate income and unresolved eligibility. Do not infer business credits are income. Do not assume missing evidence means zero.

## Proposed initial office evidence policy (CA approval required)
| Condition | Candidate evidence | Missing vs uncertain |
|---|---|---|
| Basic tax information | AIS or explicitly CA-approved alternative | Request information if missing; uncertain type or period -> CA review |
| Salary is disclosed | Form 16, or CA-approved complete salary summary | Request supporting evidence; check all employers and financial year |
| Interest is disclosed | Interest certificate or CA-approved interest summary; bank statement may support reconciliation | Request evidence; never sum all bank credits |
| Tax credits claimed | Form 26AS or CA-approved credit summary; Form 16 / 16A as cross-check | Request evidence and flag discrepancy, do not double count |
| ITR-4 with disclosed business/professional income | Turnover/receipts summary and relevant records approved by CA | Request summary; ask CA to determine applicable presumptive provision |
| Optional deduction/house property/etc. detected | Evidence conditional on regime and eligibility | Route out-of-scope cases to CA; never invent claim |
| Unknown income facts | Client clarification | Missing information, not zero |
| Invalid, protected, scanned, unknown, wrong-period, conflicting or low-confidence documents | OCR/retry or human review | CA task with specific page/field when available |

Do not automatically mark a document as valid just because a classifier finds the expected heading. A CA must verify extracted facts, applicability/period, and evidence adequacy. Later the workflow should track RECEIVED_UNVERIFIED, NEEDS_REVIEW, VERIFIED, MISSING, NOT_APPLICABLE and CA-approved alternative/rejected, with persistent state and idempotent notifications. Do not reveal PAN, Aadhaar, amounts or document text in notification previews.

## Tax preview implemented in starter
The narrow arithmetic example accepts already-computed ordinary taxable income for resident individuals using the new regime in AY 2026-27, up to INR 50 lakh; uses 4/8/12/16/20/24 lakh slab boundaries, rebate up to INR 60,000 at total taxable income up to INR 12 lakh, rebate marginal relief above INR 12 lakh where applicable, 4% cess. It does NOT compute taxable income from salary/business, standard deduction, deductions, tax credits, interest, late fees, refund or final ITR liabilities. Its final shown number is a rounded illustration before credits/interest, not official validation or filing advice. Validate against official utility and CA-verified cases before real use; unsupported cases must be blocked. The arithmetic tests are derived from published examples/slabs, not independently tested against the offline utility.

## Datasets and reuse research
- AgamiAI synthetic ITR PDF/JSON pairs: https://huggingface.co/datasets/AgamiAI/Indian-Income-Tax-Returns (200 records in published viewer; first two pages only; ITR-4/5/6, not ITR-1; simplified tax logic; Apache 2.0).
- AgamiAI synthetic bank statements: https://huggingface.co/datasets/AgamiAI/Indian-Bank-Statements (viewer had schema error; inspect source files).
- Native baseline: https://github.com/jsvine/pdfplumber (MIT).
- Layout parser: https://github.com/docling-project/docling (MIT code; separate model terms).
- OCR: https://github.com/PaddlePaddle/PaddleOCR (local parser; Apache 2.0 code; verify weights/runtime) and https://github.com/deepseek-ai/DeepSeek-OCR-2 (check code and model terms).
- Structured extraction: https://github.com/567-labs/instructor (MIT; verify local Ollama compatibility).
- Tax reference candidate: https://github.com/amrajacivil/taxcalcindia (MIT; creator cautions against relying on it for filing).
- Form 16 to ITR-1 reference: https://github.com/sushantdebnath/itr1-from-form16 (AY 2025-26, no license found; study only, not copy).
- Bank statement candidate: https://github.com/iharshlalakiya/statementparser (MIT; small repo; test).
- Broader CA reference: https://github.com/resilient-tech/india-compliance (GPL-3.0 and some paid GST API features); https://github.com/frappe/erpnext (GPL-3.0).
- RAG reference: https://github.com/infiniflow/ragflow (Apache-2.0; significant infrastructure; do not deploy whole stack for first prototype).
- PyMuPDF dual AGPL/commercial licensing: https://github.com/pymupdf/PyMuPDF/blob/main/README.md. Prefer pdfplumber for the native baseline while product license remains undecided.

## M1A verification and design decisions

- The notified AY 2026–27 forms describe a broader scope than the first implementation. ITR-1 includes certain house property and capital gains cases. ITR-4 has taxpayer types and regime questions that the current resident-individual triage cannot validate. Keep `finalization_allowed` false throughout M1A. The separate offline utility comparison belongs to M3. [CBDT Notification No. 45/2026](https://www.incometaxindia.gov.in/documents/d/guest/notification-no-45-2026-pdf)
- The ITR-1 FAQ confirms that returns are annexure-less. AIS, Form 16, interest certificates, Form 26AS, and turnover summaries are internal, conditional preparation evidence under the proposed office policy. Confirmation from a CA is required before a document counts. [Official ITR-1 FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/ITR1-FAQ), [official ITR-4 FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/itr%204-faqs)
- FastAPI/Starlette accept uploaded files in multipart requests and spool file data. The batch handler authenticates the principal and verifies case access before parsing the form, then applies both multipart limits and a bounded request body. The API explicitly disables FastAPI's OpenTelemetry tracing, metrics, logging and automatic exporter setup. [Multipart guidance](https://fastapi.tiangolo.com/tutorial/request-files/), [request body limits](https://fastapi.tiangolo.com/advanced/request-body-limits/), [FastAPI OpenTelemetry](https://fastapi.tiangolo.com/advanced/opentelemetry/)
- PostgreSQL serializes updates to the same case via a case row lock. SQLite enables foreign keys on every connection and uses a write transaction to serialize mutations. SQLAlchemy commits case, document, checklist snapshot, notification, and audit changes together. PostgreSQL connection errors fail startup instead of triggering an implicit database switch. [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#psycopg), [SQLAlchemy SQLite dialect](https://docs.sqlalchemy.org/en/20/dialects/sqlite.html#foreign-key-support), [PostgreSQL row locks](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS)
- pdfplumber and pdfminer.six extract native text locally. Type and period signals retain page numbers and character offsets into the stored text. Pages with no usable native text or a large embedded image raise an OCR requirement. This is a review heuristic. Table structure, geometry, reliable scan detection, amount extraction, and normalized financial fields are later work. [pdfplumber documentation and license](https://github.com/jsvine/pdfplumber)
- Runtime and test versions are pinned in `requirements.txt`. FastAPI, Pydantic, SQLAlchemy, pdfplumber and pdfminer.six use MIT licenses. Starlette, Uvicorn, and ReportLab use BSD licenses. Python Multipart uses Apache 2.0. Pillow uses MIT-CMU. Psycopg and its installed binary distribution use LGPL-3.0-only. The Windows build uses Psycopg's precompiled wheel as a dependency. The project imports these packages through their public interfaces. [Psycopg license and project](https://www.psycopg.org/download/), [binary install documentation](https://www.psycopg.org/psycopg3/docs/basic/install.html)

### AY 2026–27 public reference artifacts

The M1A research checked the notified form PDF through the official site and obtained the artifacts below from the Department's downloads page. The direct download of the notification PDF returned HTTP 403. Its published contents were accessible through the web reader. The utility archive was listed as a ZIP containing an MSI and was inspected without installation or execution. Downloaded artifacts are in the ignored local reference directory and the API has no runtime dependency on them. [Official downloads index](https://www.incometax.gov.in/iec/foportal/downloads)

| Artifact | SHA-256 |
| --- | --- |
| [ITR-1 schema v1.1](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-06/ITR-1_2026_Main_V1.1.json) | `6a0ef9f64065431879dcc724869d8455a640bcf11279d1818eb19f11448ce763` |
| [ITR-4 schema v1.1](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-07/ITR-4_2026_Main_V1.1.json) | `5e9af50083ad92faa684a02ae51693189b43df16b92c1da5a184026fc5cdc2ac` |
| [ITR-1 validation rules](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%201_Validation%20Rules_AY%202026-27.pdf) | `fd0e447af6c0a6ed43c29697722c4d469f42d5e7a0bad54e21bd4600803a100a` |
| [ITR-4 validation rules](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%204_Validation%20Rules_AY%202026-27.pdf) | `769a8f71aa22c4f9a9e052006e8423a78c4cb130d33088fcdfdeaca9aae126f4` |
| [Windows common offline utility v1.2.6](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-12/ITDe-Filing-2026-Setup-1.2.6.zip), listed 22 Dec 2026 | `c236b447ad4702f760337da24fc295d2c4c32db46f4bbe23b25928cdbee45874` |

At the end of M1A, testing used procedurally generated, fictional PDFs. Public dataset sampling, OCR inference, field accuracy benchmarks, full eligibility validation, reconciliation, and independent verification against the official utility were still pending. See the [M1A report](m1a.md) for the baseline.

## M1B document sources and design choices

- The fixture layouts use synthetic text and values. They cover Form 16 salary and deductions, Form 16A deductor and payment details, Form 26AS credits, and AIS reported amounts. These simplified templates exercise ingestion and field provenance. They do not establish legal coverage or official form compatibility. [CBDT Form 16](https://incometaxindia.gov.in/forms/income-tax%20rules/103120000000007849.pdf), [Rule 31 TDS certificates](https://wmstatic-prd.incometaxindia.gov.in/web/guest/w/rule-31-6), [AIS FAQ](https://www.incometax.gov.in/iec/foportal/sites/default/files/2022-07/Click%20Here_1.pdf), [Form 26AS tax credit workflow](https://www.incometax.gov.in/iec/foportal/help/how-to-manage-tax-credit-mismatch)
- The Hub catalogue lists digital and scanned layouts for both AgamiAI datasets. The sampler uses commit SHAs, checks the cards' synthetic status and Apache 2.0 license, and compares same-stem PDF and JSON files. Numeric token presence is a coarse check of what is visible on digital pages. It establishes neither field correspondence nor tax correctness. [AgamiAI ITR dataset](https://huggingface.co/datasets/AgamiAI/Indian-Income-Tax-Returns), [AgamiAI bank statement dataset](https://huggingface.co/datasets/AgamiAI/Indian-Bank-Statements)
- The selected page OCR provider is RapidOCR 3.10.1 with the bundled PP-OCRv6 models and ONNX Runtime 1.32.0 on CPU. RapidOCR is Apache 2.0 and ONNX Runtime is MIT. pdfplumber provides native text and ruled tables. pypdfium2 renders only pages routed to OCR. The image-only interface keeps model selection and document parsing independent. [RapidOCR installation and model packaging](https://github.com/RapidAI/RapidOCRDocs/blob/main/docs/install_usage/rapidocr/install.en.md), [RapidOCR license](https://github.com/RapidAI/RapidOCR), [ONNX Runtime](https://github.com/microsoft/onnxruntime)
- Conventional PaddleOCR uses Apache 2.0 software and the pinned official mobile detection and English recognition weights. Docling uses MIT software, Apache 2.0 Heron layout weights, and CDLA-Permissive-2.0 TableFormer weights. The two candidates run in separate environments with explicitly local model files. [PaddleOCR local pipeline](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/OCR.html), [mobile detection model](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det), [English recognition model](https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec), [Docling offline model setup](https://docling-project.github.io/docling/usage/advanced_options/), [TableFormer model terms](https://huggingface.co/docling-project/docling-models)
- The documented accelerated DeepSeek-OCR-2 setup uses Linux CUDA builds and FlashAttention, which this native Windows setup did not validate. Its model is Apache 2.0. The PaddleOCR-VL docs distinguish native direct inference from vLLM/SGLang/FastDeploy, which cannot run natively on Windows. A separate CPU feasibility path uses Transformers with prefetched Apache 2.0 weights. [DeepSeek project setup](https://github.com/deepseek-ai/DeepSeek-OCR-2), [DeepSeek model terms](https://huggingface.co/deepseek-ai/DeepSeek-OCR-2), [PaddleOCR-VL platform matrix](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PaddleOCR-VL.html), [PaddleOCR-VL Transformers API](https://huggingface.co/docs/transformers/main/model_doc/paddleocr_vl)
- Pydantic checks the evidence schema and structured review input. Instructor supports Pydantic-backed output on compatible Ollama models. Ollama was unavailable on PATH, so M1B uses locally parsed source evidence and deterministic validation. Engine scores serve solely as review signals and are not calibrated confidence. [Instructor with Ollama](https://python.useinstructor.com/examples/ollama/)

See the [M1B delivery and benchmark report](m1b.md) for measured results and the remaining limits.

## M2 reconciliation and local retrieval

- The AIS FAQ distinguishes reported information, modified values and taxpayer feedback. Form 26AS discrepancy guidance separates deduction records and tax payments. M2 preserves those source paths and reconciles only records with verified amounts and a compatible entity, year and scope. Equal amounts alone do not identify an event. [AIS FAQ](https://www.incometax.gov.in/iec/foportal/ais-faq), [Tax Credit Mismatch FAQ](https://www.incometax.gov.in/iec/foportal/help/e-filing-manage-tax-credit-mismatch-faq)
- The private and official indexes use separate tables. PostgreSQL full-text ranking and pgvector cosine distance run against a prefiltered candidate set. Case membership, source revision and model compatibility are SQL predicates. Reciprocal rank fusion combines the two rankings. [PostgreSQL 18 text-search functions](https://www.postgresql.org/docs/18/functions-textsearch.html), [pgvector](https://github.com/pgvector/pgvector)
- The local assistant uses Ollama's embedding and generation endpoints on numeric loopback. Generation selects authorized passage IDs. Exact financial answers use the reconciled snapshot or document fields and each identifies its evidence status. [Ollama embeddings](https://docs.ollama.com/api/embed), [Ollama generation](https://docs.ollama.com/api/generate), [Ollama local FAQ](https://docs.ollama.com/faq)
- Corpus source URLs and byte hashes are in the [curated AY 2026–27 manifest](knowledge-ay2026-27.json). The reviewed passages are explanatory summaries of official sources. Measured results, model revisions and remaining limits are in the [M2A reconciliation report](m2a.md) and [M2B delivery report](m2b.md).

## M3 statutory computation

- The prototype uses the Income-tax Act, 1961 for FY 2025–26, Notification 45/2026, Finance Act amendments and the AY-specific CBDT validation documents. The source register records the effective and retrieval dates, the corresponding rule, and the verification status. [AY 2026–27 statutory research](tax_rules.md)
- Exact computation reads the verified reconciliation snapshot and the CA declaration revision. The assistant cites the stored computation and statutory register without redoing the arithmetic. The independent calculations, official schema checks and utility comparison are recorded with their scope. [M3 validation](tax_validation.md)

## M4 return preparation

- The internal mapping uses Notification 45/2026, pinned AY 2026–27 Draft 4 schemas, CBDT validation rules and form instructions. It records the exact official paths of the populated subset. The offline workbook comparison exercises formula components from the synthetic internal exports. Full return compatibility remains a release gate. [M4 source register](return-sources-ay2026-27.json), [Field and schedule mapping](return_field_mapping.md), [M4 verification](m4b.md#verification)
