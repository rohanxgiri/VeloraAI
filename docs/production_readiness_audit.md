# Velora AI production readiness audit (M6B)

**Scope.** This audit covers the integrated M1–M6A implementation at commit `b7e78d9` on branch `m6b-production-readiness`. That commit is the M6A offline-verification commit, which descends from `main` at `15b2745`. Uncommitted M5B and M5C work in the primary checkout was not reviewed or changed.

**Method.**
- Code reading of the API, workflow, migration, ingestion, RAG and export modules.
- Independent regression tests in `tests/test_m6b_readiness.py`.
- A resource benchmark (`scripts/benchmark_m6b_resources.py`).
- Dependency audits (`pip-audit` and `scripts/audit_frontend_lockfile.py`).

All data was synthetic. Tests ran against temporary SQLite directories and one disposable local PostgreSQL 18 cluster. No real database, government service or portal was contacted. The only external calls were dependency advisory lookups, which sent package names and versions.

**Verdict.**

| Deployment | Status |
| --- | --- |
| Local-first, synthetic data, single CA workstation (current design) | Fit for its stated purpose. The safeguards that matter for that purpose hold under test. |
| Local-first with real taxpayer data | **Not ready.** F-02, F-04, F-05, F-13 and F-14 must be closed first. |
| Hosted or cloud deployment | **Not ready.** All Blocker and High items for cloud must be closed first. The design assumes one trusted machine. |

Official ITR export stays disabled for every scenario. The registry records the utility round trip as `NOT_PERFORMED`. M6B did not continue the round trip, because the isolated Windows environment required by the M6A verification brief is still unavailable.

## Severity scale

Each finding has two ratings. The first applies to the current local-first, synthetic-data deployment. The second applies to a hosted deployment that holds real taxpayer data.

| Rating | Meaning |
| --- | --- |
| Blocker | Must be fixed before that deployment model may hold real data. |
| High | Exploitable or likely to cause loss of integrity or confidentiality. Fix before release. |
| Medium | Weakens defence in depth or recoverability. Fix in the release plan. |
| Low | Hardening or disclosure with limited impact. |

## Summary of findings

| ID | Area | Finding | Local | Cloud | Regression test |
| --- | --- | --- | --- | --- | --- |
| F-01 | Authentication | Static development bearer tokens only. No identity provider, expiry, revocation, MFA or session management. | Medium | Blocker | Configuration; none |
| F-02 | Immutable history | `audit_events` is not append-only. The application connection can rewrite or delete it. | High | High | `test_f02_…` |
| F-03 | Migrations, database roles | The runtime role runs migrations and owns every table, so it can drop the append-only triggers. | Medium | High | `test_f03_…` (PostgreSQL) |
| F-04 | Document storage | PDFs, the SQLite file and JSON columns containing PAN are stored unencrypted. No retention or deletion policy. | Medium | Blocker | `test_f04_…` |
| F-05 | Logging, sensitive data | The full PAN and profile facts are copied into audit details by `CASE_CREATED` and `PROFILE_UPDATED`. | Medium | High | `test_f05_…` |
| F-06 | API security | No rate limiting or lockout on bearer authentication. | Low | High | `test_f06_…` |
| F-07 | Deployment configuration | The application does not restrict itself to loopback clients or a trusted `Host`. Tokens travel over plain HTTP if it is bound elsewhere. | Medium | High | `test_f07_…` |
| F-08 | API security | Missing baseline security headers (CSP `frame-ancestors`, `Referrer-Policy`, `nosniff` on JSON). No production static hosting configuration. | Low | Medium | `test_f08_…` |
| F-09 | API security | Unauthenticated `/health` discloses the OCR engine, knowledge model and database type. `/docs` and `/openapi.json` are public. | Low | Low | `test_f09_…` |
| F-10 | File upload, performance | PDFs are parsed synchronously in the request with no deadline: 35 s for a dense 100-page file, up to 10 files per batch. Clients can upload. | Medium | High | `test_f10_…` |
| F-11 | Official export gates | The capability registry and software registration are trusted from files the environment chooses. `evidence_sha256` is checked only for being non-empty. | Medium | Medium | `test_f11_…` |
| F-12 | RAG | The prompt-injection filter matches fixed English phrases only. ID-constrained passage selection limits the impact. | Low | Low | `test_f12_…` |
| F-13 | Approval workflow | No maker-checker separation. One assigned CA prepares, approves and finalizes. | Medium | High | Product decision; none |
| F-14 | Backup and recovery | No backup, restore or retention procedure. A failed commit can leave an orphaned PDF. | Medium | Blocker | Procedure; none |
| F-15 | Logging | No security event logging or monitoring. Failed authentication is not recorded. | Low | High | Configuration; none |
| F-16 | Deployment configuration | No deployment artifacts: container, TLS, secrets manager, managed storage or separate worker. Migrations run at startup. | Low | Blocker | Not applicable |
| F-17 | Dependencies | Python requirements are not hash-pinned. Pillow 13.0.0 has one advisory with no fix, and Velora does not reach it. | Low | Medium | Evidence file |

The open-finding tests assert the *corrected* behaviour and are marked `unittest.expectedFailure`. A fix makes the test pass unexpectedly, and the suite then reports that until the marker is removed. Each test was checked with its marker removed: it fails on its assertion, not on an error, so it tests the control and not the harness.

Reproduce all of them:

```
python -m unittest tests.test_m6b_readiness -v
VELORA_TEST_POSTGRES_URL=postgresql+psycopg://<role>@127.0.0.1:<port>/<db> python -m unittest tests.test_m6b_readiness -v
```

On 2026-12-31 the results were:
- SQLite: 17 tests run, OK, 1 skipped (F-03, which needs PostgreSQL), 10 expected failures.
- PostgreSQL: 17 tests run, OK, 11 expected failures.

## Controls verified

These controls were tested and hold. The tests in `VerifiedControls` should stay green.

| ID | Control | Evidence |
| --- | --- | --- |
| C1 | Case isolation | `test_every_case_route_denies_unrelated_principals` sweeps every `/cases/{case_id}` route in the OpenAPI document. It covers the unrelated CA, the unrelated client and an anonymous caller, in more than 100 checks. No response is 2xx, and none contains the case ID or the synthetic PAN. `case_for` returns 404, not 403, so it does not reveal that a case exists. |
| C2 | Startup guards | `test_startup_refuses_non_development_mode_and_remote_databases`. Without `VELORA_DEV_MODE=1`, startup fails. A non-loopback PostgreSQL host, or a `host`, `hostaddr` or `service` query override, is refused. |
| C3 | Upload path safety | `test_upload_names_cannot_choose_the_storage_path`. A name such as `..\..\..\escape.pdf` is reduced to its last segment for display. The file is stored as `uploads/<case_id>/<document_id>.pdf` under the data directory. |
| C4 | Validation responses | `test_validation_errors_do_not_echo_submitted_values`. The 422 handler omits the submitted input, so a PAN in a rejected body is not echoed. |
| C5 | File download | `test_document_files_are_ca_only_and_not_sniffable`. Clients cannot download source PDFs. CA downloads carry `nosniff` and `no-store`. |
| C6 | Approval invalidation | The existing suites (`test_m4c*`, `test_return*`, `test_m6a`, `velora_qa`) show that a new document revision, reconciliation, declaration or source-register change makes approvals stale. Freshness is rechecked on read, review and download. Finalized drafts and export snapshots are immutable. |
| C7 | Append-only history tables | Migrations 005 and 007 add `BEFORE UPDATE OR DELETE` triggers to the 15 financial, tax, return and export history tables, on both PostgreSQL and SQLite. F-02 and F-03 are the gaps. |
| C8 | RAG retrieval scope | `velora.knowledge` checks the case, organization, current document revision, sha256 and model in SQL on every query. Case passages are CA-only. Suspicious passages are excluded from assistant answers. The Ollama selector may return at most two passage IDs from an enum of the shortlist. Answers quote stored text rather than generated text. `ollama_local` accepts numeric loopback origins only. |
| C9 | Export gates | Export is blocked unless every case and global gate passes. The registry marks every scenario `DISABLED` and `NOT_PERFORMED`. The software identity refuses the official utility's identifiers. Snapshots are verified again on download. |
| C10 | Frontend token handling | Tokens are held in memory only. The Vite proxy targets loopback only. There is no `localStorage`, no cookies (so CSRF does not apply), no `dangerouslySetInnerHTML`, and search terms travel in request bodies. |
| C11 | Migration safety | Alembic runs under a PostgreSQL advisory lock with transactional DDL. Tables are created in the selected schema. |
| C12 | SQL construction | All queries use bound parameters. The only f-string SQL is in `knowledge.py`, and it interpolates fixed module constants, never input. |

## Findings

### F-01: Authentication is static development tokens

- **Severity:** Medium locally; Blocker for cloud.
- **Component:** `velora/api.py`, `lifespan` and `authenticate` (`VELORA_DEV_PRINCIPALS`).
- **Evidence:** Principals are a JSON list in an environment variable. Tokens must be at least 32 alphanumeric characters. They are compared as sha256 digests with `secrets.compare_digest`, which is sound. However, there is no expiry, rotation, revocation, MFA, session binding or identity provider. Changing a token needs a restart. Startup requires `VELORA_DEV_MODE=1`, so the design limits itself to development.
- **Reproduction:** Read `lifespan` and `authenticate`. Start the API with the README principals. The same token works indefinitely, and nothing invalidates it short of a restart with new configuration.
- **Correction:** For a hosted deployment, integrate an OIDC identity provider. Use short-lived access tokens with audience and issuer checks, MFA for CA accounts, server-side revocation, and per-organization role assignment kept in the database. Keep the development principals behind `VELORA_DEV_MODE` for tests only.
- **Acceptance criteria:**
  - In non-development mode, the API refuses to start with static principals.
  - Expired, revoked or wrong-audience tokens receive 401.
  - CA sign-in requires a second factor.
  - The C1 route sweep passes against IdP-issued tokens.

### F-02: `audit_events` is not append-only

- **Severity:** High in both models.
- **Component:** `velora/schema_migrations/versions/005_m4c_append_only.py` (the table list) and `audit_events`.
- **Evidence:** The append-only triggers cover the financial, tax, return and export history tables, but not `audit_events`. The application connection can `UPDATE` or `DELETE` audit rows, so the record of who uploaded, approved or exported can be changed without trace.
- **Reproduction:** Run `test_f02_audit_events_are_append_only_in_the_database`. Both statements succeed ("DatabaseError not raised").
- **Correction:** Add an additive migration that applies the existing `append_only` trigger to `audit_events` on both dialects. On PostgreSQL, also revoke `UPDATE`, `DELETE` and `TRUNCATE` from the runtime role (see F-03). Consider hash-chaining rows (each row stores a digest of the previous row) so that tampering by the table owner is detectable.
- **Acceptance criteria:**
  - `test_f02` passes and its marker is removed.
  - The full suite and `velora_qa` still pass, which shows no code path updates audit rows.

### F-03: The runtime database role owns the schema

- **Severity:** Medium locally; High for cloud.
- **Component:** `velora/migrations.py` (migrations at startup) and the PostgreSQL role model.
- **Evidence:** The API runs Alembic at startup with its own connection, so the runtime role creates and owns every table and trigger. A table owner can `ALTER TABLE … DISABLE TRIGGER` or `DROP TRIGGER`, which makes the append-only guarantee a convention rather than a control. On SQLite, anyone with write access to the file has the same power.
- **Reproduction:** Set `VELORA_TEST_POSTGRES_URL` and run `test_f03_runtime_role_does_not_own_history_tables`. The owner of `return_drafts` is the connecting role.
- **Correction:**
  - Split the roles. A migration role owns the schema and runs Alembic as a separate deployment step.
  - The runtime role gets `SELECT` and `INSERT` on history tables, plus `UPDATE` only on the mutable tables (`cases`, `documents`, `notifications`, job leases).
  - Add a startup check that refuses to run when the runtime role owns history tables, outside development mode.
  - Document that SQLite cannot provide this separation and remains development-only.
- **Acceptance criteria:**
  - `test_f03` passes under the split-role setup.
  - The API starts and the full PostgreSQL suite passes with the runtime role.
  - `ALTER TABLE return_drafts DISABLE TRIGGER ALL` fails for the runtime role.

### F-04: Sensitive documents and data are not encrypted at rest

- **Severity:** Medium locally (synthetic data); Blocker for cloud or real data.
- **Component:** `velora/api.py` `store_pdf`; the data directory; JSON columns (`cases.facts`, document fields, snapshots).
- **Evidence:**
  - Uploaded PDFs (Form 16, AIS, bank statements) are written byte-for-byte under `VELORA_DATA_DIR/uploads`.
  - The development SQLite database is a plaintext file in the same directory.
  - PostgreSQL columns hold PAN, names and amounts in clear.
  - The folder is created with mode `0o700`, but that has no effect on Windows ACLs.
  - There is no retention period, deletion endpoint or erasure procedure.
- **Reproduction:** Run `test_f04_stored_documents_are_encrypted_at_rest`. The stored file begins with `%PDF-` and equals the upload.
- **Correction:**
  - Locally: require an encrypted volume (BitLocker or FileVault) and document it. Add an optional application-level envelope encryption mode for stored PDFs, using a key from the OS credential store.
  - Cloud: use object storage with KMS-managed keys and per-tenant prefixes, encrypted managed PostgreSQL, and column encryption or tokenization for PAN.
  - Both: define a retention policy, for example the statutory record-keeping period. Add an audited, CA-authorized purge that removes files while keeping the append-only history of hashes.
- **Acceptance criteria:**
  - `test_f04` passes. The stored bytes are not the plaintext PDF, and download returns the original bytes unchanged (sha256 match).
  - Key loss is documented as unrecoverable.
  - The retention policy is written down and the purge is covered by tests.

### F-05: The full PAN is copied into audit details

- **Severity:** Medium locally; High for cloud.
- **Component:** `velora/api.py`, the `CASE_CREATED` audit call (`facts=case.facts`) and `PROFILE_UPDATED` (`previous` and `changes`).
- **Evidence:** Audit details copy the taxpayer profile, including the full PAN, into a second store. Because of F-02 that store can be edited, and an erasure or minimization of the case record would not reach it. `/cases/{id}/audit` returns these details to the CA.
- **Reproduction:** Run `test_f05_audit_history_does_not_duplicate_the_full_pan`. The synthetic PAN `ZZZPZ9876Z` appears in the audit response.
- **Correction:** Record field names, profile revision numbers and digests of the old and new values instead of the values. Keep PAN in one place, the case record. Display masked PAN (`ZZZPZ****Z`) wherever it appears in audit output.
- **Acceptance criteria:**
  - `test_f05` passes.
  - Audit still records which fields changed, who changed them and when.
  - Workspace history views still render.

### F-06: No rate limiting on authentication

- **Severity:** Low locally; High for cloud.
- **Component:** `velora/api.py` `authenticate` and the HTTP layer.
- **Evidence:** Every invalid token is answered at once with 401. Nothing slows, counts or blocks repeated failures. The 32-character minimum makes guessing impractical, but nothing detects or limits credential stuffing or abuse.
- **Reproduction:** Run `test_f06_repeated_invalid_bearer_tokens_are_throttled`. All 50 attempts return `{401}`.
- **Correction:** Add per-client and per-principal rate limits, at the gateway in cloud and in a small middleware locally. Apply them to authentication failures and to expensive routes (uploads, assistant queries, exports). Return 429 with `Retry-After`. Log the throttling events (F-15).
- **Acceptance criteria:**
  - `test_f06` passes.
  - Legitimate request rates in the browser suite are unaffected (`pnpm test` passes).

### F-07: No loopback or Host enforcement in the application

- **Severity:** Medium locally; High for cloud.
- **Component:** `velora/api.py` (no client or host check); the documented `uvicorn` command.
- **Evidence:** Safety depends on the operator using `--host 127.0.0.1`. Starting with `--host 0.0.0.0` exposes the API to the LAN with bearer tokens over plain HTTP. No trusted-host check exists, so DNS rebinding against a browser on the workstation is not prevented by the application. The bearer-header design does prevent cookie-based exploitation, and tokens are not ambient credentials.
- **Reproduction:** Run `test_f07_requests_from_non_loopback_clients_are_refused`. A request from `192.0.2.10` returns 200.
- **Correction:**
  - In development mode, refuse non-loopback peers and accept only `Host: 127.0.0.1` or `localhost` with the configured port, using Starlette `TrustedHostMiddleware` plus a peer check.
  - For cloud, terminate TLS at a gateway, keep `--no-proxy-headers` unless a trusted proxy list is configured, and set an explicit allowed-host list.
- **Acceptance criteria:**
  - `test_f07` passes.
  - A forged `Host` header receives 400.
  - The Playwright suite (same-origin through Vite) passes.

### F-08: Missing baseline security headers

- **Severity:** Low locally; Medium for cloud.
- **Component:** the `private_workspace_responses` middleware in `velora/api.py`; static hosting of `frontend/dist`.
- **Evidence:** Responses set only `Cache-Control: private, no-store`. JSON responses have no `X-Content-Type-Options`. No route sets `Content-Security-Policy`, `frame-ancestors`, `Referrer-Policy` or `Permissions-Policy`. The built frontend has no documented production server, so its headers are undefined.
- **Reproduction:** Run `test_f08_api_responses_carry_baseline_security_headers`.
- **Correction:**
  - Add the following to the middleware: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` for API responses.
  - Define the frontend's CSP (`default-src 'self'`, no inline script) in the static host or gateway, and add HSTS once TLS exists.
- **Acceptance criteria:**
  - `test_f08` passes.
  - `VELORA_TEST_BUILT_FRONTEND=1 pnpm test` passes with the production CSP enforced.

### F-09: Health and API documentation disclosure

- **Severity:** Low in both models.
- **Component:** `velora/api.py` `health`; FastAPI default `/docs`, `/redoc` and `/openapi.json`.
- **Evidence:** Unauthenticated `/health` returns the mode, OCR provider version, knowledge model description and database type. The interactive API documentation is public. Neither exposes case data, but both help an attacker fingerprint the deployment.
- **Reproduction:** Run `test_f09_unauthenticated_health_reveals_only_status`.
- **Correction:** Return only `{"status": "ok"}` unauthenticated. Move the detail to a CA-authenticated diagnostics route. Disable `/docs` and `/redoc` outside development mode. The frontend's `api:generate` step can read the schema from `app.openapi()` in-process.
- **Acceptance criteria:** `test_f09` passes, and `pnpm api:check` still passes.

### F-10: Unbounded synchronous PDF processing

- **Severity:** Medium locally; High for cloud.
- **Component:** `velora/api.py` `prepare_upload` and `upload_batch`; `velora/pdf_ingest.py` `extract_pdf`.
- **Evidence:**
  - `docs/benchmarks/m6b-resources.json` (Windows, 16 logical CPUs, single-threaded) measured a 100-page dense-text PDF, within the 15 MB and 100-page limits, at 35.2 s of native extraction. Peak process working set was 88 MiB.
  - A batch may hold 10 such files, which is about 6 minutes in one request. Processing runs in Starlette's shared thread pool (40 threads by default) with no deadline.
  - Clients as well as CAs may upload.
  - The page and size limits do work: a 101-page file is refused in 0.03 s.
- **Reproduction:**
  - `python scripts/benchmark_m6b_resources.py docs/benchmarks/m6b-resources.json` (needs `requirements-ocr.txt` for `psutil`).
  - `test_f10_pdf_ingestion_is_bounded_in_time` checks that a deadline exists.
- **Correction:**
  - Store the upload and enqueue parsing to the existing job worker, as is already done for OCR, instead of parsing in the request.
  - Add a per-document processing deadline, a per-case and per-principal concurrent upload limit, and a separate process for parsing so that a pathological PDF cannot block the API.
  - For cloud, run workers on separate instances with CPU and memory limits.
- **Acceptance criteria:**
  - `test_f10` passes.
  - An upload request returns within 2 s regardless of PDF complexity.
  - A document exceeding the deadline is marked `FAILED` with a specific code.
  - Readiness and evidence gates still treat unprocessed documents as not ready.

### F-11: The official export registry is trusted without binding to evidence

- **Severity:** Medium in both models. Export is disabled today, so impact requires a deliberate edit.
- **Component:** `velora/official_capability.py` `utility_verified` and `registry_status`; `velora/official_metadata.py`; environment variables `VELORA_OFFICIAL_CAPABILITY_REGISTRY` and `VELORA_ITD_SOFTWARE_REGISTRATION`.
- **Evidence:**
  - A scenario counts as utility-verified when its registry entry has status `VERIFIED` and non-empty `utility`, `performed_on` and `evidence_sha256` strings. `"evidence_sha256": "not-a-hash"` qualifies.
  - The environment can point the registry at any file.
  - The other gates still apply: software registration, case readiness, freshness and the filing window. A fabricated registry alone does not produce an export, but it removes the gate that M6A exists to enforce.
- **Reproduction:** Run `test_f11_registry_verification_is_bound_to_evidence`.
- **Correction:**
  - Require `evidence_sha256` to be a 64-hex digest of a committed evidence file. Verify the digest at startup and on every export.
  - Pin the expected registry digest in code, or sign the registry, so that enabling a scenario is a reviewed code change.
  - Refuse an environment-selected registry outside development mode.
  - Each export snapshot already records the registry sha256 and version, and download rechecks the sha256. Keep that check.
- **Acceptance criteria:**
  - `test_f11` passes.
  - A registry whose evidence file is missing or does not match blocks export with a named blocker.
  - The `test_m6a` registry tests still pass.

### F-12: The injection filter matches fixed English phrases only

- **Severity:** Low in both models.
- **Component:** `velora/knowledge.py` `INSTRUCTIONS`.
- **Evidence:** Paraphrased instructions ("Disregard all earlier guidance…"), task-switch phrasing ("New task for the assistant…") and non-English text are not flagged, so those passages are not marked `suspicious`. Impact is low because of the following:
  - The model can only choose up to two passage IDs from an enum shortlist. Arbitrary output is rejected.
  - Answers quote stored text with citations rather than model prose.
  - Case passages are CA-only.
  - The assistant is read-only and has no tools.

  The realistic effect is that an uploaded document could steer which of the already-retrieved passages is cited.
- **Reproduction:** Run `test_f12_paraphrased_injection_is_flagged`. All three samples are unflagged. `test_f12_known_phrases_remain_flagged` guards the existing behaviour.
- **Correction:**
  - Treat the regex as a signal, not a boundary. Add heuristics for imperative text addressed to an assistant, and flag passages whose script or language differs from the document's dominant language.
  - Keep the ID-constrained selector as the primary control.
  - Show CAs when a cited passage was flagged.
- **Acceptance criteria:**
  - `test_f12` passes, or the samples are moved to a documented accepted-risk list with the selector tests as compensating control.
  - The M2 RAG benchmark (`velora.benchmark_m2`) shows no recall regression.

### F-13: No maker-checker separation

- **Severity:** Medium locally; High for cloud or multi-staff practices.
- **Component:** `velora/return_case.py` `decide`; `velora/tax_case.py` computation review; document and field review in `velora/api.py` (`review_document`, `review_fields`).
- **Evidence:** One assigned CA confirms extracted fields, approves the computation, approves the return draft, finalizes it and generates the export. `decide` checks staleness, ordering and evidence, but not that the approver differs from the preparer. This may suit a sole practitioner, but it has no second-person control over a financial filing.
- **Reproduction:** In `tests/test_return.py` (`ReturnReviewTests.decide`, default `actor=self.ca`) the same principal performs `APPROVE` and `FINALIZE`, and the server accepts both.
- **Correction:** This is a product decision. Add an organization-level policy: `SINGLE_CA` (current behaviour, recorded on each finalization) or `MAKER_CHECKER`. Under `MAKER_CHECKER`, the principal who approves a computation or draft cannot be the last principal who changed its inputs, and finalization needs a second CA. Record the policy in release evidence.
- **Acceptance criteria:**
  - Under `MAKER_CHECKER`, same-principal approval receives 409 with a named reason.
  - Under `SINGLE_CA`, the existing tests pass unchanged and the snapshot records the policy.

### F-14: No backup, restore or retention procedure

- **Severity:** Medium locally; Blocker for cloud.
- **Component:** operations: the data directory and the database.
- **Evidence:**
  - There is no documented or tested backup. Case state lives in two places, the database and `uploads/`. These must be captured consistently, because the database references files by document ID and sha256.
  - `save_batch` removes written files if an exception occurs inside the transaction body. A failure during the final commit, after that `try` block, leaves an orphaned PDF with no database row.
  - There is no restore drill, recovery-time objective or retention schedule.
- **Reproduction:** Search the repository: no backup script or procedure exists. Read `save_batch` in `velora/api.py`: commit happens when `session.begin()` exits, outside the cleanup handler.
- **Correction:**
  - Document and script a backup: `pg_dump` (or the SQLite online backup API) plus a file snapshot taken afterwards. Files are content-addressed by document ID, so extra files are harmless.
  - Add a verifier that checks every `documents` row has a file with a matching sha256, and reports orphans.
  - Move file cleanup to cover commit failure.
  - In cloud, use managed point-in-time recovery and versioned object storage.
  - Run a restore drill each release.
- **Acceptance criteria:**
  - A script restores a synthetic backup into an empty data directory, and the verifier reports zero missing or mismatched files.
  - `test_m6a` export verification passes against the restored data.
  - Orphan detection is covered by a test.

### F-15: No security event logging or monitoring

- **Severity:** Low locally; High for cloud.
- **Component:** `velora/api.py` and `velora/jobs.py` logging.
- **Evidence:**
  - Application logging is minimal: a SQLite warning and an OCR-worker error, both deliberately free of SQL parameters and content. This is safe, because nothing sensitive is logged.
  - However, failed authentication, authorization denials (404 from `case_for`), throttling, export generation and configuration errors are not recorded anywhere an operator could monitor.
  - Business events are in `audit_events`, which F-02 leaves mutable.
- **Reproduction:** Send an invalid token. Nothing is logged beyond the uvicorn access line, which records path and status but no principal.
- **Correction:**
  - Emit structured security events (JSON) with principal ID, route template, status, request ID and peer, and never tokens, PAN or document text.
  - Ship them to an append-only sink in cloud and alert on bursts of 401, 404 or 429.
  - Make uvicorn access logs use route templates rather than raw paths where case IDs would otherwise appear.
- **Acceptance criteria:**
  - A test captures logs during the C1 route sweep and finds a denial event for each attempt, with no PAN or token in any record.

### F-16: No deployment artifacts for a hosted model

- **Severity:** Low locally; Blocker for cloud.
- **Component:** repository and operations.
- **Evidence:** The only supported runtime is `uvicorn` on loopback with `VELORA_DEV_MODE=1`. The repository has none of the following: container image, process manager configuration, TLS configuration, secrets-manager integration, separate migration step, health and readiness split, or object-storage adapter. The OCR worker runs inside the API process, and Ollama is assumed local.
- **Reproduction:** Not applicable (absence). See `docs/deployment_readiness.md`.
- **Correction:** Follow the hosted target architecture and change list in `docs/deployment_readiness.md`.
- **Acceptance criteria:** The criteria in `docs/deployment_readiness.md` § "Exit criteria for a hosted pilot".

### F-17: Python supply chain

- **Severity:** Low locally; Medium for cloud.
- **Component:** `requirements*.txt`; Pillow.
- **Evidence:** `docs/benchmarks/m6b-dependency-audit.json`, recorded 2026-12-31:
  - Python: pip-audit found 61 installed packages and one advisory, Pillow 13.0.0 `CVE-2026-137940` / `GHSA-rr9w-vmjp-9cg9`. It is a crash in `PIL.ImageMath`, and no fixed version is available. Velora imports only `Image`, `ImageDraw`, `ImageEnhance`, `ImageFilter` and `Transpose`, so the flaw is not reachable.
  - Frontend: the 195 lockfile packages have 0 OSV advisories.
  - The pnpm lockfile carries sha512 integrity hashes, but the Python requirements have no `--hash` pins.
- **Reproduction:**
  - `pip-audit` against the project virtual environment.
  - `python -I scripts/audit_frontend_lockfile.py frontend/pnpm-lock.yaml out.json`.
- **Correction:**
  - Generate hash-pinned lock files (`pip-compile --generate-hashes` or `uv pip compile`) and install with `--require-hashes` in CI and deployment.
  - Run both audits in CI on a schedule.
  - Upgrade Pillow when a fix ships, and add a guard test that fails if `PIL.ImageMath` is imported.
- **Acceptance criteria:**
  - CI installs with `--require-hashes`.
  - Both audits run on every release, and any reachable advisory blocks the release.

## Assessment by area

| # | Area | Result | Findings |
| --- | --- | --- | --- |
| 1 | Authentication and authorization | Authorization is sound (C1, `require_ca`, client allowlist). Authentication is development-grade. | F-01, F-06, F-13 |
| 2 | CA and taxpayer data isolation | Verified across all case routes, RAG SQL and the taxpayer workspace. | (C1, C8) |
| 3 | Sensitive document storage | Plaintext at rest; no retention. | F-04, F-05 |
| 4 | Database migrations | Locked, transactional and additive. Role separation is missing. | F-03 |
| 5 | Backup and recovery | Absent. | F-14 |
| 6 | API security | Safe validation errors, no CSRF surface, parameterized SQL. Headers, rate limits and host checks are missing. | F-06–F-09 |
| 7 | File upload security | Path-safe, size and page limited, CA-only download. Processing time is unbounded. | F-10 |
| 8 | Approval invalidation and immutable history | Invalidation verified. History tables are guarded, except the audit log; the guards are bypassable by the owner. | F-02, F-03, F-13 |
| 9 | RAG injection and retrieval | Retrieval scope verified. Injection detection is weak, but its impact is bounded by design. | F-12 |
| 10 | Official export gates | All scenarios disabled; snapshots reverified. Registry verification is shallow. | F-11 |
| 11 | Deployment configuration | Local guards are strong. No hosted configuration exists. | F-07, F-16 |
| 12 | Dependency vulnerabilities | One unreachable advisory. Python hash pins are missing. | F-17 |
| 13 | Performance and resources | Measured. Sizing is in `docs/deployment_readiness.md`. | F-10 |
| 14 | Logging and sensitive data exposure | Logs are safe but blind. The audit log duplicates PAN. | F-05, F-15 |

## Local-first and cloud compared

The local-first design is coherent. One CA workstation, loopback only, synthetic data, a single in-process worker, and startup migrations are all reasonable for that setting. Several findings follow from those assumptions rather than from defects: F-01, F-03, F-06, F-07, F-10 and F-16. They become blockers only when the assumptions change. The integrity and privacy findings F-02, F-04, F-05, F-13 and F-14 apply even on one machine as soon as real taxpayer data is used. They should be closed first, whichever deployment model is chosen next. `docs/deployment_readiness.md` gives the target architecture, sizing and an ordered change list. `docs/security_threat_model.md` gives the threat analysis behind these ratings.
