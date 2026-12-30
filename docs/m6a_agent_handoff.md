# M6A handoff: official export backend to the frontend and integration agents

From the M6A backend agent, 30 December 2026, updated 31 December 2026 after the utility verification attempt. The milestone report is [m6a.md](m6a.md), and the verification attempt is recorded in [m6a_utility_roundtrip.md](m6a_utility_roundtrip.md).

- **Branch:** `m6a-official-export`, merged into `main` after the M1 to M5 workspace and the independent QA branch. Commit `66dadea` holds the M6A changes. Its parent `70d0a83` is an earlier snapshot of the M4C files.
- **Integration with M5A:** the M6A migration is `007_m6a_official_export`, and it follows `006_m5a_workspace`. The M6A backend made no frontend changes. The merge regenerated `frontend/src/api/schema.ts` from the combined API, and no screens use the official export routes yet.

## Utility verification update (31 December 2026)

- **Round trip not performed.** No isolated Windows environment was available, so no official code was executed and no compatibility is claimed. The artifacts were downloaded again and match the register. They carry no Authenticode or VBA signatures, and Defender found no threats.
- **Software ID correction.** The active utility identifier is `SW90002627`, not `SW90002526`. `velora.official_metadata` now refuses both and every earlier value.
- **New rounding blocker.** Rounding policy v2 adds `UTILITY_SLAB_ROUNDING_DIVERGENCE` for ITR-4 under the new regime, where the workbook's six separately rounded 5% layers differ from the statutory slab tax. `rounding.comparison.utility_slab_tax` gives both values.
- **Registry.** Version `m6a-2` records `NOT_PERFORMED` with the evidence hashes. Export stays `DISABLED`. This release configuration change supersedes any earlier snapshot.
- **No API shape change.** The frontend needs no regeneration. Display the new finding ID like the other rounding findings.
- **Filing window.** From 1 January 2027 the `FILING_WINDOW` gate refuses every AY 2026–27 export.

## API changes

Every route is under `/cases/{case_id}/return/drafts/{draft_id}`. In the access column, "CA" means the assigned CA. The handler returns 404 to any other CA or client.

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /official` | CA | Full evaluation, including levels, gates, blockers, findings and warnings. It also returns coverage (path, state and basis, without values), the rounding comparison, schema, rules, creation metadata status, registry, confirmation and evidence. |
| `GET /official/candidate` | CA | Complete document without `CreationInfo`, for an offline utility comparison only. Named `…NOT-FOR-FILING.json`, with header `X-Velora-Official-Export: false`. Audited. 409 unless the draft is finalized, current, evidence-verified and schema-valid. |
| `GET /official/taxpayer-confirmation` | CA, or the client after finalization | Statement text and version, `draft_version`, `body_sha256`, `confirmation_available` and the existing confirmation |
| `POST /official/taxpayer-confirmation` | Client only | `{draft_version, body_sha256, statement_version: "M6A-TAXPAYER-1", accepted: true}`. Returns 409 for a stale version or hash, 422 if `accepted` is false and 403 for a CA. Idempotent. |
| `POST /official/exports` | CA | `{intermediary_city, reason, acknowledged_warnings: []}`. Returns 201 when created, 200 for an identical repeat, and 409 with `{message, blockers, warnings, levels, gates}` when refused. The refusal is audited. |
| `GET /official/exports` | CA | Paginated history with `current`, `checks` and `blockers`. Never includes contents. |
| `GET /official/exports/{export_id}` | CA | Exact stored bytes after re-verification. Headers: `X-Velora-Export-Sha256`, `X-Velora-Synthetic-Metadata`, `X-Velora-Government-Filing: unsupported`. Returns 409 when superseded. |

Changes to existing routes:
- `GET /export-capabilities` now evaluates the gates. `official_itr_json` is a `bool`. `official_export_status` is `BLOCKED_UNVERIFIED`, `AVAILABLE` or (in the embedded draft view only) `NOT_EVALUATED`. New fields: `government_filing`, `scenario`, `levels`, `gates`. `official_blockers` now lists gate IDs instead of the three fixed M4 strings.
- `GET /export?format=official` serves the newest current export snapshot. Otherwise it returns 409 with the capability detail and `official_itr_json: false`.
- `GET /return/readiness`: `official_export_allowed` is now a `bool`. It is true only while a current finalized draft has an export snapshot. `filing_ready` is always false.
- The embedded `export_capabilities` in draft views reports only the global gates (registration and registry), with no case database checks.

## Frontend implications

- Show the five levels separately. Never present "export available" as filing. Always show "Government filing: unsupported".
- Show gate messages from `gates[*].message`. Show `findings` for detail, such as `AADHAAR_NUMBER_NOT_COLLECTED`, `ROUNDING_CONFLICT`, `SLAB_TAX_ROUNDING_UNVERIFIED` and `UTILITY_SLAB_ROUNDING_DIVERGENCE`. For D1, show `rounding.statutory_section_288b`, `rounding.official` and `rounding.literal_rule_105_106` side by side.
- Taxpayer flow: once the CA finalizes, the client sees the statement and confirms it with the returned `body_sha256`. Any later change produces a new hash, so ask the client to confirm again. No notification is sent for this step yet. Add a prompt in the client view.
- Coverage states for labels: `KNOWN`, `ZERO`, `ZERO_BY_DECLARATION` (show the basis), `COMPUTED_OFFICIAL_ROUNDING`, `METADATA`, `NOT_APPLICABLE`, `OPTIONAL_NOT_PROVIDED`, `MISSING`.
- When `warnings` contains `BALANCE_PAYABLE_SECTION_140A`, require an explicit CA checkbox, then send it in `acknowledged_warnings`.
- Label synthetic exports clearly by environment. Do not surface the candidate download to clients.

## Configuration

| Variable | Purpose |
| --- | --- |
| `VELORA_ITR_SCHEMA_DIR` | Pinned v1.1 schemas. Required for any representation. |
| `VELORA_ITD_SOFTWARE_REGISTRATION` | Path to the operator's registration JSON. Unset by default, which keeps export blocked. |
| `VELORA_OFFICIAL_CAPABILITY_REGISTRY` | Optional alternative registry path. Defaults to `docs/official-export-capabilities-ay2026-27.json`. |

## Open items for the next agent

1. Run the manual procedure in [m6a_utility_roundtrip.md](m6a_utility_roundtrip.md#manual-verification-procedure) in an isolated Windows virtual machine with licensed Excel and the clock set to 10 July 2026. Then record the results, screenshots and hashes in `docs/benchmarks/m6a-utility-roundtrip.json` and the registry. Rerun `scripts/m6a_static_utility_analysis.py` if ITD publishes new workbooks.
2. Decide D1 and the ITR-4 layered slab tax from that evidence. If the utility representation is confirmed, extend `velora.official_rounding` with a new policy version. Keep both representations visible.
3. Decide on Aadhaar collection with legal input before removing the blocker.
4. Add a client notification when a taxpayer confirmation is pending, using the existing notification transitions in the same transaction.
5. Regenerate `docs/m6a_field_mapping.md` with `scripts/generate_m6a_field_mapping.py` after changing the mapping.
