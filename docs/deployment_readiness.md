# Velora AI deployment readiness (M6B)

This document compares the current local-first deployment with a future hosted deployment. It also lists, in order, the changes needed before either model may hold real taxpayer data. Finding IDs refer to `docs/production_readiness_audit.md`.

## Current local-first deployment

| Aspect | Today |
| --- | --- |
| Process | One `uvicorn` process: `python -m uvicorn velora.api:app --host 127.0.0.1 --no-proxy-headers` |
| Mode | `VELORA_DEV_MODE=1` is required; anything else refuses to start |
| Identity | Static principals in `VELORA_DEV_PRINCIPALS` (F-01) |
| Database | Loopback PostgreSQL (preferred) or SQLite with `VELORA_DEV_SQLITE=1` |
| Migrations | Alembic at startup, using the runtime role, under an advisory lock (F-03) |
| Files | `VELORA_DATA_DIR/uploads/<case>/<document>.pdf`, plaintext (F-04) |
| OCR | Optional RapidOCR (`VELORA_OCR_PROVIDER=rapidocr`), one in-process worker, bounded retries |
| PDF parsing | Synchronous in the upload request (F-10) |
| Knowledge search | Optional (`VELORA_ENABLE_RAG=1`, PostgreSQL with pgvector, loopback Ollama) |
| Frontend | Vite dev server or preview, which proxies same-origin to the loopback API |
| Official export | Disabled for every scenario by the capability registry |
| Backup | None (F-14) |
| Monitoring | Uvicorn access log only (F-15) |

This is appropriate for development and demonstration with synthetic data on one machine. The startup guards (C2) stop it from accidentally pointing at a remote database. It is not protected against an operator binding it to a public interface (F-07).

### Minimum changes for real data on a single workstation

Real data on one machine is a smaller step than cloud, but it is still a change of risk. Close these first:

1. **F-02:** make `audit_events` append-only.
2. **F-05:** remove the full PAN from audit details.
3. **F-04:** put the data directory on an encrypted volume (BitLocker), limit it with Windows ACLs to the service account, and write down a retention and deletion policy.
4. **F-14:** add a scripted backup and a verified restore drill, and back up to encrypted media.
5. **F-13:** record whether the practice is `SINGLE_CA` or uses maker-checker.
6. **F-07:** enforce loopback peers and trusted hosts in the application.
7. **F-10:** move parsing off the request path, or at least enforce a deadline.
8. Replace "development mode" with a named **local production mode**. It should refuse SQLite, refuse static development principals unless their source is the OS credential store, and disable `/docs` (F-09).

## Hosted target architecture

```
browser ──TLS──▶ gateway / WAF (rate limits, host allow-list, security headers, OIDC)
                    │
                    ├──▶ static frontend (CSP, HSTS)
                    └──▶ API service (stateless, N replicas, runtime DB role)
                              │            │
                              │            └──▶ object storage (KMS, per-tenant prefix, versioned)
                              ▼
                       managed PostgreSQL (encrypted, PITR, pgvector)
                              ▲
                       job queue ◀── parse/OCR workers (sandboxed, CPU/memory limits, deadlines)
                              ▲
                       migration job (owner role, run once per release)
                       assistant model service (private network only, optional)
```

### Changes required, by component

| Component | Change | Findings |
| --- | --- | --- |
| Identity | OIDC with MFA for CAs. Short-lived tokens. Organization and role mapping in the database. Client invitation flow. | F-01 |
| Edge | TLS 1.2+, HSTS, gateway rate limits, trusted host list, request size limits matching the API limits, security headers | F-06, F-07, F-08 |
| API | Stateless (no local files). Production mode that refuses development settings. `/health` liveness and authenticated diagnostics. `/docs` disabled. | F-09, F-16 |
| Database | Managed PostgreSQL with encryption and point-in-time recovery. Separate migration owner role and runtime role. Startup check on role ownership. Audit log append-only and hash-chained. | F-02, F-03, F-14 |
| Storage | Object-storage adapter behind `store_pdf` and the file read path, using KMS envelope encryption and per-tenant prefixes. Orphan verifier. | F-04, F-14 |
| Workers | Parsing and OCR move to queue workers with deadlines, memory limits and no network access. The current single-worker lease design extends to N workers only after a review of lease contention. | F-10 |
| RAG | The model service runs on a private network. `ollama_local`'s loopback restriction must be replaced by an explicit allowlisted internal endpoint with mutual authentication, not removed. | F-12 |
| Export | The registry and evidence are pinned by digest in the release. There is no environment override in production. | F-11 |
| Secrets | Principals, database credentials and keys come from a secrets manager, never from `.env` files. | F-01 |
| Observability | Structured security events go to an append-only sink, with alerts on bursts of 401, 404 and 429 responses and on export generation. No PAN, tokens or document text in logs. | F-15 |
| Supply chain | Hash-pinned Python locks with `--require-hashes`. Scheduled pip-audit and OSV runs. Signed container images. | F-17 |
| Data governance | Retention schedule, audited purge, tenant export on termination, and data processing terms. Data residency in India should be confirmed with counsel. | F-04 |

## Resource sizing

Measured on 2026-12-31 by `scripts/benchmark_m6b_resources.py` and recorded in `docs/benchmarks/m6b-resources.json`. The host was Windows, Python 3.12.14 and AMD 16 logical CPUs. Each figure is native extraction in a single thread.

| Input | Size | Time | Process peak working set |
| --- | --- | --- | --- |
| 1-page certificate | 6.5 KB | 0.10 s | 57.5 MiB |
| 10 dense-text pages | 182 KB | 3.38 s | 78.4 MiB |
| 100 dense-text pages (page limit) | 1.8 MB | 35.23 s | 88.0 MiB |
| 101 pages (refused) | 104 KB | 0.03 s | n/a |
| 100 light-text pages | 169 KB | 2.17 s | 88.0 MiB |

What the measurements show:

- Parsing time grows with text density and page count, not with file size.
- A worst-case batch of 10 dense 100-page files takes about 6 minutes of one CPU core.
- Memory is modest. The process stayed under 100 MiB in all cases.
- Ordinary tax evidence (1–10 pages) is parsed in seconds.

Two figures were not measured in M6B and should be measured before sizing hosted workers:

- the OCR path, with RapidOCR at 20 pages;
- RAG embedding and model memory.

Suggested starting points, to be validated under load:

| Role | Local workstation | Hosted pilot (per tenant group) |
| --- | --- | --- |
| API | Shares the workstation; 2 cores and 2 GB free are comfortable | 2 replicas × 1 vCPU / 1 GiB (parsing removed from the request path) |
| Parse and OCR worker | In-process today | 2+ workers × 2 vCPU / 2 GiB, 120 s deadline per document |
| PostgreSQL | Local PostgreSQL 18 | Managed, 2 vCPU / 4 GiB, PITR at least 7 days |
| Storage | Local disk | Object storage; size about the number of documents × the average PDF size, plus versions |
| Assistant model | Optional local Ollama | Optional; a separate private service sized for the chosen model |

## Backup and recovery

The database and the upload store must be restorable to a consistent state. The database refers to files by document ID and checks their sha256 on download and export.

1. Take a database backup first: `pg_dump --format=custom` for PostgreSQL, or the SQLite online backup API, never a file copy of a live SQLite database.
2. Then snapshot `uploads/`. Files are written before the transaction commits, so a file snapshot taken after the database backup contains every file the database references. Extra files are orphans and are harmless.
3. Encrypt backups and store them away from the workstation.
4. On restore, run a verifier. It should check that every `documents` row has a file whose sha256 matches, and report orphans. This verifier does not exist yet (F-14).
5. After restore, re-verify official export snapshots through the existing download check. Freshness checks then mark anything stale as stale, so restored approvals are not trusted blindly.

Proposed targets for a hosted pilot: RPO 15 minutes (point-in-time recovery) and RTO 4 hours. Run a restore drill every release.

## Migrations

- **Today:** additive Alembic revisions at startup, `001 → 003 → 004 → 005 → 006_m5a_workspace → 007_m6a_official_export`, with `002_m2_knowledge` applied only when RAG is enabled. Startup holds an advisory lock and uses transactional DDL. This is safe for one process.
- **Hosted:** run migrations as a separate release job with the owner role. API replicas then check the revision and refuse to start if the schema is behind. This avoids every replica attempting DDL and keeps DDL rights out of the runtime role (F-03).
- **Coordination warning:** the uncommitted M5C work in the primary checkout carries its own migration file, `006_m6a_official_export.py`. Its relationship to the committed `007_m6a_official_export` merge revision must be settled during integration. Do not ship two revisions that create the same tables.

## Exit criteria for a hosted pilot

All of the following must be true:

1. Every Blocker and High item for cloud in the audit is closed, and its `expectedFailure` marker removed with the test passing. F-03 must pass against the hosted role layout.
2. The C1 route sweep passes against IdP-issued tokens across two tenants.
3. A restore drill from backup passes the file verifier and export re-verification.
4. An external penetration test of the deployed pilot shows no High findings open.
5. Dependency audits are clean or have documented unreachable exceptions, and installs use hashes.
6. Security events are visible in the monitoring sink, and a burst of failed authentication raises an alert.
7. Official export stays disabled unless a scenario has a recorded, digest-bound utility round trip (F-11), performed in an isolated environment as required by `docs/m6a_utility_roundtrip.md`.
8. No filing or submission capability has been added.
