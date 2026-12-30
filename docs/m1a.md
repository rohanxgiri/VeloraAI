# M1A delivery

M1A provides the local FastAPI workflow from case creation through batch upload, evidence verification, readiness, and notification history. See the [README](../README.md) for installation, configuration, and an API walkthrough.

## Implemented

- Cases tie a configured client to the assigned CA, an assessment year, a target ITR form, and facts that may be unknown. Local bearer credentials enforce case membership and CA-only review, source and audit access.
- One batch accepts multiple PDFs. Native extraction records page text, classification and period signals, parser version, failure and OCR states. A matching document remains unverified until accepted or corrected by the CA. The system flags mixed types or periods, wrong periods, and explicit synthetic client reference conflicts. Duplicate bytes reuse the document record within the same case.
- The versioned office checklist uses profile facts and verified evidence. Missing evidence and unanswered facts produce persistent client and CA notifications. Document problems produce CA tasks. Accept, correct, reject, and profile updates recalculate readiness. Notification status and acknowledgment history and review decisions are auditable.
- PostgreSQL is the preferred database. SQLite requires an explicit development flag. Both persist cases, document metadata, native extraction, checklist findings, notifications, and audit events. PDFs with a valid header are stored in private case directories for controlled CA access.
- The starter CLI and arithmetic preview remain available independently. Fixture PDF generation makes the checked-in [CLI output](demo-output.json) reproducible.

## Partial and pending

| Area | M1A behavior and remaining work |
| --- | --- |
| PDF processing | Native headings, explicit AY/FY labels, and synthetic client reference markers drive intake. OCR-needed pages are escalated. OCR execution, full table and region extraction, financial field validation, data-set benchmarking, and PAN matching are pending. |
| Evidence and notifications | The checklist implements the proposed office policy and supports CA-approved alternatives. A CA attests to the type, client, period and adequacy. Changes and acknowledgments are persisted. Field-level evidence editing, reconciliation, and delivery outside the app are pending. |
| Access and storage | Local bearer credentials, case scoping, development schema bootstrap, and local storage are implemented. Production identity, authorization, migrations, background processing, file sandboxing, and retention are pending. An interrupted transaction at commit time can leave an unreachable local file for later cleanup. |
| ITR scope | AY 2026–27 ITR-1 and ITR-4 case intake is implemented. ITR-4 uses a preliminary CA-supplied eligibility fact. Statutory eligibility, presumptive section and regime checks, computation, official utility parity, and drafting/export remain pending. Finalization is blocked even when evidence is ready. |
| Later stages | M1B is public synthetic dataset sampling and measured local OCR benchmarking. RAG, computation, reporting, and the frontend remain later milestones. |

## Verification

| Check | Observed result |
| --- | --- |
| Starter baseline `python -m unittest discover -s tests -v` | 12 passed before changes. |
| Starter baseline `python demo.py` | Recognized Form 16, marked the unknown PDF for review, reported the missing items, and produced the separate ₹10,400 arithmetic preview. |
| Final suite, SQLite development fallback | 21 passed, including 9 API integration tests. |
| Final suite, isolated PostgreSQL 18.4 | The same 21 passed using `VELORA_TEST_POSTGRES_URL`. The existing Windows service was left untouched. |
| Live Uvicorn with PostgreSQL | Created a case over HTTP, uploaded five PDFs in a single request, checked duplicate and OCR fallback outcomes, verified salary as the CA, and read the resolved notification and blocked readiness. Confirmed all four tables in PostgreSQL. |
| Live Uvicorn with SQLite | Ran the README PowerShell workflow against the explicit SQLite fallback. Case creation, multipart upload, review, readiness, and notification queries passed. |
| Final CLI and fixtures | The deterministic CLI demo reproduced the saved result. Generated all ten synthetic PDF fixtures. |
| Dependencies and bytecode | A fresh virtual environment installed the pinned requirements and passed all 21 SQLite tests. `uv pip check` and `python -m compileall -q velora tests` completed successfully. |

The API tests cover successful upload and native page provenance, missing and unknown facts, unknown and damaged PDFs, encrypted files, scans and partially readable files, mixed and wrong periods, duplicate concurrency, CA acceptance/correction/rejection, stale reviews, case and recipient isolation, limits, persistence after restart, and readiness blocking.

## Local environment

Verification used Windows, CPython 3.12.14, and uv 0.12.5. Python was available via uv even though the default `python` command was absent from PATH. The machine reported about 32 GiB available to the OS and about 218 GiB free on C:. The RTX 3070 Laptop GPU reported 8 GiB VRAM, NVIDIA driver 621.47 and CUDA driver capability 13.5. The CUDA compiler, Ollama, and Docker commands were unavailable on PATH. WSL listing failed in the sandbox session. No GPU inference or system software changes were needed for M1A.

## Changed files

- `velora/api.py`, `velora/api_models.py`, `velora/db.py`, and `velora/workflow.py` implement the API, database, and review workflow.
- `velora/core.py`, `velora/pdf_ingest.py`, `velora/synthetic.py`, `demo.py`, and `docs/demo-output.json` cover shared policy, local extraction, fixtures and the CLI example.
- `tests/test_api.py`, `requirements.txt`, `.gitignore`, `AGENTS.md`, `README.md`, and `docs/research.md` cover verification, setup, guidance and research.
