# M4B CA review, finalization and reports

The assigned CA can inspect, comment on or confirm a populated field and request corrections. Review events preserve their reviewer, action, time, field or finding reference, and written reason. A correction request sends a case notification to the selected recipient. The notification omits the review note. After the input is corrected through its existing workflow, the CA generates a new version. Old drafts and decisions remain available to the assigned CA.

## Lifecycle and downloads

| State | Meaning and next action |
| --- | --- |
| `BLOCKED` | Resolve blocking validation findings in the declaration or upstream evidence. |
| `AWAITING_CA_REVIEW` | Inspect field evidence. Acknowledge any outstanding mandatory reviews before approving. |
| `CHANGES_REQUESTED` | Correct the underlying input and generate a new draft. An earlier approval no longer applies. |
| `APPROVED` | The CA may finalize the current internal draft. |
| `FINALIZED` | The immutable snapshot and its decisions remain available. A newer upstream version can make the finalized snapshot stale. |
| `STALE` | Generate a new draft from current approved inputs. An earlier review cannot be applied to the new version. |

Use `GET /cases/{case_id}/return/drafts/{draft_id}/reviews` for paginated decisions and `POST` to add a review event. Supply the current `expected_review_version`, an `action`, and a `reason`. Actions are `COMMENT`, `CONFIRM_FIELD`, `REQUEST_CORRECTION`, `ACKNOWLEDGE_FINDING`, `APPROVE`, and `FINALIZE`. Field actions support `field`, an acknowledgement uses `finding_id`, and a correction request also names a `CA` or `CLIENT` recipient.

For a reviewed synthetic draft, the approval and finalization requests are separate. Use the returned review version for each step.

```powershell
$returnUrl = "$caseUrl/return"
$draft = Invoke-RestMethod "$returnUrl/drafts" -Method Post -Headers $ca
$draftUrl = "$returnUrl/drafts/$($draft.id)"
$approval = @{
    expected_review_version = $draft.review_version
    action = 'APPROVE'
    reason = 'Checked synthetic return fields and source evidence'
}
$approved = Invoke-RestMethod "$draftUrl/reviews" -Method Post -Headers $ca `
    -ContentType 'application/json' -Body ($approval | ConvertTo-Json)
$finalization = @{
    expected_review_version = $approved.review_version
    action = 'FINALIZE'
    reason = 'Finalized the internal synthetic return'
}
Invoke-RestMethod "$draftUrl/reviews" -Method Post -Headers $ca `
    -ContentType 'application/json' -Body ($finalization | ConvertTo-Json)
Invoke-WebRequest "$draftUrl/report" -Headers $ca -OutFile '.velora-dev/return-report.pdf'
```

The CA can use the `/summary` plain text view and the `/report` PDF at any stage. Assigned clients can download the summary and report after internal finalization. Machine-readable `/export?format=internal` and raw declarations remain CA-only. `/export?format=summary` provides a text attachment. `/export-capabilities` gives the verified schema state and the official export blockers. `format=official` returns HTTP 409 unless a current [M6A export snapshot](m6a.md) exists, which the shipped configuration never produces. The reports identify provisional or finalized status, summarize computation and tax payments, and list validation and evidence references with statutory links. The current PDF marks a superseded version. The assigned CA can request `/report?archive=true` when finalization captured an evidence attestation. [M4C evidence and archive behavior](m4c.md)

The read-only assistant answers case draft questions using authorized versioned SQL data. It can identify selection reasons, explain mapped amounts, list validation gaps, and link to both the draft and the AY-specific official sources. It declines stale computation and unauthorized draft questions.

## Verification

- The M3 baseline ran 51 tests with two expected PostgreSQL-only skips on SQLite. M4A passed its seven tests on both databases with the pinned schemas before review and report integration.
- All 62 tests passed on PostgreSQL 18.4 with pgvector 0.8.2 and local Ollama 0.40.26. SQLite passed 60 with two expected skips for real PostgreSQL schema isolation and vector and model retrieval. The schema-disabled M4 run passed 10 tests with the official schema test skipped. The legacy CLI demonstration matched its stored output.
- Live Uvicorn with PostgreSQL and local Ollama handled ITR-1, 44AD and 44ADA cases from PDF review to final internal export. The official schemas accepted 63, 70 and 68 populated fields respectively in those synthetic drafts. This was a field projection check. PDFs were downloaded by the assigned client and denied to an unrelated client. Official export returned HTTP 409 for each draft. [Live verification results](benchmarks/m4-live-results.json)
- The official ITR-1 and ITR-4 v1.2 Excel utilities reproduced all 15 checked formula outputs from the three finalized internal exports. ITR-1 covered gross salary, standard deduction and rounded taxable income. ITR-4 covered gross receipts, taxable income, slab tax, combined rebate and relief, cess and gross tax. The utility ran read only with macros and external links disabled. The ITR-1 macro-driven tax cell, complete utility import, government validation, and filing remain unverified. The Windows common utility archive was inspected without running its installer. [Workbook comparison results](benchmarks/m4-workbook-results.json), [official utility downloads](https://www.incometax.gov.in/iec/foportal/downloads)

The schema tests exposed a mistaken ITR-4 cash field name and a synthetic TAN prefix that the official schema rejects. The mapping and fixture were corrected before the regression suites were rerun.

To repeat the workbook comparison on a Windows machine with Excel, place finalized fixture exports named `ITR-1.json`, `44AD.json`, and `44ADA.json` in a development directory. The source examples and tests use `velora.return_fixtures`. Pass the directory of the official v1.2 workbook downloads.

```powershell
& .\scripts\compare_return_workbooks.ps1 -WorkbookDirectory .velora-dev/m3/official `
    -SyntheticExportDirectory .velora-dev/m4/live
& .venv/Scripts/python.exe -m unittest discover -s tests -v
```

## Frontend and production handoff

Use readiness to enable draft generation. Read mandatory declarations and unresolved validation separately from lifecycle state. Keep `expected_version` and `expected_review_version` with editable views. On HTTP 409, reload the latest inputs or decisions before trying again. Render field provenance from the field endpoint, history with pagination, and stale labels for superseded drafts, including any archived final. Display official export as unavailable according to the capability response.

Production release still needs a complete official return mapping, official creation and verification requirements, validation of full generated returns against the prescribed utility, and a separate release process for government submission if pursued. It also needs production identity and tenant controls, access and key management for private data, storage and retention policy, and review of deployed audit durability. The supported M3 eligibility and payment scope remains in force. This milestone adds no frontend or portal authentication.
