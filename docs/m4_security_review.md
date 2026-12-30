# M4 security and quality review

- **Reviewer:** the secondary QA agent.
- **Date:** 30-Dec-2026.
- **Scope:** the M4 return workflow in the main tree (`velora/return_*.py` and the return routes in `velora/api.py`), how it uses M3 (`velora/tax_*.py`), and the standalone report generator added on this branch.
- **Method:** source review and the tests listed at the end. No running service was attacked. The review checked cross-client exposure, authorization bypass, stale approvals, mutable snapshots, unknown values, rounding, statutory hallucination by the assistant, sensitive data in logs, and test coverage.

Severity levels:
- **High**: exploitable exposure or a wrong filed figure.
- **Medium**: a realistic path to a misleading or invalid artifact.
- **Low**: defence in depth.
- **Info**: an observation.

## Findings

| ID | Severity | Finding | Evidence | Recommended fix |
| --- | --- | --- | --- | --- |
| S1 | Medium | **An M3 approval can stand for a computation that can never form a valid return.** Presumptive profit above receipts passes M3 and can be approved. Only the M4 draft blocks it (D2). | `velora/tax_presumptive.py:88` checks only `profit < minimum`. Reproduced by `tests/test_m4qa_engine.py` (expected failure). | Add an INELIGIBLE `PROFIT_EXCEEDS_RECEIPTS` finding to M3, then bump `VERSION` so existing approvals go stale. |
| S2 | Medium | **A superseded final report carries no superseded marking in the PDF itself.** For a finalized draft that later becomes stale, the PDF title omits "(superseded)" and the stale paragraph is suppressed. Only the `X-Velora-Draft-Stale` header and the text summary mark it. Clients can download this PDF and forward it. | `velora/return_report.py:117` (`historical_marker=False`) and `:145` (`if state["stale"] and not archived`) | Keep the archived bytes reproducible, but add a superseded suffix to the filename and serve a separate one-page "superseded on / by draft vN" notice. Alternatively, render an overlay that is not part of the archived hash. |
| S3 | Low | **Snapshots are immutable only by convention.** Computations, drafts, reviews and declarations are append-only in code, but nothing in the database stops an `UPDATE` or `DELETE`, and no content hash of the stored draft record is kept and checked when it is read or reported. | `velora/return_models.py`; `velora/tax_models.py` | Store a `record_sha256` at insert and verify it before any review, report or export. On PostgreSQL, add `BEFORE UPDATE OR DELETE` triggers that raise on these tables. |
| S4 | Low | **Changing the source register does not make approvals stale.** `TaxContext.key` and `ReturnContext.key` cover the rules and mapping versions, but not a digest of `tax-sources-ay2026-27.json` or `return-sources-ay2026-27.json`. | `velora/tax_case.py:114-117`; `velora/return_case.py:74-77` | Add the register digests to both keys. |
| S5 | Low | **Schema validation can be switched off silently.** If `VELORA_ITR_SCHEMA_DIR` is missing, drafts are generated with status `NOT_CONFIGURED` and can still be approved and finalized. The status changes the draft key, so existing drafts become stale when the setting changes. | `velora/return_schema.py` `load_schema`; `velora/return_case.py:74-77` | Require `VERIFIED_ARTIFACT` before APPROVE, or add a mandatory REVIEW finding when the schema is not configured. |
| S6 | Low | **Sensitive declaration data is copied into every draft version.** The full return declaration (bank account numbers, email, mobile, address) is embedded in `draft.record["declaration"]` and in the CA-only internal export JSON. Access is CA-only and correctly scoped, but the data is duplicated at rest with no field-level protection. | `velora/return_mapping.py:550` | Store a reference to the declaration version instead of a copy. In the internal export, mask account numbers except the last four characters. |
| S7 | Low | **The paise-to-integer policy is undecided.** Official projections leave out paise-bearing fields with an INFO finding (D1). That is safe, but the CA can approve without seeing that the official figures would differ. | `velora/return_mapping.py:52,76` | Adopt the rounding policy in `m4_return_field_mapping.md` §1, and show utility and statutory balances side by side when they differ. |
| S8 | Info | The finalized client report shows the CA's internal principal ID next to the approval time. | `velora/return_report.py` (heading rows) | Show a display name or role instead. |
| S9 | Info | Re-requesting a draft after `REQUEST_CORRECTION` with unchanged inputs returns the same draft (same input digest), which can never be approved. The CA has to change an input or its stated basis. | `velora/return_case.py` `generate` / `draft_status` | Document this, or allow a fresh version when the only change is a recorded CA decision. |

No High-severity issue was found.

## Controls verified

- **Tenant and case scoping.** Every `/cases/{case_id}/…` route authorizes through `case_for`, either directly or via `intake_context`, `save_batch` or `return_artifact`. `case_for` filters by `ca_id` or `client_id`. Drafts are looked up with `ReturnDraftRow.case_id == case.id`, which prevents cross-case lookup by ID. *Static guard:* `tests/test_m4qa_security.py::RouteAuthorization`.
- **CA-only routes.** All return routes are CA-only except readiness, summary, report and export. For a client, the summary, report and summary export require internal finalization, and the internal and official formats require the CA. *Static guard:* the same test file.
- **Stale approvals.**
  - A computation is approved only while `input_digest == current.key`.
  - Draft generation recomputes the approved result and compares it, and refuses when the result differs from the current inputs (`return_case.generate`).
  - Review decisions refuse stale drafts.
  - Finalized drafts are immutable at the service layer.
- **Concurrency.** Writes lock the case row (`FOR UPDATE` on PostgreSQL, `BEGIN IMMEDIATE` on SQLite). Unique constraints on `(case_id, version)` and `(draft_id, version)` back this up.
- **Unknown values.**
  - M3 propagates `None` to the payable and refund amounts.
  - M4 field states separate `MISSING`, `UNKNOWN`, `ZERO` and `NOT_APPLICABLE`.
  - Unknown official values are left out, not zero-filled.
  - The QA report contract prints "Not available" and refuses FINAL output with unknowns.
- **Rounding.** No float arithmetic in the money paths, which use Decimal in M3 and integer paise in reconciliation. 288A/288B match independent hand values (`m4_independent_validation.md`).
- **Assistant and statutory hallucination.** `return_explain` answers only from a template, using the stored draft and stored official source URLs. It refuses stale drafts, and it refuses clients before finalization. No model generates statutory text on this path. Evidence detail is shown to the CA only.
- **Logs.** The only `LOGGER` call in `velora/api.py` is the SQLite storage warning. The return modules do not log, and the validation-error handler strips echoed input. The QA PDF generator emits no log records, a property checked by `assertNoLogs`. *Static guard:* `DataMinimisation`.
- **Notifications.** Return notifications carry only the code, the draft ID and a generic message. The correction note is omitted.
- **Client report data.** The report shows the PAN as its last four characters only, and its sections exclude contact and bank fields.

## Report generator on this branch (`velora_qa/report`)

- It uses no network and no paid services: ReportLab with built-in Helvetica.
- Output is reproducible because ReportLab runs in invariant mode and the timestamp comes from the caller.
- PDF metadata contains no name, PAN or amount.
- The PAN is masked as `AB******4F` unless `show_full_pan` is set.
- Text is escaped, so markup in a name cannot inject formatting.
- Floats and booleans are refused as amounts.
- A FINAL report requires:
  - CA approval that names the reported computation version;
  - no blocking findings;
  - all warnings acknowledged;
  - no unknown amounts;
  - only CA-verified evidence.

## Test coverage gaps (recommended)

- Behavioural API tests for an unrelated CA and an unrelated client on every new return route. The main suite covers report download; this branch adds only static guards.
- A test that a finalized draft becomes STALE after an upstream change, and that the client PDF of the superseded version is still served (S2).
- PostgreSQL-only runs: two tests are skipped on SQLite.
