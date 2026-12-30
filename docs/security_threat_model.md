# Velora AI security threat model (M6B)

This model covers the integrated M1–M6A system at `b7e78d9`. It explains the ratings in `docs/production_readiness_audit.md`, where every F-xx finding is described, tested and given acceptance criteria. Threats are grouped by STRIDE category for each trust boundary. A threat is marked *mitigated* only when a test or a code path shows the control.

## System summary

- **Purpose:** a CA works on an ITR case for a taxpayer. The taxpayer (CLIENT) uploads evidence PDFs.
- **Processing:** the system extracts and OCRs fields. The CA confirms the fields, reconciles sources, approves a tax computation, prepares, approves and finalizes an internal return draft, and collects a taxpayer confirmation. Where every gate passes, it can generate an official ITR JSON file for the CA to file separately. That gate does not pass for any scenario today.
- **Assistant:** an optional read-only assistant answers CA questions from official sources and case passages through a local Ollama model.
- **Components:**
  - React frontend served by Vite.
  - FastAPI process containing the API, the PDF ingestion, an in-process OCR worker and migrations.
  - PostgreSQL (preferred; pgvector for RAG) or SQLite (development).
  - Local filesystem upload store.
  - Optional local Ollama.
  - Offline official schemas and utilities used only in tests and analysis.
- **Not present:** government portal integration, filing, e-verification, email or SMS, payment, any third-party service at runtime.

## Assets

| Asset | Where | Confidentiality | Integrity |
| --- | --- | --- | --- |
| Taxpayer identity (PAN, name, date of birth, address, bank) | `cases.facts`, structured fields, snapshots, audit details (F-05) | High | High |
| Evidence PDFs (Form 16, AIS, 26AS, bank statements) | `uploads/<case>/<doc>.pdf` (plaintext, F-04) | High | High: hashes bind decisions to revisions |
| Confirmed fields, reconciliation, computation, return draft, finalization | Append-only history tables | High | **Critical**: filing correctness and professional liability |
| Audit trail | `audit_events` (mutable, F-02) | Medium | **Critical**: accountability |
| Official export snapshots and capability registry | `official_exports`, `docs/official-export-capabilities-*.json` | High | **Critical**: prevents an unverified file from being filed |
| Bearer tokens | `VELORA_DEV_PRINCIPALS` environment; browser memory | High | High |
| Statutory rules and source register | `velora.tax_rules`, `docs/*-sources-*.json` | Public | **Critical**: the correctness of every computation |

## Actors

| Actor | Trust | Capabilities |
| --- | --- | --- |
| Assigned CA | Trusted for their own cases | All case reads and decisions, document download, assistant, export |
| Client (taxpayer) | Trusted for own case only; untrusted content | Upload, view readiness and summaries, confirm the finalized draft |
| Other CA or client | Untrusted for this case | Must learn nothing, not even whether the case exists (C1) |
| Malicious document author | Untrusted | Controls PDF bytes and text that reach the parser, OCR and RAG |
| Local machine user or malware | Outside the application's control | Can read the data directory and environment (F-04) |
| Network peer | Untrusted | Can reach the API only if it is bound beyond loopback (F-07) |
| Operator or database owner | Trusted today | Owns the schema and can disable the guards (F-03) |

## Trust boundaries

1. **Browser to API** (HTTP on loopback). Bearer authentication, then case authorization in `case_for`.
2. **API to untrusted file content.** Upload parsing in `pdf_ingest` and OCR in `ocr`, both in the API process.
3. **API to database and filesystem.** One role, one process, files outside the transaction.
4. **Case text to language model.** Retrieved passages are prompt input. The output is constrained to passage IDs.
5. **System to official export consumer.** A JSON file leaves the system and will be imported into the department's utility or portal by a human.
6. **Repository and environment to runtime.** Registry, registration, rules and principals load from files and the environment.

## Threats by boundary

### 1. Browser to API

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Spoofing | Guessing or reusing a bearer token | 32+ character tokens, digest comparison. No expiry, MFA or throttling. | Partly mitigated: F-01, F-06 |
| Spoofing | Exposure on the LAN, or DNS rebinding, if bound to `0.0.0.0` | Documented `--host 127.0.0.1` only | Open: F-07 |
| Tampering | Cross-site request forgery | Bearer header, no cookies, so no ambient credentials | Mitigated: C10 |
| Information disclosure | Cross-case reads or enumeration by another principal | `case_for` scopes by CA or client and returns 404 | Mitigated: C1 |
| Information disclosure | Client sees CA-only detail (source text, downloads, audit) | `require_ca`, client allowlist, minimized projections in `velora.workspace` | Mitigated: C1, C5 |
| Information disclosure | Error bodies echo PAN | Custom 422 handler | Mitigated: C4 |
| Information disclosure | Fingerprinting through `/health` and `/docs` | None | Open: F-09 |
| Information disclosure | Framing or clickjacking of the built frontend; referrer leakage | None | Open: F-08 |
| Elevation of privilege | Client performs CA decisions | `require_ca` on every mutation except upload and taxpayer confirmation | Mitigated: C1 |
| Repudiation | A CA denies approving | `actor_id` on every history row; audit row per event | Partly mitigated: F-02, F-15 |

### 2. Untrusted file content

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Tampering | A path in the file name writes outside the upload folder | Name is used for display only; storage path is the document ID | Mitigated: C3 |
| Denial of service | Oversized files or many pages | 15 MB per file, 40 MB per batch, 10 files, 100 pages, 20 OCR pages, text per page capped | Mitigated |
| Denial of service | Expensive but in-limit PDFs block request threads | None: 35 s per dense 100-page file, synchronous | Open: F-10 |
| Elevation of privilege | A parser or Pillow memory-safety bug triggered by a crafted PDF or image | Maintained libraries; one unreachable Pillow advisory | Accepted locally; isolate parsing for cloud (F-10, F-17) |
| Information disclosure | A stored PDF served as HTML (sniffing, XSS) | CA-only download, `nosniff`, attachment disposition | Mitigated: C5 |
| Spoofing | A forged document presented as genuine evidence | Out of scope for software. The CA confirms every field and the hashes bind the revision. | Accepted: professional review |

### 3. Database and filesystem

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Tampering | Rewriting approved computations, drafts or exports | Append-only triggers (C7); freshness rechecks (C6) | Mitigated against the application. Bypassable by the owner (F-03). |
| Tampering | Rewriting or deleting the audit trail | None | Open: F-02 |
| Tampering | A partial write leaves a file without a row, or a row without a file | Cleanup on in-transaction error | Partly mitigated: F-14 |
| Information disclosure | Theft of the disk, backup or data directory | None in the application | Open: F-04, F-14 |
| Information disclosure | PAN replicated into audit details | None | Open: F-05 |
| Denial of service | Concurrent migrations corrupt the schema | Advisory lock, transactional DDL | Mitigated: C11 |
| Denial of service | Loss of the machine or disk | None | Open: F-14 |

### 4. Case text to language model (RAG)

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Information disclosure | Retrieval of another case's, organization's or stale revision's passages | SQL checks the case, organization, revision, sha256 and model on every query | Mitigated: C8 |
| Information disclosure | A client retrieves CA-only case passages | Case search is CA-only | Mitigated: C8 |
| Tampering | Indirect prompt injection in a document changes the answer | Output limited to at most two enum passage IDs; answer is quoted stored text; flagged passages excluded | Mitigated by design. Detection is weak (F-12). |
| Elevation of privilege | The model triggers actions | The assistant has no tools and the route is read-only | Mitigated |
| Spoofing | The model endpoint is redirected to a remote host | `ollama_local` accepts numeric loopback origins only | Mitigated: C8 |

### 5. Official export consumer

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Tampering | An export generated from stale or unapproved data | Case gates, freshness and taxpayer confirmation; snapshot reverified on download | Mitigated: C9 |
| Spoofing | The export claims the official utility's identity or digest | Software identity refuses utility IDs; `Digest` is never imitated | Mitigated: C9 |
| Tampering | A scenario is enabled without a real utility round trip | Registry gate. Verification checks only that fields are non-empty, and the file is selectable by environment. | Partly mitigated: F-11 |
| Repudiation | Who generated which export, from which inputs | Append-only snapshot with provenance hashes; audit row | Mitigated, subject to F-02 |
| Elevation of privilege | Direct filing or submission | No filing or submission code exists | Mitigated (absence) |

### 6. Repository and environment

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| Tampering | A compromised Python dependency during install | Pinned versions without hashes | Open: F-17 |
| Tampering | A compromised npm dependency | Lockfile with sha512 integrity; 0 advisories | Mitigated |
| Tampering | Changes to the source register or rules | Source register changes become new approval inputs; `velora_qa` cross-checks independently | Mitigated |
| Information disclosure | Tokens or data committed to Git | Downloaded assets, databases and tokens are excluded by guidance and `.gitignore` | Mitigated by process |
| Elevation of privilege | Production started with development settings | `VELORA_DEV_MODE=1` required; non-loopback databases refused | Mitigated for local (C2). No production mode exists (F-16). |

## Abuse cases worth a regression test

These are covered by `tests/test_m6b_readiness.py`:

- An unrelated CA, client or anonymous caller sweeps every case route (C1).
- An upload named `..\..\..\escape.pdf` (C3).
- A rejected body containing a PAN (C4).
- A client tries to download a source PDF (C5).
- Raw `UPDATE` and `DELETE` on `audit_events` (F-02).
- 50 random bearer tokens (F-06).
- A request from `192.0.2.10` (F-07).
- A fabricated `VERIFIED` registry entry (F-11).
- Paraphrased and non-English injection text (F-12).
- Runtime role ownership of history tables (F-03).

## Changes in a hosted model

Moving to cloud changes four assumptions. Each becomes a new boundary:

1. **The network is hostile.** TLS, a gateway, rate limits and a trusted host list become mandatory (F-06, F-07, F-08).
2. **Many organizations share infrastructure.** Tenant isolation must extend from `case_for` to storage prefixes, keys and backups (F-04, F-14). It needs the same route-sweep test, run against tenants.
3. **Operators are not the CA.** Role separation (F-03), an immutable audit log (F-02), security event logs (F-15) and maker-checker (F-13) are needed so that operators and staff can be held accountable.
4. **Parsing untrusted files is a remote attack surface.** Parsing and OCR move to sandboxed workers with deadlines (F-10).

The design choices that keep their value in any deployment are:
- ID-constrained RAG;
- append-only decision history with freshness rechecks;
- the export gates;
- the refusal to imitate official identity.
