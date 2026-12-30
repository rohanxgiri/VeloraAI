# M6A official ITR export and statutory compatibility

M6A adds a deterministic generator for official AY 2026–27 ITR-1 and ITR-4 JSON. Separate release gates control export, and immutable export snapshots preserve the history. **Official export remains disabled in the shipped configuration.** Velora has no ITD-assigned software identity, and no official offline utility round trip has been demonstrated. No code files a return, uploads to the portal or verifies a return with the Income Tax Department.

Work is on branch `m6a-official-export` in worktree `../VeloraAi-m6a`. The first commit records the uncommitted M4C working tree as a baseline. M6A changes are in the later commits. No frontend files were changed.

## Capability levels

The API reports each level separately for every draft (`GET …/official`).

| Level | Meaning | Current state |
| --- | --- | --- |
| Internal draft available | M4 draft, review, finalization and reports | Available, unchanged |
| Schema-valid official representation | A complete document from known values and declared zeros. It passes the pinned v1.1 schema, the implemented CBDT rules and the rounding policy. `CreationInfo` is checked separately. | Achieved for the synthetic ITR-1, 44AD and 44ADA cases when Aadhaar is not applicable |
| Official utility compatibility verified | The capability registry records an official utility round trip, with its evidence, for the form and scenario | **Not demonstrated for any scenario** |
| Export available | Every gate passes, including a genuine software registration | **Unavailable** in the shipped configuration |
| Government filing | Portal upload, e-verification or ERI submission | **Unsupported**. Not implemented. |

The [capability registry](official-export-capabilities-ay2026-27.json) lists `ITR1_SALARY_INTEREST`, `ITR4_44AD` and `ITR4_44ADA`, each with `export: DISABLED` and `utility_round_trip: NOT_DEMONSTRATED`. A schema pass never changes those values. A release opens a scenario only by editing this registry, which requires a recorded round trip, an evidence hash and an environment matching the software registration. Any change to the registry or the registration file supersedes the exports made under it.

## Export gates

`velora.official_export.evaluate` reports each gate with a reason.

| Gate | Requirement |
| --- | --- |
| `DRAFT_FINALIZED`, `DRAFT_CURRENT` | The draft is finalized by the assigned CA. It still matches the approved computation, declarations, evidence and source registers. |
| `EVIDENCE_VERIFIED` | Every cited document revision and field is still CA verified |
| `SUPPORTED_SCENARIO`, `SCHEMA_ARTIFACT_VERIFIED` | The scenario is listed in the registry. The pinned schema hash matches. |
| `DRAFT_INTEGRITY` | Re-running the mapping on the stored computation, declaration and credit events reproduces the stored draft exactly. Only then does the engine use unredacted declaration values. |
| `REQUIRED_FIELDS_COMPLETE` | Every mandatory and applicable field has a known value or a declared zero. Aadhaar must be declared not applicable. |
| `ROUNDING_REPRESENTATION` | The D1 policy below |
| `OFFICIAL_SCHEMA_VALID`, `VALIDATION_RULES` | Complete Draft 4 validation, plus `velora.official_rules` (26 to 30 named rules per document) |
| `FILING_WINDOW` | The export date falls on or before the computation's planned filing date and no later than 31 December 2026. Interest and fees depend on that date. |
| `TAXPAYER_CONFIRMATION` | The assigned client has confirmed the exact representation (body SHA-256) for this draft version |
| `SOFTWARE_REGISTRATION`, `REGISTRY_ENVIRONMENT` | A valid operator-held ITD registration is configured. Its environment matches the registry. |
| `UTILITY_COMPATIBILITY_VERIFIED`, `SCENARIO_EXPORT_ENABLED` | The registry records a verified round trip and enables the scenario |

When the return shows tax payable, the export also needs the CA to acknowledge `BALANCE_PAYABLE_SECTION_140A`. [Section 140A](https://www.incometaxindia.gov.in/w/section-140a-61) requires tax, interest and fee to be paid before the return is furnished.

## Field completion

[The generated field mapping](m6a_field_mapping.md) lists every path the three synthetic scenarios produce. For each path it gives the schema status, type and validation, Velora source, declaration or evidence dependency, state and open issues.

- **Known** values come from the finalized draft. **Known zero** is a verified zero.
- **Zero by declaration** fills a required field only when a CA tax declaration establishes it. Examples are no salary (`salary = false`), no other-source income, `house_properties = 0`, and no other Chapter VI-A claim (`additional_exemptions_or_deductions = false`). Each basis is recorded in the coverage report.
- Optional fields without a value are omitted. **Not applicable** draft fields stay out of the document.
- **Missing** values block export. No field is filled to satisfy the schema.

**Aadhaar.** The validation rules require Aadhaar under Section 139AA in applicable cases. Velora records applicability but deliberately never collects the number. Every case with `aadhaar_applicable` true or unknown is therefore blocked. Collecting and protecting Aadhaar numbers is a separate production and legal decision.

## Creation metadata

The ITD ERI API specification includes error EF500059: "The software Id is not linked with the ERI". `SWCreatedBy` and `JSONCreatedBy` (`SW` followed by eight digits) therefore identify software registered with ITD. Strings in the official v1.2 Excel utilities show that they write ITD's own identifier (`SW90002526`). They compute `Digest` as Base64 HMAC-SHA256 with an embedded secret. M6A did not extract or use that secret.

- Velora reads its identity from `VELORA_ITD_SOFTWARE_REGISTRATION`, a JSON file that the deploying organization maintains. It records the identifier, the ERI registration reference, the registered entity, the attestor and the date. Velora refuses the official utility's identifiers.
- `Digest` is the schema-permitted literal `-`. Whether the portal accepts it from third-party software is not established, so it is part of the utility verification gate.
- `IntermediaryCity` comes from the CA with each export. `JSONCreationDate` is the export date in India time.
- `Form_ITRx` uses the fixed schema values. The ITR-1 description follows the ITD API sample. The ITR-4 description is Velora's own, and the schema checks only its length.
- Synthetic test registrations use `environment: SYNTHETIC_TEST`. Their files are named `…-SYNTHETIC-TEST-ONLY.json` and carry the `X-Velora-Synthetic-Metadata: true` header.

## D1 rounding

[`velora.official_rounding`](../velora/official_rounding.py) leaves the approved statutory computation unchanged. It derives the integer fields separately and records both representations.

| Status | Rule | Export |
| --- | --- | --- |
| `EXACT` | Every amount is already a whole rupee | Allowed |
| `UTILITY_ROUNDED_CONSISTENT` | Cess and gross tax are rounded field by field as the v1.2 workbook formulas do. The resulting balance and refund equal the Section 288B figures. | Allowed. The internal draft already requires CA acknowledgement of fractional values. |
| `SLAB_TAX_ROUNDING_UNVERIFIED` | Slab tax has paise. The utility fills that cell through a macro. | Blocked |
| `ROUNDING_CONFLICT` | The utility chain and Section 288B give different balances or refunds | Blocked |

Fixture `ROUND-PARITY-D1` has exact liability INR 74,895.60 and TDS INR 74,891. The three candidate representations of the balance are:
- Section 288B: **INR 0**.
- The utility chain (cess INR 2,881, liability INR 74,896, `ROUND(5, −1)`): **INR 10**.
- A literal reading of ITR-1 rules 105 and 106: **INR 5**.

The evaluation and the unit tests record all three. The conflict cannot be settled without evidence from the official utility or the portal. D1 cases stay blocked. NEW-03 and NEW-04, where slab tax has paise, also stay blocked. NEW-05, OLD-02 and ROUND-288A-02 are consistent and representable.

## Utility round trip

**Not performed, so no compatibility claim is made.** Two official utilities exist:
- The Windows utility 1.2.6 (`ITDe-Filing-2026-Setup-1.2.6`, archive SHA-256 in the source register) is a GUI installer. It cannot be driven unattended here.
- The ITR-1 and ITR-4 v1.2 Excel utilities can import and generate JSON only with VBA macros enabled. They select files through an interactive `msoFileDialogFilePicker`.

Installing software or enabling macros from downloaded workbooks is a security decision for the workstation owner. Neither was done.

Manual verification, on an isolated Windows workstation with synthetic data only:
1. Use the candidates in [`m6a_samples/`](m6a_samples/). Or download one from `GET …/official/candidate` for a finalized synthetic draft. Candidates omit `CreationInfo` and are named `NOT-FOR-FILING`.
2. Record the SHA-256 of the utility archive and workbook, and check them against the source register. Record the utility version and assessment year as the utility displays them.
3. Import the candidate (`ITR1_SALARY_INTEREST`, `ITR4_44AD`, `ITR4_44ADA`). Run the utility's validation, and record every error and warning verbatim.
4. Compare total income, slab tax, rebate, cess, interest, taxes paid, balance and refund, and for ITR-4 the Schedule BP receipts and profits. Note whether the utility accepts `Digest: "-"` or replaces it.
5. Generate the utility's JSON without submitting it. Compare the populated fields semantically with Velora's candidate. Keys, values and array contents must match. Byte equality is not required.
6. Repeat with a D1 fixture to observe the utility's balance. Do not log in, upload or submit.
7. Record the results, the evidence hash and the date in the capability registry. Only then, and only for the verified scenarios, can a release reviewer set `export: ENABLED`.

## Security and audit

- Only the assigned CA can evaluate, download candidates, create exports or download them. Only the assigned client can record a taxpayer confirmation, and only for a finalized draft. Other clients and other CAs receive 404.
- Evaluation responses carry gate states, paths and hashes, never PANs, accounts, contact details or the registration reference. Audit entries record identifiers and hashes only. Clients never receive export contents.
- `official_export_confirmations` and `official_exports` are append-only on SQLite and PostgreSQL (migration `006_m6a_official_export`).
- Each export stores its exact bytes, SHA-256 and provenance. The provenance covers the draft and finalization event, computation and declaration versions, mapping, rounding and rule versions, schema hash, register digests, registry and registration hashes, confirmation ID, evidence attestation, creation date, city and acknowledged warnings.
- Each download checks that the content hash is intact and that regeneration reproduces identical bytes. It checks that every gate still passes and that the registers and release configuration are unchanged. A superseded export is refused with HTTP 409, the refusal is audited, and its history remains.
- Audited events: `OFFICIAL_CANDIDATE_DOWNLOADED`, `OFFICIAL_TAXPAYER_CONFIRMATION_RECORDED`, `OFFICIAL_EXPORT_CREATED`, `OFFICIAL_EXPORT_DOWNLOADED`, and `…_REFUSED` for each refused operation.

## Verification

| Run | Result |
| --- | --- |
| M4C baseline in the M6A worktree (SQLite) | 110 run, OK, 2 skipped |
| Full suite with M6A, SQLite | 128 run, OK, 2 skipped (PostgreSQL schema isolation, vector retrieval) |
| Full suite with M6A, disposable PostgreSQL 18.4 cluster | 128 run, OK, 1 skipped (pgvector and Ollama retrieval; the cluster has no pgvector) |
| `test_m6a.py` | 18 OK |
| Independent QA suites (`test_m4qa_*.py`) | OK, engine fingerprints unchanged |
| `python -m velora.benchmark_tax` | 8 of 8 passed |
| `python demo.py` | Matches `docs/demo-output.json` |

The 18 M6A tests cover the following:
- ITR-1 with salary TDS and a refund.
- 44AD and 44ADA exports, each checked by the independent `velora_qa` schema and rule checker, with values compared semantically against the approved computation.
- Default blocking, the Aadhaar blocker, the evidence change that supersedes an export, and a change to the release configuration.
- Borrowed and malformed identifiers, a mismatched environment, an invalid city, the filing window, an unsupported scenario, the Section 140A acknowledgement, and role and cross-client denial.
- The append-only guards and the four rounding outcomes.
- The independent fixture sweep. Every ITR-1 fixture that the engine completes has 0 schema errors and 0 rule failures under the independent checker. D1, NEW-03, NEW-04 and ROUND-288A-01 stay blocked for their documented reasons.

Reproduce with the pinned schemas:

```powershell
$env:VELORA_ITR_SCHEMA_DIR = '.velora-dev/m3/official'
& $python -m unittest discover -s tests -p test_m6a.py -v
& $python -m unittest discover -s tests -v
```

## Remaining blockers

1. An ITD-assigned software identity linked to a registered ERI, held by the deploying organization.
2. An official utility round trip for each scenario, including whether `Digest: "-"` is accepted.
3. D1: settle the balance representation (INR 0, 10 or 5) using utility or portal evidence. Slab-tax paise rounding (Q3).
4. Aadhaar collection and protection, needed for most resident individuals.
5. Open research questions from M4: ITR-4 exclusions (Q1), the 44AD cash test (Q2) and receipt-mode classification (Q5).
6. The filing window closes on 31 December 2026. Revised returns and Section 234I remain out of scope.
