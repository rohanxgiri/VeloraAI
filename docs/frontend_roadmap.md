# Frontend implementation roadmap

## M5A foundation

The CA shell, practice dashboard, client and case management, case navigation, revision aware profile updates, notification inbox, internal PDF download and case assistant are implemented. The browser reads typed, scoped FastAPI endpoints. The interface and isolated synthetic tests are documented in the [M5A report](m5a.md).

## M5B CA review

1. Add batch PDF intake with per file outcomes, document preview, processing status and local OCR retry. Preserve authorization and document revisions.
2. Add evidence review with structured fields beside source pages, explicit correction reasons and checklist refresh after review.
3. Add financial reconciliation details with verified totals, conflict sources, evidence bound decisions and snapshot version checks.
4. Add tax declaration, eligibility, computation and review forms. Show source versions, stale results, unsupported inputs and blockers directly from the API.
5. Add return draft field provenance, mandatory finding acknowledgement, correction, approval and internal finalization. Expose scoped as finalized reports where the release attestation is available.
6. Expand multi viewport and multi principal verification to the complete synthetic ITR-1 and ITR-4 workflows.

## Release dependencies

Production use requires managed identity and sessions, role administration, audit and storage operations, and verification with the production deployment configuration. Paginated dashboard projections remain bounded until a practice scale workflow index is available. Official export depends on the separate statutory mapping and utility compatibility work. Filing remains outside this roadmap.
