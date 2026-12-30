# M2A delivery and verification

M2A adds versioned financial observations, source records, reconciliation groups, consolidated facts, conflicts, CA resolutions, and financial profile snapshots. It retains the FastAPI intake pipeline, M1 document revisions, case membership, and notification workflow.

## M1B validation

All 26 pre-change M1B tests passed, including real CPU OCR, mixed pages, source offsets, persistence, and invalidation of a document approval when a CA edits a field.

| Benchmark file | Field missing in the OCR result | Clean native control |
| --- | --- | --- |
| form-16-low-quality.pdf | Taxable salary | 839600.00 |
| ais-low-quality.pdf | Financial year | 2025-26 |
| interest-certificate-low-quality.pdf | Financial year | 2025-26 |
| bank-statement-low-quality.pdf | Financial year | 2025-26 |
| turnover-summary-low-quality.pdf | Financial year | 2025-26 |

The five image-only pages completed OCR. In each case the extractor recorded `LABEL_NOT_FOUND` with no supporting line for that field. The clean native variant recovered the printed value. These were missing observations, with no observed incorrect emitted value, normalization failure, or fixture label error in those five cases. Missing values remain null.

The two public AgamiAI scanned bank examples previously classified as unknown even though OCR separated the heading, IFSC or MICR label, and ledger columns into legible regions. A narrow layout check now requires the Date, Amount or Debit/Credit, and Balance headings on the same visual row in column order, in addition to the account statement title and bank reference. Both sampled scanned layouts classified as bank statements. All 12 scanned pages completed and both documents still require CA verification of the period. The four public bank probes yielded no financial field candidates. The amount extractor still requires explicit, evidenced fields.

The raw [intake validation results](benchmarks/m2a-intake.json) are reproducible with the cached [M1B samples and fixture manifests](m1b.md).

```powershell
& $python -m velora.validate_intake --fixtures .velora-dev/m1b-evaluation --datasets .velora-dev/m1b-datasets --output .velora-dev/m2a-intake.json
```

## Reconciliation policy

- The case and document must match. A financial value needs CA document approval and individual field confirmation or correction. The assigned CA can confirm identity and period through evidence review. When a synthetic case PAN is configured, monetary observations also require a matching individually confirmed document PAN. A known incompatible year or identifier blocks its observation.
- Salary matches by confirmed TAN and reporting scope. Interest needs a confirmed bank and complete account reference. TDS matches by TAN and an individually confirmed event reference or explicit annual or quarterly scope. Form 16 payroll TDS is treated as its annual employer aggregate when no more specific scope is supplied. Identical amounts alone do not match.
- Distinct TDS references survive even when their amounts agree. Overlapping aggregate periods and event detail block the affected total until source review. Form 26AS total credits are a control amount, not an extra credit. Supported advance and self-assessment tax observations require an identified payment and verified payment date. AIS reported and modified values remain distinct evidence. Feedback remains descriptive source evidence.
- Turnover and professional receipts require a confirmed business reference and remain separate categories. Bank transaction credits and balances do not contribute to interest or income.
- An exact repeat for an identified event is kept as an auditable duplicate and counted once. An amount mismatch has no accepted total until the CA selects one of its verified observations or records a corrected amount against one of those sources with a reason. Identity, scope, or other hard conflicts require source or profile work.
- The profile separates verified values, unknown values and inapplicable categories. Only explicit verified zero becomes `0.00`. Currency is INR and all financial arithmetic uses integer paise and Decimal. Reconciliation does not calculate taxable income, final tax, or statutory eligibility.

Case mutations take the existing case write lock. A reconciliation digest reuses a snapshot when the material inputs have not changed. New document revisions trigger fresh snapshots and invalidate resolutions bound to the old evidence signature. The old observations and decisions remain queryable by version. A reopened conflict reuses the case notification key. An Alembic revision adds these tables to an existing M1 database. The original case, document, notification and audit tables retain their existing layout.

## Reconciliation API

| Endpoint | Access and behavior |
| --- | --- |
| `GET /cases/{id}/financial-profile` | Assigned case participants read the latest totals, provenance, missing evidence and unresolved conflicts. |
| `GET /cases/{id}/reconciliation` | The assigned CA reads the sources, observations, groups, facts, conflicts and resolution history. Use `version`, `limit` and `offset` for historical and paginated inspection. |
| `POST /cases/{id}/reconciliation/run` | The assigned CA can create or recompute a snapshot, including for cases predating the milestone. Repeating the same run reuses the version. |
| `POST /cases/{id}/reconciliation/{conflict_id}/resolve` | The assigned CA submits `expected_version`, `action`, `observation_id`, and `reason`. Action `CORRECT_AMOUNT` also takes an INR decimal string in `amount`. |

M2A passed 32 tests on SQLite and on a separate PostgreSQL 18.4 instance before RAG integration. Reconciliation cases cover duplicate salary, equal salaries from distinct employers, competing AIS values, distinct equal TDS events, overlapping periods, payments, missing credit support, mismatched IDs and years, explicit zero, historical inspection and stale resolution invalidation. The verification used synthetic documents. The final combined test results appear in the [M2B report](m2b.md).

Unstructured bank ledgers, arbitrary date-range matching, statutory eligibility, corroboration of every reported monetary detail, and filing remain outside this milestone. Even a reconciled profile has `tax_computation_ready: false` until form eligibility can be validated.
