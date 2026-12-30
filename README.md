# Velora AI

Velora AI is a financial and compliance workspace for Chartered Accountants. The AY 2026–27 prototype covers synthetic evidence intake, financial reconciliation, statutory eligibility, limited ITR-1 and ITR-4 computations, and internal return preparation. Local knowledge search and the Ollama assistant are optional. Use a local development database and synthetic documents only.

## Install

Use Python 3.12. The commands below use PowerShell and an existing Python installation.

```powershell
python -m venv .venv
$python = '.venv/Scripts/python.exe'
& $python -m pip install -r requirements.txt
```

If Python is available through `uv`, run `uv venv --python 3.12` and `uv pip install --python .venv/Scripts/python.exe -r requirements.txt`. On macOS or Linux, the virtual environment executable is `.venv/bin/python`.

Install and select the CPU OCR provider before starting the API if you want scanned pages processed. The pinned RapidOCR wheel bundles the weights. The provider opens those files explicitly and uses ONNX Runtime on CPU. Keep `VELORA_OCR_PROVIDER` unset or set it to `none` for the native-only workflow.

```powershell
& $python -m pip install -r requirements-ocr.txt
$env:VELORA_OCR_PROVIDER = 'rapidocr'
```

With uv, use `uv pip install --python .venv/Scripts/python.exe -r requirements-ocr.txt`. Select the OCR provider in the same shell that starts Uvicorn. The health endpoint reports the selected local engine and versions.

## Install agent workflow skills

From the project root, install the JSMastery workflow skills for Codex and Claude Code.

```powershell
npx skills@latest add jsmastery-pro/skills --agent claude-code codex --skill '*' --yes
```

The installer writes the skills to `.agents/skills`, links them from `.claude/skills`, and records their source in `skills-lock.json`. Restart Claude Code if it was open during installation.

## Configure and start

Run these commands in the same PowerShell session. They generate separate tokens for the synthetic CA and client. Keep the tokens with this local session.

```powershell
$python = '.venv/Scripts/python.exe'
$caToken = & $python -c 'import secrets; print(secrets.token_hex(32))'
$clientToken = & $python -c 'import secrets; print(secrets.token_hex(32))'
$env:VELORA_DEV_MODE = '1'
$env:VELORA_DEV_PRINCIPALS = @(
  @{ id = 'ca-demo'; role = 'CA'; token = $caToken }
  @{ id = 'client-demo'; role = 'CLIENT'; token = $clientToken }
) | ConvertTo-Json -Compress
```

**PostgreSQL preferred.** Use an empty local development database owned by a dedicated login. With your PostgreSQL administrator connection, create the login using `CREATE ROLE velora_dev LOGIN;`, set its password with `\password velora_dev` in `psql`, and run `CREATE DATABASE velora_dev OWNER velora_dev;`. Set the connection URL with the login's URL-escaped password.

```powershell
$env:VELORA_DATABASE_URL = 'postgresql+psycopg://velora_dev:URL_ESCAPED_PASSWORD@127.0.0.1:5432/velora_dev'
```

**SQLite development fallback.** If you lack access to PostgreSQL, explicitly enable SQLite.

```powershell
$env:VELORA_DATABASE_URL = ''
$env:VELORA_DEV_SQLITE = '1'
```

Start the server on loopback. Visit [Swagger UI](http://127.0.0.1:8000/docs) and [health](http://127.0.0.1:8000/health). Startup applies additive Alembic revisions to the configured development database. The original M1 tables and data are retained. A configured PostgreSQL connection must succeed before the API starts.

```powershell
& $python -m uvicorn velora.api:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Optional `VELORA_DATA_DIR` defaults to `.velora-dev`. It contains case-scoped PDF files and the SQLite database if enabled. Keep that directory private to your local account. Keep CA and client IDs stable across restarts to retain access to existing cases. The token list supports additional principals with unique IDs and tokens. API responses and review notes may contain synthetic source text. Run one local server process.

## Try a case

Swagger UI supports the workflow through its **Authorize** button. Use the CA token to create and review cases and the client token to upload or check the client inbox.

For the PowerShell example, you can run Uvicorn as a background job in your setup session. Use this command in place of the foreground server. Check `/health` before running the example. When finished, use `Stop-Job $veloraServer`.

```powershell
$veloraServer = Start-Job -WorkingDirectory $PWD.Path -ScriptBlock {
  .venv/Scripts/python.exe -m uvicorn velora.api:app --host 127.0.0.1 --port 8000 --no-proxy-headers
}
```

Generate the fixtures once into a new directory. They deliberately omit the interest certificate.

```powershell
& $python -m velora.synthetic .velora-dev/fixtures
$base = 'http://127.0.0.1:8000'
$ca = @{ Authorization = "Bearer $caToken" }
$client = @{ Authorization = "Bearer $clientToken" }
$profile = @{
  client_id = 'client-demo'; target_form = 'ITR-1'; assessment_year = '2026-27'
  salary = $true; interest = $true; tax_credits = $true; business = $false
  resident_individual = $true; unsupported_income = $false
}
$case = Invoke-RestMethod "$base/cases" -Method Post -Headers $ca `
  -ContentType 'application/json' -Body ($profile | ConvertTo-Json)
$caseUrl = "$base/cases/$($case.id)"
$batch = curl.exe -fsS "$caseUrl/documents/batch" -H "Authorization: Bearer $clientToken" `
  -F 'files=@.velora-dev/fixtures/form16.pdf' -F 'files=@.velora-dev/fixtures/form26as.pdf' `
  -F 'files=@.velora-dev/fixtures/ais.pdf' | ConvertFrom-Json
$salary = $batch.results | Where-Object kind -eq 'FORM_16'
$review = @{
  decision = 'ACCEPT'; expected_revision = $salary.revision
  reason = 'Verified the synthetic salary evidence'; evidence_confirmed = $true; source_page = 1
}
Invoke-RestMethod "$caseUrl/documents/$($salary.id)/review" -Method Post -Headers $ca `
  -ContentType 'application/json' -Body ($review | ConvertTo-Json)
Invoke-RestMethod "$caseUrl/readiness" -Headers $ca | ConvertTo-Json -Depth 8
Invoke-RestMethod "$caseUrl/notifications" -Headers $client | ConvertTo-Json -Depth 8
```

Salary becomes `VERIFIED`. Interest remains `MISSING`. AIS and Form 26AS remain `NEEDS_REVIEW` until the assigned CA verifies them. The same batch endpoint can demonstrate duplicate, wrong-year, mixed, unknown, scanned, corrupt, and password-protected fixtures.

## API workflow

| Method and path | Action |
| --- | --- |
| `POST /cases` | The CA creates a case for a configured client, year, and form. Unanswered profile facts are `null`. |
| `GET /cases/{id}` and `PATCH /cases/{id}/profile` | Read a case or update facts as the CA with the current `expected_revision`. |
| `POST /cases/{id}/documents/batch` | Send repeated multipart `files` parts. Returns an outcome for each file. |
| `GET /cases/{id}/documents` | List document summaries. |
| `GET /cases/{id}/documents/{document_id}` | Read a summary. The assigned CA also sees page text, extraction signals, and review details. |
| `GET /cases/{id}/documents/{document_id}/file` | Download an available PDF as an attachment using the assigned CA's token. |
| `POST /cases/{id}/documents/{document_id}/review` | The CA accepts, corrects, or rejects a document. |
| `PATCH /cases/{id}/documents/{document_id}/fields` | The CA confirms, corrects, or rejects individual fields. |
| `POST /cases/{id}/documents/{document_id}/ocr/retry` | The CA requeues eligible OCR failures with the current document revision. |
| `GET /cases/{id}/readiness` | Read the current checklist, blockers, and separate finalization gates. |
| `GET /cases/{id}/notifications` | Read only the authenticated principal's inbox for the case. |
| `POST /cases/{id}/notifications/{notification_id}/acknowledge` | A recipient acknowledges their own record. |
| `GET /cases/{id}/audit` | The CA reads case events, review decisions, and notification status history. |

List endpoints support `limit` and `offset` and return `next_offset`. A batch supports 10 files, 15 MiB per file, 40 MiB per request including multipart overhead, and 100 pages per PDF. The server uses the PDF signature and native parser. File names and client-supplied media types do not determine classification. Files that exceed the individual size limit are rejected and audited. Valid PDF headers can be retained for CA inspection even if parsing fails. Exact byte duplicates return the existing document ID within the same case.

`ACCEPT` uses the current type and assessment year. `CORRECT` records the CA's supplied `kind` and `assessment_year` and approves the corrected evidence. Both require `evidence_confirmed: true`, a reason, and the current document `expected_revision`. `RECLASSIFY` changes kind and year without approving evidence, so the CA can resolve field uncertainty first. `REJECT` requires the reason and revision. An optional `source_page` records the CA's reference. Remaining uncertain fields block approval. Mixed types or periods, wrong periods, explicit client mismatches, and incomplete extraction require replacement, an eligible OCR retry, or rejection. A stale review returns HTTP 409.

Notifications are persistent in-app records. A missing evidence request moves from `OPEN` to `AWAITING_REVIEW` when a matching candidate arrives and to `RESOLVED` when the evidence is verified or the requirement no longer applies. The CA receives separate review tasks. Notification previews contain system messages and references. Profile updates and reviews recompute readiness in the same database transaction.

## Process a scan and review its fields

With local OCR enabled, digital pages return their native results during upload. Scan pages are processed by a single background worker. The batch response can show `status: PROCESSING` and `ocr_status: QUEUED`. Poll the document endpoint until the job completes and use the resulting revision for review. The worker keeps native text on digital pages and reports incomplete pages individually. It limits each document to 20 OCR pages and two processing attempts. A failed OCR job keeps the original review task when the CA retries it.

```powershell
& $python -m velora.evaluation_fixtures .velora-dev/development --split development
$scan = curl.exe -fsS "$caseUrl/documents/batch" -H "Authorization: Bearer $clientToken" `
  -F 'files=@.velora-dev/development/interest-certificate-scanned.pdf' | ConvertFrom-Json
$scanUrl = "$caseUrl/documents/$($scan.results[0].id)"
$doc = Invoke-RestMethod $scanUrl -Headers $ca
$doc.processing.fields.interest_income | ConvertTo-Json -Depth 8
```

Once processing is complete, the CA can check and confirm the value below. The response includes the new revision for the subsequent document approval request.

```powershell
$check = @{
  expected_revision = $doc.revision
  decisions = @(@{ field = 'interest_income'; action = 'CONFIRM'; reason = 'Checked the printed certificate' })
}
$reviewed = Invoke-RestMethod "$scanUrl/fields" -Method Patch -Headers $ca `
  -ContentType 'application/json' -Body ($check | ConvertTo-Json -Depth 6)
```

To correct a field use `action: CORRECT` with a decimal string or identifier in `value`. The CA can cite a matching `source_quote` or a `source_box` on the supplied `source_page`. The box uses PDF points from the top left in `[x0, top, x1, bottom]` order. Corrections with existing sources preserve them. The CA must cite a source to fill a missing field. `REJECT` clears its usable value while preserving the sources and audit trail. Changes to a verified document require the CA to approve the document again. A null field is unknown or unavailable, and approval at document level does not confirm each individual field.

## Reconcile a case

Confirm both the financial values and the matching fields, such as TAN for an employer or bank name and account reference for an interest certificate. After the document is accepted, Velora rebuilds the financial profile. You can inspect the latest profile and trigger a run for a case created before M2.

```powershell
Invoke-RestMethod "$caseUrl/reconciliation/run" -Method Post -Headers $ca
Invoke-RestMethod "$caseUrl/financial-profile" -Headers $ca | ConvertTo-Json -Depth 12
Invoke-RestMethod "$caseUrl/reconciliation?limit=30" -Headers $ca | ConvertTo-Json -Depth 12
```

A CA can resolve an amount mismatch at `POST /cases/{id}/reconciliation/{conflict_id}/resolve`. Send the current `expected_version`, an `observation_id` from that conflict, a `reason`, and either `SELECT_OBSERVATION` or `CORRECT_AMOUNT`. A correction also takes a decimal string `amount`. Other blockers are handled by reviewing the source or case profile. The original observations remain accessible through the history. See the [reconciliation report](docs/m2a.md) for supported identities, periods, and controls.

## Enable local knowledge and the assistant

The optional vector service requires PostgreSQL with pgvector. An administrator of the dedicated development database can run `CREATE EXTENSION IF NOT EXISTS vector;` after installing the extension for the PostgreSQL major version. Alembic then creates the two knowledge indexes when RAG is enabled. The SQLite fallback supports reconciliation and the SQL-only assistant responses.

[Ollama's Windows documentation](https://github.com/ollama/ollama/blob/main/docs/windows.mdx) describes both the installer and a portable ZIP. Serve the model runtime on a loopback address with cloud features disabled. The following example uses a standard installed CLI. A portable executable works with the same arguments.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_MODELS = Join-Path $PWD '.velora-dev/ollama-models'
$env:OLLAMA_NUM_PARALLEL = '1'
ollama serve
```

In another local shell, set the same `OLLAMA_HOST` and pull the public weights once. At application startup, Velora checks the locally installed model digests. Runtime inference uses loopback and serves no cloud models.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
ollama pull qwen3-embedding:0.6b
ollama pull qwen3:4b
$env:VELORA_ENABLE_RAG = '1'
$env:VELORA_OLLAMA_ORIGIN = 'http://127.0.0.1:11434'
```

Start Uvicorn from that shell with the PostgreSQL and principal settings above. The initial startup indexes the [curated AY 2026–27 summaries](docs/knowledge-ay2026-27.json). To populate a case's private index, call the CA endpoint after uploads finish processing or when a new document revision needs indexing. Search always filters rejected documents and stale revisions, even before a new index run.

```powershell
Invoke-RestMethod "$caseUrl/knowledge/index" -Method Post -Headers $ca -ContentType 'application/json' -Body '{}'
$lookup = @{ space = 'OFFICIAL'; question = 'Do I need to attach TDS certificates to ITR-1?' }
Invoke-RestMethod "$caseUrl/assistant/query" -Method Post -Headers $client -ContentType 'application/json' `
  -Body ($lookup | ConvertTo-Json)
```

`POST /cases/{id}/knowledge/search` accepts `space` (`CASE` or `OFFICIAL`), `query`, and optional `k`. Private source passages remain CA-only. Assigned clients can see permitted case status and financial profile responses, and can search the separate official corpus. The assistant reads reconciled amounts directly from SQL and cites selected passages for explanatory questions.

## Verify

```powershell
& $python -m unittest discover -s tests -v
& $python demo.py
```

The API tests default to temporary SQLite files. To run the same suite against local PostgreSQL, set `VELORA_TEST_POSTGRES_URL` to a dedicated, disposable test database using a login allowed to create schemas. The tests create and clean up a unique schema per API test.

The inference test runs against real RapidOCR weights when the OCR requirements are installed. A separate test uses a deliberately failing provider to exercise background failure, retry limits, and notification deduplication.

See the [M2A reconciliation report](docs/m2a.md) and [M2B knowledge and evaluation report](docs/m2b.md) for reproducible tests and measurements. The [M1B benchmark report](docs/m1b.md), [M1A baseline](docs/m1a.md), and [research notes](docs/research.md) record the earlier milestones. The starter CLI demo and arithmetic preview run independently of the API.

## Evaluate eligibility and compute tax

The API enables the statutory workflow when the assigned CA evaluates eligibility or saves declarations. Tax computation works with either database and has no model dependency. Use the case target form and review each field needed for reconciliation. The form reasons distinguish statutory ineligibility, insufficient information, and legally possible cases that need referral.

| Method and path under `/cases/{id}` | Purpose |
| --- | --- |
| `GET /tax/eligibility` and `POST /tax/eligibility` | Read both candidate form assessments. The assigned CA can activate statutory review and refresh the checklist. |
| `GET /tax/readiness` | Read evidence, reconciliation, eligibility and computation readiness. Clients receive a summary. |
| `PUT /tax/declarations` and `GET /tax/declarations` | The CA records a complete replacement declaration using `expected_version` and reads the previous versions. |
| `GET /tax/regimes` | Compare available computation previews as the CA. The election requires an explicit declaration. |
| `POST /tax/computations` | Store a preview using the elected regime, current financial profile, and statutory declarations. |
| `GET /tax/computations` and `GET /tax/computations/{computation_id}` | The CA reads versions and their breakdowns, statutory citations, and source evidence. |
| `POST /tax/computations/{computation_id}/review` | The CA submits `decision` and `reason`. Only a current complete preview can be approved. |

Follow the [ITR-1 walkthrough](docs/m3a.md) or [ITR-4 presumptive example](docs/m3b.md). See the [source register and rule notes](docs/tax_rules.md) and [calculation validation](docs/tax_validation.md) for the supported scope and reproducible benchmark. A current CA-approved computation is the input to internal return preparation.

## Prepare and review an internal return

Use the [M4A preparation walkthrough](docs/m4a.md) to record return declarations, generate a draft and inspect field-level provenance. Use the [M4B review and export walkthrough](docs/m4b.md) to request corrections, approve, finalize, and download a report. The API exposes versioned lifecycle and validation responses for frontend integration.

For official field checks, download the two public v1.1 AY 2026–27 JSON schemas and save them as `ITR-1.json` and `ITR-4.json`. Point `VELORA_ITR_SCHEMA_DIR` to that directory before starting the API or running tests. The original files and fingerprints are listed in the [return source register](docs/return-sources-ay2026-27.json).

```powershell
$env:VELORA_ITR_SCHEMA_DIR = '.velora-dev/m3/official'
& $python -m unittest discover -s tests -p test_return.py -v
```

Without the schema files the deterministic internal validation still runs and reports the missing artifact. Internal JSON, text summaries, and PDF reports are available through scoped case endpoints. Official ITR JSON export is gated separately, as described in the next section. [Field mappings and validation](docs/return_field_mapping.md)

## Evaluate official ITR export

M6A generates official AY 2026–27 ITR-1 and ITR-4 JSON for finalized drafts. Separate gates control export: the schema, the CBDT validation rules, the rounding policy, the filing window, taxpayer confirmation, an operator-held ITD software registration and a per-scenario capability registry. **Export is disabled in the shipped configuration.** Velora has no ITD software identity, and the registry records no verified utility round trip. Velora never files or submits a return.

```powershell
$env:VELORA_ITR_SCHEMA_DIR = '.velora-dev/m3/official'
& $python -m unittest discover -s tests -p test_m6a.py -v
```

| Endpoint (under `/cases/{case_id}/return/drafts/{draft_id}`) | Purpose |
| --- | --- |
| `GET /official` | The CA reads capability levels, gates, blockers, field coverage and the rounding comparison. |
| `GET /official/candidate` | The CA downloads a `NOT-FOR-FILING` candidate without creation metadata, for offline utility comparison. |
| `GET` and `POST /official/taxpayer-confirmation` | The client confirms the exact representation hash for the finalized draft. |
| `POST /official/exports`, `GET /official/exports`, `GET /official/exports/{export_id}` | The CA creates, lists and downloads immutable, re-verified export snapshots. |

`VELORA_ITD_SOFTWARE_REGISTRATION` names the deploying organization's registration JSON. Leave it unset unless the organization holds a genuine identifier. `VELORA_OFFICIAL_CAPABILITY_REGISTRY` overrides the default [capability registry](docs/official-export-capabilities-ay2026-27.json). To regenerate the [field mapping](docs/m6a_field_mapping.md):
1. Set `VELORA_M6A_ARTIFACT_DIR` and run the M6A tests.
2. Run `python scripts/generate_m6a_field_mapping.py <artifact dir> $env:VELORA_ITR_SCHEMA_DIR docs/m6a_field_mapping.md`.

The offline utility round trip has not been performed. It needs an isolated Windows virtual machine with licensed Excel. To refresh the static evidence, place the v1.2 Excel workbooks next to the schemas and run:

```powershell
& $python -I scripts/m6a_static_utility_analysis.py $env:VELORA_ITR_SCHEMA_DIR docs/m6a_samples docs/benchmarks/m6a-utility-static-analysis.json docs/m6a_utility_discrepancies.md
```

That command reads the workbooks as files and never runs their macros.

[M6A report](docs/m6a.md) · [Utility verification and manual procedure](docs/m6a_utility_roundtrip.md) · [Integration handoff](docs/m6a_agent_handoff.md)

## Run independent QA

The M4C checks include a separate reference calculator, assessment-year fixtures and official schema diagnostics. With the official schema folder configured, run the independent checks alongside the full regression suite.

```powershell
& $python -m unittest discover -s tests -p 'test_m4qa_*.py' -v
& $python -m unittest discover -s tests -v
& $python -m velora.benchmark_tax --official-schema-dir $env:VELORA_ITR_SCHEMA_DIR
```

The current report marks superseded final versions and the assigned CA can obtain the recorded as-finalized view when a release attestation exists. Return evidence and review state remain versioned. [M4C verification and frontend handoff](docs/m4c.md)

## Review production readiness

M6B is an independent review of the integrated system. It records open findings, verified controls, a threat model and the changes a hosted deployment would need. **Velora is not ready for real taxpayer data or a hosted deployment.** Each confirmed finding has a regression test that asserts the corrected behaviour and is marked `expectedFailure` until it is fixed.

```powershell
& $python -m unittest tests.test_m6b_readiness -v
& $python scripts/benchmark_m6b_resources.py docs/benchmarks/m6b-resources.json
& $python -I scripts/audit_frontend_lockfile.py frontend/pnpm-lock.yaml $env:TEMP\frontend-osv.json
```

Set `VELORA_TEST_POSTGRES_URL` to include the database role check. The benchmark needs `requirements-ocr.txt`. The lockfile audit sends package names and versions to api.osv.dev.

[Audit](docs/production_readiness_audit.md) · [Threat model](docs/security_threat_model.md) · [Deployment readiness](docs/deployment_readiness.md) · [Handoff](docs/m6b_agent_handoff.md)

## Run the CA workspace

Start the local synthetic API using the [database and principal setup](#configure-and-start). The browser uses the CA token from that setup. PostgreSQL is preferred. SQLite is supported for local development and the browser regression suite.

In a second terminal with Node.js 22.12 or newer from the 22 line, or Node.js 24 or newer, and pnpm 11, run from the project root.

```powershell
Set-Location frontend
pnpm install --frozen-lockfile
pnpm dev
```

Open [the local workspace](http://127.0.0.1:5173). The Vite proxy forwards `/api` to `http://127.0.0.1:8000`. For a different backend port, set `VELORA_FRONTEND_API_ORIGIN` to its numeric loopback HTTP origin before starting Vite. On a fresh database, use **New client**, open the client and select **New case**. For a populated synthetic walkthrough, see the verification instructions.

```powershell
pnpm api:check
pnpm build
pnpm exec playwright install chromium
pnpm test
```

`pnpm test` starts a disposable local API, seeds synthetic clients through HTTP and shuts down both test servers. You can use an installed Chromium or Chrome binary by setting `VELORA_TEST_BROWSER` to its absolute path. Run `pnpm api:generate` after changing the API contract. [M5A setup and design system](docs/m5a.md) · [Frontend roadmap](docs/frontend_roadmap.md)
