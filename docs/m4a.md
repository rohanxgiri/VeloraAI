# M4A return draft generation and validation

Velora generates deterministic internal ITR-1 and ITR-4 drafts for AY 2026–27. Generation requires the latest complete, current, CA-approved M3 computation. The draft binds to that computation, the financial snapshot, statutory and return declaration revisions, the return mapping version, and the verified schema configuration. The same inputs reuse the same draft. The service rechecks the approved computation against its current inputs before generating.

The return declaration is a separate record. It captures the taxpayer's identity and contact information, employer category, filing declarations, refund account preference, and case-specific schedule disclosures. Identity must match the PAN in the audited intake profile. Financial corrections flow through document review and reconciliation, or through the audited M3 declaration and computation workflow. Draft declarations can break approved totals into schedule components. They cannot replace those totals.

An additive migration creates `return_declarations`, `return_drafts`, and `return_review_events`. It preserves the optional pgvector branch and existing M1–M3 records. The same preparation workflow runs on PostgreSQL and development SQLite. The numerical mapping has no OCR, Ollama or network dependency.

## Supported preparation

- ITR-1 maps the supported salary or employer pension, bank interest and allowed deductions from M3, with a CA-declared salary and interest split when applicable. Positive allowed Section 80C claims require eligible instrument identifiers and evidence from the approved claim.
- ITR-4 also maps the supported individual 44AD or 44ADA schedule. The CA confirms the activity code, financial particulars and applicable Form 10-IEA details. For 44AD, the CA records the split of the declared profit between qualifying and remaining receipts. The amounts must meet their respective floors and add to the approved profit.
- Every financial result refers to its source groups and the financial and computation versions. Detailed payment and withholding schedules use distinct reconciled events. The CA supplies any required challan, income head or deductor details. Zero, absent and unknown values have separate states.

Draft validation includes case identity, eligibility, evidence freshness, mandatory declarations, schedule consistency, and approved totals. Blocking findings prevent approval. A CA must acknowledge each mandatory review finding. Informational findings record limits that do not prevent internal review.

## Use the API

Finish the [M3 computation and approval workflow](m3a.md). If the intake case has no PAN, update and verify it in the intake profile first. An open case with a stale approval must be recomputed and approved again.

| Endpoint beneath `/cases/{case_id}/return` | Operation |
| --- | --- |
| `GET /readiness` | Find the current approval, draft version, and internal finalization and official export gates. |
| `GET /declarations` | Inspect the case's versioned return declarations as the assigned CA. |
| `PUT /declarations` | Submit `expected_version`, `details`, the CA's `basis`, and optional current document `sources`. A new declaration starts at expected version zero. |
| `GET /credit-events` | Obtain the current verified credit group IDs and supporting revisions when a payment or withholding schedule applies. |
| `POST /drafts` | Generate or reuse an internal draft. Missing return declarations create a blocked draft with actionable findings. |
| `GET /drafts` and `GET /drafts/{draft_id}` | Read paginated history or a complete internal version. |
| `GET /drafts/{draft_id}/fields/{field_key}` | Resolve a field's supporting documents, versions and official schema paths. |
| `GET /drafts/{draft_id}/validation` | Read stored validation, the schema check and the current lifecycle. |

The synthetic inputs in `velora.return_fixtures` and the [automated API tests](../tests/test_return.py) demonstrate both forms. The [return field contract](return_field_mapping.md) describes which values and schedules are carried into each version. The [M4B workflow](m4b.md) covers decisions and downloads.

## Official compatibility

The [source register](return-sources-ay2026-27.json) pins both original AY 2026–27 Draft 4 schema files and documents the notified forms, validations, instructions and utilities. Set `VELORA_ITR_SCHEMA_DIR` to a local directory containing `ITR-1.json` and `ITR-4.json`, then restart the API. Velora checks each file's SHA-256 and validates populated mapped fields using Draft 4. Absent or mismatched files are reported explicitly, and internal validation remains available.

Official JSON export is blocked. Mapped field checks do not certify complete schema conformance, creation metadata, official verification fields or return upload acceptance. The [M4B verification results](m4b.md#verification) report the observed offline workbook comparisons.
