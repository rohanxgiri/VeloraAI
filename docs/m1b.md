# M1B delivery and benchmark report

M1B adds working local OCR and financial field review to the existing FastAPI evidence workflow. The [API walkthrough](../README.md) covers installation, OCR configuration, and CA review requests. [Research notes](research.md) record the official structures, libraries, and licenses.

## Implemented

- Native extraction runs first on each page. The optional RapidOCR worker handles unreadable or image-heavy pages. Mixed PDFs keep their digital page results. Page outcomes include method, text, time, parser and model versions, warnings, native table cells where available, and source coordinates. Incomplete extraction remains explicit and blocks document approval.
- The backend stores OCR state and a recoverable lease in the existing case-scoped document record. A worker processes one document at a time, with up to 20 OCR pages per document and two attempts. Slow OCR runs after the upload response. Retries reuse the document ID and review notification. Existing M1A database tables and routes remain usable.
- Pydantic field schemas cover Forms 16, 16A and 26AS, AIS, interest certificates, bank statements, prior returns, and turnover summaries. Document-specific labels select plausible fields. Values have normalized strings, source page and quote, regions when available, validation state, and separate CA verification status. Missing or ambiguous values stay null.
- The CA can inspect sources, confirm, correct or reject fields, and reclassify documents. Corrections and reasons appear in the audit log. A field change invalidates an existing document approval. A reviewed assessment or financial year that conflicts with the case blocks approval. Approval recalculates the evidence checklist and can resolve the original notifications. Finalization stays blocked.
- The fixture generator provides digital, scanned, mixed, rotated, and low-quality variants for the seven requested document families. Field values and page text are explicit in the manifests. Prior return and unknown documents serve as digital classification controls.

## Public synthetic data

The sampler read the Hugging Face Hub revision metadata and paired PDF and JSON assets by directory and stem. Both pinned repositories label their data synthetic and Apache 2.0. The sample takes the first, quartile, and last records in each of six families. The [download and inspection manifest](benchmarks/m1b-datasets.json) records every mapping, file hash, page profile, annotation path, and checked inconsistency.

| Repository | Pinned revision | Catalogue and sample | Sample bytes |
| --- | --- | --- | ---: |
| [AgamiAI Indian Income Tax Returns](https://huggingface.co/datasets/AgamiAI/Indian-Income-Tax-Returns) | `5a24f1ef753fa6ae29b28afd7919ebddc5fd4c23` | 200 catalogue pairs. Sampled 10 pairs, consisting of five digital and five scanned. All PDFs contain two pages. | 9,289,328 |
| [AgamiAI Indian Bank Statements](https://huggingface.co/datasets/AgamiAI/Indian-Bank-Statements) | `e921370fcd61cdeeb25a55fa34e476dfabf18be8` | 400 catalogue pairs. Sampled 20 pairs across two digital and two scanned layouts. All PDFs contain six pages. | 67,452,594 |

The 30 pairs use 76,741,922 bytes and contain 140 PDF pages, with 70 native-text pages and 70 image-only pages. All selected assets downloaded and all catalogue stems had both files. Ten scanned bank PDFs exceeded the initial 5 MiB cap. The repository reports them at roughly 5.5 to 8.1 MB, so the sampler now limits each asset to 10 MiB. Both digital and scanned versions share the same annotation bytes at all 15 matching sampled stems. A future model evaluation should split by logical record before separating variants.

The ITR annotations identify two sampled ITR-4, four ITR-5 and four ITR-6 files including their scan twins. The digital templates mention multiple form numbers in their text. The corpus gives examples of identifiers, filing metadata, and synthesized income, tax and interest values, and omits ITR-1 as a labelled document family. Bank JSON supplies bank and account metadata, balances and transactions. The opening balance did not appear as an exact numeric token on five of ten digital bank PDFs, while the closing balance token appeared on all ten. Numerical token presence cannot establish the meaning of a printed amount. These annotations were inspected as source metadata and excluded from the held-out accuracy denominator.

One local probe per public family processed all 28 pages across six PDFs. Both prior returns and both digital bank layouts classified correctly. The two scanned bank layouts produced OCR text but stayed `UNKNOWN`. The bank probes yielded no field candidates, reflecting the difference between their watermarked layouts and the explicit labels used by the current extractor. Digital bank classification required an account statement heading corroborated by bank and transaction ledger markers.

## Measured evaluation

The generated evaluation split uses 37 PDFs and 44 pages. It has values distinct from the development split while sharing its template families. It measures early template performance and does not establish accuracy on real filings or unfamiliar layouts. The 235 expected fields are explicitly printed in the fixtures. The 92 critical numeric fields are a subset. OCR character error uses edit distance on case-folded, whitespace-normalized reference text for 28 image-only pages. Table accuracy matches expected cells by row and column and counts an absent table as missing.

| Metric | Native only | Native with RapidOCR CPU |
| --- | ---: | ---: |
| Exact document classification | 16 / 37 | 37 / 37 |
| Exact visible fields | 72 / 235 | 230 / 235 |
| Missing visible fields | 163 / 235 (69.4%) | 5 / 235 (2.1%) |
| Incorrect emitted critical numbers | 0 | 0 |
| Missing critical numbers | 72 / 92 | 1 / 92 |
| Pages processed | 16 / 44 | 44 / 44 |
| OCR character errors | 5,813 / 5,813 without OCR | 450 / 5,813 (7.7%) |
| Exact table cells | 12 / 60 | 12 / 60 |
| Median / p95 processing time per page | 0.69 / 5.48 ms | 962.02 / 3,037.47 ms |
| Peak sampled process RSS | 48.9 MiB | 686.7 MiB |
| GPU 0 used memory at start / peak | 1,447 / 1,447 MiB | 1,427 / 1,508 MiB |
| Documents sent for exception review | 29 / 37 | 1 / 37 |
| Documents requiring human approval | 37 / 37 | 37 / 37 |

RapidOCR's five missing fields all came from low-quality images. They were one taxable salary and four financial years. Rotated images accounted for 370 character errors, even though the tested field labels and values were recovered. OCR does not reconstruct tables in the selected provider. The full [native](benchmarks/m1b-native.json) and [RapidOCR](benchmarks/m1b-rapidocr.json) results include breakdowns by variant and document. Timing covers page processing on this laptop. The native-only timing includes cheap flags for skipped image pages. GPU memory samples are device-wide, include other applications, and do not measure per-process VRAM allocation.

### Candidate runs

- **Conventional PaddleOCR 3.8.0 with PaddlePaddle 3.3.1 CPU** used official mobile models and returned text on all six pages in a five-document subset. The clean interest scan matched all 192 reference characters in 5.39 s. The rotated AIS had 153 errors in 191 characters with the orientation stage disabled. The two-page bank statement took 11.72 s. Peak sampled RSS was 524.5 MiB. An isolated Paddle import initially hit a Windows sandbox denial on its default dataset cache. A scoped initialization created the required cache, after which inference ran with local model paths. [Measured output](benchmarks/m1b-paddle.json)
- **Docling 2.159.2 with CPU PyTorch, Heron, TableFormer and RapidOCR** returned text on five of the same six pages. It recovered 12 of 12 cells in the scanned bank table in 5.94 s for the two-page document, recovered the rotated AIS text, and returned no text on the low-quality turnover page. The clean interest scan took 2.64 s. Peak sampled RSS was 1,474.4 MiB. The prefetched layout and table artifacts occupied about 701 MB. [Measured output](benchmarks/m1b-docling.json)
- **PaddleOCR-VL-1.5 with Transformers 5.27.1 and CPU PyTorch** ran locally on the printed region of one held-out interest certificate. The first attempt was stopped after 323 s without a completed result. A second pass with an 80-token cap and a 75 s soft generation limit returned partial text in 115.49 s wall time, with 127 character errors against 192 reference characters and 4,245.7 MiB peak sampled RSS. Wall time includes preparation and can exceed the soft generation limit. This was a cropped-page feasibility run. [Measured output](benchmarks/m1b-paddle-vl.json)
- **DeepSeek-OCR-2** was reviewed against its published Linux CUDA/vLLM and FlashAttention instructions. The local GPU has 8 GiB VRAM, there is no validated Linux container runtime in this workspace, and the model was not installed or benchmarked. No inference or out-of-memory outcome was observed for it.

## Reproduce

In the primary virtual environment, install `requirements-ocr.txt` and run these commands from the repository root. The dataset download contacts the Hub solely to obtain publicly labelled synthetic documents. The second command verifies cached hashes and runs entirely local probes.

```powershell
$python = '.venv/Scripts/python.exe'
& $python -m velora.datasets .velora-dev/m1b-datasets
& $python -m velora.datasets .velora-dev/m1b-datasets --inspect-only --probe rapidocr
& $python -m velora.evaluation_fixtures .velora-dev/m1b-development --split development
& $python -m velora.evaluation_fixtures .velora-dev/m1b-evaluation --split evaluation
& $python -m velora.benchmark .velora-dev/m1b-evaluation --provider native --output .velora-dev/native.json
& $python -m velora.benchmark .velora-dev/m1b-evaluation --provider rapidocr --output .velora-dev/rapidocr.json
```

For the optional candidate harness, install each package set in its own virtual environment with Python 3.12 and the primary OCR requirements. Use a CPU PyTorch wheel for Docling. Prefetch the exact Paddle detector `0d63e78e2b680928f6b1747d76a08db6e645efb7` and English recognizer `267c36e24c331595590fe7bd72bde2436fd286f2` into named subdirectories under the Paddle models directory. Use `docling-tools models download --output-dir <local-dir> layout tableformer` for Docling. The run used Heron `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` and TableFormer `fc0f2d45e2218ea24bce5045f58a389aed16dc23`. Keep cache directories local and use `HF_HOME` and `PADDLE_PDX_CACHE_HOME` for the optional package stacks.

The PaddleOCR-VL run reused the isolated CPU PyTorch/Transformers environment with the 1.92 GB safetensors checkpoint from [PaddleOCR-VL-1.5 revision `c58f4eb0888f3eef2be7a5e9b093476b27f4af51`](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.5/tree/c58f4eb0888f3eef2be7a5e9b093476b27f4af51). Fetch that revision's checkpoint, tokenizer, processor and config files into the models directory before running. The harness loads only local artifacts with the built-in Transformers model implementation.

```powershell
& $paddlePython -m velora.candidates .velora-dev/m1b-evaluation --candidate paddle --models .velora-dev/m1b-paddle-models --output .velora-dev/paddle.json
& $doclingPython -m velora.candidates .velora-dev/m1b-evaluation --candidate docling --models .velora-dev/m1b-docling-models --output .velora-dev/docling.json
& $doclingPython -m velora.candidates .velora-dev/m1b-evaluation --candidate paddle-vl --models .velora-dev/m1b-paddle-vl-model --output .velora-dev/paddle-vl.json
```

## Verification and remaining work

- The pre-change M1A suite passed all 21 tests. The expanded suite passed all 26 tests on SQLite and isolated PostgreSQL 18.4. The two runs included actual RapidOCR inference on scanned and mixed PDFs and a separate mocked provider failure test. Tests cover persisted field sources, audited corrections, stale revisions, blocked evidence, assigned participants, and retry notification deduplication. The starter CLI demo reproduced its stored output. A live Uvicorn and PostgreSQL smoke test also verified OCR queuing and completion, client denial on the field review route, CA evidence confirmation, and notification resolution.
- The selected extractor handles explicit field labels and narrow formats. It does not resolve complex table layouts, infer years from arbitrary bank statement date ranges, combine multiple employers or transactions, or match a real PAN to a client record. Human review must validate source identity and adequacy. A stronger public benchmark needs independently checked annotations and additional layout families.
- The local worker has bounded concurrency and retries. A restart can recover a running job after its ten-minute lease expires. There is no hard cancellation deadline inside a running OCR model call. Multi-worker orchestration, retention, production account management, and broader reconciliation are later work.
- The laptop ran Windows with Python 3.12.14, about 32 GiB installed RAM, approximately 217 GiB free initially, and an RTX 3070 Laptop GPU with 8 GiB VRAM. The driver reported CUDA capability 13.5 and about 6.3 GiB free VRAM at the initial check. No CUDA compiler, Docker or Ollama command was found on PATH. All measured model runs used CPU. Instructor's Ollama integration was evaluated from its docs, with no local model inference in the structured extraction path.
- RAG, final tax computation, filing, and frontend work remain outside the milestone. The reported numbers measure document processing only.
