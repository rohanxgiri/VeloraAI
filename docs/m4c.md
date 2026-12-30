# M4C independent QA integration and backend stabilization

## Integration

Both branch tips initially pointed to `c27925d`. The M4 application and the independent QA changes were uncommitted in their respective worktrees. Before editing, Velora's 90 source files were checkpointed and verified byte for byte in `.velora-dev/m4c/primary-before-integration.zip`. The original working-tree comparison is in `.velora-dev/m4c/working-trees.patch`. The QA branch later recorded its work in `db94f7c`. The complete commit diff was reviewed alongside the worktree comparison. Velora integrated selected QA files and preserved the QA branch and worktree. Use the [independent handoff](m4_agent_handoff.md) for the pre-integration findings and this report for their current dispositions.

The independent rational-arithmetic calculator, fixtures and schema checker now run alongside the primary suite. The reference imports no production tax code. Its 37 computation cases, 17 eligibility cases and six regime cases retain their hand workings and sources. The differential sweep covers 1,634 cases. Production keeps its existing Draft 4 validator. The independent checker also compares structural findings against that validator.

The independent report adapter assumed cited evidence was verified when a draft was approved. It also changed stale final reports into drafts. Velora retains one production renderer and verifies the authorized case, AY, document revision, document status and any cited financial field. Finalization records an evidence attestation. A superseded final remains finalized in history.

## D2 and D1

**D2 now blocks before computation approval.** AY 2026–27 ITR-4 Category A rules 8 and 13 reject declared presumptive profit above gross turnover or corresponding receipts. The new `PROFIT_EXCEEDS_RECEIPTS` finding points to the form rule and asks the CA to reconcile the amounts or refer to another form. Profits above the scheme floor through the amount of verified receipts remain supported. Both expected failures now pass as ordinary regressions. Tax rules v3 and return mapping v2 invalidate earlier approvals under the previous keys. Finalized snapshots remain immutable. [Official ITR-4 validation rules](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%204_Validation%20Rules_AY%202026-27.pdf), [Section 44AD](https://wm.incometaxindia.gov.in/w/section-44ad-31), [Section 44ADA](https://www.incometaxindia.gov.in/hi/w/section-44ada-8)

**D1 reproduces at the workbook field level.** The synthetic case has INR 1,355,100 salary and INR 74,891 TDS. Exact statutory liability is INR 74,895.60 including INR 2,880.60 cess. Section 288B discards the paise from the INR 4.60 difference and rounds it to INR 0. The official ITR-1 v1.2 workbook formulas `AO180` and `AO181` round cess and liability to INR 2,881 and INR 74,896. The Taxes Paid `I9` formula rounds the resulting INR 5 balance to INR 10. `I10` produces zero refund. The four formulas were extracted and replayed in a temporary Excel workbook with macros disabled. [Section 288B](https://wm.incometaxindia.gov.in/w/section-288b-50), [Official ITR-1 validation rules](https://www.incometax.gov.in/iec/foportal/sites/default/files/2026-05/CBDT_e-Filing_ITR%201_Validation%20Rules_AY%202026-27.pdf), [Measured replay](benchmarks/m4c-replay-results.json)

Run `python -m unittest discover -s tests -p "test_m4qa_*.py" -k d1 -v` with the pinned schemas to reproduce the engine and projection checks. For the workbook replay, supply INR 72,015 as tax after rebate, INR 74,891 as total taxes paid, and zero interest and fees. Velora keeps the exact statutory computation. Fractional official projection fields require a CA review before internal approval. Full utility representation, including macro-generated slab tax and acceptance of the rounded settlement, remains unresolved. Official export stays blocked.

## Security findings

| Finding | Severity | Reproduction and disposition |
| --- | --- | --- |
| S1 | Medium | The original independent tests reproduced D2. The M3 gate now refuses a computation that exceeds the ITR-4 receipt limit. |
| S2 | Medium | The old PDF lacked an on-page superseded marker. Normal PDF downloads now carry the marker and a filename suffix. The assigned CA can separately request the as-finalized view when a release attestation exists. |
| S3 | Low | Direct database changes to history were previously possible. Migration `005_m4c_append_only` blocks updates and deletes on SQLite and PostgreSQL for reconciliation, computation, declaration, draft and review history. A financial snapshot can transition from an empty to a populated profile once during construction. Database owners and privileged administrators remain outside this guard's trust boundary. Externally verifiable integrity and retention are production requirements. |
| S4 | Low | Source-register edits previously left freshness keys unchanged. Both keys now bind to the corresponding register bytes. A regression changes each fingerprint and checks stale status or refusal to approve. |
| S5 | Low | Internal approval previously proceeded silently when a pinned schema was unavailable. Missing, mismatched or unconfigured artifacts now require acknowledgement. Artifact availability and integrity are rechecked when used. |
| S6 | Low | Drafts previously copied contact, identity and bank details from declarations. New drafts retain the declaration reference, redact private fields and mask PANs and account numbers. Historical API views apply the same redaction. Original declarations remain CA-only and case-scoped. Existing copies at rest and in backups require controlled retention or migration as a production decision. |
| S7 | Low | D1 showed that the official whole-rupee projection can differ. Omitted fractional fields now require mandatory review. Full official rounding semantics remain a release blocker. |
| S8 | Informational | PDFs previously displayed internal CA principal IDs. They now display the decision and timestamp. Authorized audit history still identifies the reviewer. |
| S9 | Informational | Regeneration with unchanged inputs after a correction request still returns the same `CHANGES_REQUESTED` draft. This preserves idempotence and correction history. Generate a new version after correcting the upstream input. The behavior is tested. |

The evidence endpoint reports `CA_VERIFIED`, `NOT_VERIFIED`, `SUPERSEDED` or `UNAVAILABLE` for each reference. A verified document does not automatically make a cited field verified. Approval and finalization recheck the references. Clients can read their own finalized reports. Evidence detail and archived report access remain CA-only. The supported BSR input format now allows the official alphanumeric suffix.

## Verification

| Run | Passed | Failed | Skipped | Expected failures |
| --- | ---: | ---: | ---: | ---: |
| Original application on SQLite | 60 | 0 | 2 | 0 |
| Original independent QA worktree | 59 | 0 | 0 | 2 |
| Integrated independent suite | 40 | 0 | 0 | 0 |
| Full SQLite suite | 108 | 0 | 2 | 0 |
| Full PostgreSQL 18.4, pgvector 0.8.2 and local Ollama 0.40.26 suite | 110 | 0 | 0 | 0 |

The SQLite skips cover PostgreSQL schema isolation and real vector/model retrieval. The full regression includes concurrent CA decisions, SQL history protection, case isolation, evidence changes, and immutable finalized archive rendering within the same renderer version. All eight tax benchmark cases passed and the CLI demonstration matched its baseline. Live Uvicorn finalized ITR-1, 44AD and 44ADA fixtures with verified evidence, PDF downloads, archive checks, cross-client denial and HTTP 409 for official export. [Live checks and D1 replay](benchmarks/m4c-replay-results.json)

Run `python -m unittest discover -s tests -v` for the combined suite and filter `-p "test_m4qa_*.py"` for independent checks. Set the pinned schema and disposable PostgreSQL and local Ollama test settings as documented in [setup](../README.md). The QA-only checker is available as `python -m velora_qa.schema_check FILE.json --schema-dir SCHEMA_DIR --json`. Its results cover structural checks and evaluated rules.

## Frontend handoff and release blockers

- Show `PROFIT_EXCEEDS_RECEIPTS` before computation approval. Keep the draft lifecycle status and stale flag separate, including for finalized history.
- Use `GET /cases/{case_id}/return/drafts/{draft_id}/evidence` for live evidence status. Label redacted values distinctly from missing data. Request authorized declaration details by version.
- Display `X-Velora-Draft-Stale`. The normal PDF carries the superseded marking. Expose `/report?archive=true` only to the assigned CA. A final created before capture of evidence attestations has no as-finalized view in this renderer.
- Keep `expected_version` and `expected_review_version` checks. Show correction requests separately from mandatory review findings. Use the upstream inputs to resolve a correction request and generate a new draft.
- Keep the official export capability disabled. The complete required-field and schedule mapping, official creation and verification metadata, offline utility round trip and portal acceptance remain unverified. The independent questions on ITR-4 exclusions, cash tests and late electronic receipt mapping remain within the existing conservative scope. The [M5A frontend report](m5a.md) documents the current browser integration and the remaining M5B work.
