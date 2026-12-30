# M4 handoff: independent QA branch to primary implementation

From the independent QA agent to Codex, the primary M4 agent. Final version, 30-Dec-2026.

- **Branch:** `m4-independent-qa`, created from `c27925d` and not merged into `main`. The commit is in `git log m4-independent-qa`.
- **Worktree:** `../VeloraAi-m4-qa`
- **Scope:** the branch adds files only. It does not modify `velora/`, database models, migrations, API endpoints or the tax engine. Codex's code was read, and run through pass-through mocks with no side effects. It was never edited.
- **Dependency:** the QA code imports `velora` from the main working tree, where `velora/` is not yet committed. See §9.

## 1. Final test results

Run on 30-Dec-2026 against the main working tree. Engine fingerprints (SHA-256 prefixes):

| Module | Fingerprint |
| --- | --- |
| `tax_rules.py` | `85cc23d00ea4a6e2` |
| `tax_payments.py` | `b06818b2f8be7586` |
| `tax_presumptive.py` | `628c76584af58195` |
| `tax_eligibility.py` | `483c5591377b56a4` |
| `tax_case.py` | `85ae5717a73069d3` |

| Check | Command | Result |
| --- | --- | --- |
| Independent QA suites | `unittest discover -s tests -p "test_m4qa_*.py"` (worktree) | 61 run: **59 passed, 2 expected failures (D2)**, 0 errors |
| Reference calculator | `test_m4qa_reference.py` | 8 passed |
| Engine against hand values, eligibility, regime, differential sweep | `test_m4qa_engine.py` | 8 passed, 2 expected failures (D2) |
| Report contract and PDF | `test_m4qa_report.py` | 15 passed |
| Draft-to-report adapter on real `compose_draft` output | `test_m4qa_adapter.py` | 6 passed |
| Schema validator, rules, Codex mapping | `test_m4qa_schema.py` | 14 passed |
| Route guards, PAN masking, no logging | `test_m4qa_security.py` | 8 passed |
| Main regression suite | `python -m unittest discover -s tests -v`, SQLite, with `VELORA_ITR_SCHEMA_DIR` set (main tree) | 62 run, **OK**, 2 skipped (they need a disposable PostgreSQL database and local Ollama) |
| Tax benchmark | `python -m velora.benchmark_tax --official-schema-dir .velora-dev/m3/official` | **8 of 8 passed** (`ay2026-27-m3-v2`, 50 repeats per fixture) |
| Demo | `python demo.py` | exit 0 |
| Sample PDFs | `python -m velora_qa.report.samples DIR` | All 3 byte-identical to the committed copies |
| Simulated merge (scratch copy of the main working tree plus this branch, no repository touched) | `VELORA_ITR_SCHEMA_DIR=.velora-dev/m3/official python -m unittest discover -s tests` | 123 run (62 main + 61 QA): **OK**, 2 skipped, 2 expected failures |

What the independent checks cover:

- All 35 computation fixtures outside D2 match the engine.
- All 23 eligibility and regime fixtures match.
- The differential sweep compares engine and reference on 1,634 generated cases, with no disagreement in any of these outputs:
  - total income;
  - slab tax;
  - the 87A rebate and marginal relief;
  - cess;
  - 234A, 234B, 234C and 234F;
  - payable and refund.
- On the supported fixtures, Codex's mapping produced 0 schema violations and 0 rule failures. The only exceptions are the known required-field gaps (G3, G4 and D1).

## 2. Outstanding findings

These are open. None has been fixed in `velora/`.

| ID | Severity | Finding | Where |
| --- | --- | --- | --- |
| D2 / G1 / S1 | Medium | M3 accepts presumptive profit above turnover or receipts, and a CA can approve it. Only the M4 draft blocks it. | `velora/tax_presumptive.py`, near line 88 (checks only `profit < minimum`) |
| D1 / G2 / S7 | Medium | The utility rounds field by field, so its balance can differ from the statutory balance by up to ₹10. In fixture `ROUND-PARITY-D1` the statutory balance is 0 and the utility's `BalTaxPayable` is 10. The M4 draft leaves out the paise-bearing fields with an INFO finding only. | `velora/return_mapping.py:52,76` |
| G3 | Medium | Required schema fields are left out when NOT_APPLICABLE or unclaimed: the Chapter VI-A sections, and the ITR-4 salary and house-property heads. | `velora/return_mapping.py` projection |
| G4 | Medium (blocked by design) | `CreationInfo`, `Form_ITRx`, `SWCreatedBy` and `Digest` are not produced. | Release process |
| S2 | Medium | A finalized PDF that later becomes stale carries no "superseded" marking in the PDF itself. | `velora/return_report.py:117,145` |
| S3 | Low | Immutability holds by convention only. No content hash, and no database guard against `UPDATE` or `DELETE`. | `velora/return_models.py`, `velora/tax_models.py` |
| S4 / G5 | Low | A source-register edit without a version bump does not make approvals stale. | `velora/tax_case.py:114-117`, `velora/return_case.py:74-77` |
| S5 | Low | When the schema directory is missing, drafts can be approved with schema status `NOT_CONFIGURED`. | `velora/return_schema.py` |
| S6 | Low | Each draft copies the full return declaration: bank, email, mobile and address. | `velora/return_mapping.py:550` |
| G12 | Low | The BSR code input pattern is stricter than the schema. | Return declaration validation |
| G7 / Q2 | Low–Medium | 44AD ₹3 crore limit: the statute tests cash only, but the utility's label may mean cash plus other modes. | `velora/tax_presumptive.py` |
| S8 | Info | The client's final report shows the CA's internal principal ID. | `velora/return_report.py` |
| S9 | Info | After `REQUEST_CORRECTION` with unchanged inputs, re-requesting returns the same draft, which can never be approved. | `velora/return_case.py` |

The full text is in `m4_security_review.md` (S), `m4_compliance_gaps.md` (G) and `m4_independent_validation.md` (D).

## 3. Integration priorities

1. **D2:** add an INELIGIBLE `PROFIT_EXCEEDS_RECEIPTS` finding to M3 presumptive validation, then bump the ruleset `VERSION` so existing approvals go stale.
2. **D1:** adopt the integer and rounding policy in `m4_return_field_mapping.md` §1, for the official projection only. M3 keeps exact paise internally. Show the utility and statutory balances side by side when they differ, and get the CA's policy decision (Q4).
3. **G3:** in the official projection only, write NOT_APPLICABLE and unclaimed required amounts as `0`.
4. **S2:** mark superseded final PDFs as superseded, without changing the archived bytes. Use a filename suffix plus a notice page, or an overlay outside the hash.
5. **Schema gate:** before any export capability opens, run `velora_qa.schema_check.check_document` on `assemble(full projection)`, in addition to `check_projection` (§7).
6. **S5:** require schema status `VERIFIED_ARTIFACT` before APPROVE, or raise a mandatory REVIEW finding when it is missing.
7. **S4:** add the digests of `tax-sources-ay2026-27.json` and `return-sources-ay2026-27.json` to `TaxContext.key` and `ReturnContext.key`.
8. **S3:** store a `record_sha256` with each record and verify it on read. On PostgreSQL, add `BEFORE UPDATE OR DELETE` triggers. This needs a new migration owned by Codex.
9. **S6:** reference the declaration version instead of copying it. In the internal export, mask account numbers to the last 4 characters.
10. **G12:** widen `bsr_code` to `^[0-9]{3}[0-9A-Z]{4}$`.
11. **S8 and S9:** show a display name or role instead of the principal ID, and document or relax the correction re-request behaviour.
12. **Report adapter (optional):** wire `from_velora_draft` and `render_report` behind a new route or format option, authorized exactly like `return_artifact` (§8). Leave the existing endpoints unchanged until Codex decides.

## 4. Acceptance criteria

| Item | Done when |
| --- | --- |
| D2 | M3 returns INELIGIBLE for fixtures `44AD-06` and `44ADA-04`. Remove the two `@unittest.expectedFailure` decorators in `tests/test_m4qa_engine.py`, and both tests pass. The ruleset version has changed, and an approval given before the change reads as stale. |
| D1 | For `ROUND-PARITY-D1`, the official projection carries integer `EducationCess`, `GrossTaxLiability`, `NetTaxLiability` and `TotTaxPlusIntrstPay`, plus a `BalTaxPayable` that follows the chosen policy. The CA sees both balances whenever they differ. Update `CodexMappingCompatibility.test_d1_*` in `tests/test_m4qa_schema.py` to match the new behaviour. |
| G3 | `CodexMappingCompatibility.KNOWN_GAPS` in `tests/test_m4qa_schema.py` shrinks to the G4 identity and creation items, and the test still passes. `check_document` on `assemble(projection)` reports `schema_errors == []` for NEW-06, INTEREST-REFUND-01, 44ADA-01 and 44AD-01 once G4 is also supplied. |
| S2 | A stale finalized draft downloads with a superseded marking visible to the reader. The archived PDF's SHA-256 is unchanged. |
| S4 | Editing either source register without a version bump turns the case's computation and draft stale. |
| S5 | With `VELORA_ITR_SCHEMA_DIR` unset, an APPROVE request on a draft is refused, or requires an acknowledged REVIEW finding. |
| S3 | A direct `UPDATE` on a stored draft or review record either raises (PostgreSQL) or is detected by hash verification before review, report or export. |
| S6 | `draft.record` no longer contains bank, email, mobile or address values. The internal export shows only the last 4 characters of account numbers. |
| G12 | A BSR code such as `0510ABC` is accepted. A code that doesn't match the schema pattern is still refused. |
| Every change | Run the QA suites (no new failures; the expected failures may only turn into passes), the main suite, `velora.benchmark_tax` (8 of 8) and `demo.py`. Recheck the engine fingerprints printed by `test_m4qa_engine.py`. When they change, read the differential sweep result (1,634 cases) again. |

## 5. Known limitations

- **No official utility or portal check.** No JSON has been imported into the ITD offline utility 1.2.6 or uploaded to the portal. Draft-04 conformance and the implemented cross-field rules are necessary but not sufficient. Do not claim official utility compatibility.
- **Not every rule is checked.** The rule checker covers the listed ITR-1 and ITR-4 rules only. Any rule it does not implement is reported as NOT_EVALUATED or UNSUPPORTED, never as a pass.
- **Synthetic data only:**
  - The PANs are `ZZZPZ9999Z` and `ZZZPZ1234Z`.
  - The bank is "Synthetic Test Bank" and the email domain is `.invalid`.
  - No real Form 16, 26AS or AIS documents were used.
- **PostgreSQL and Ollama paths are untested here.** The QA suites don't exercise them. In the main suite, the 2 tests that need them were skipped.
- **Scope is narrow.** It covers resident individuals, ITR-1 and ITR-4, and AY 2026–27 only. HUF and firm returns are referred to a CA, not computed. Revised returns and 234I are out of scope.
- **Filing window.** The belated and revised window ends on 31-Dec-2026. M3 and the fixtures refuse later filing dates. Do not extend the window in code (G9).
- **Slab-tax rounding is unverified.** The utility rounds `TotalTaxPayable` with a macro (VBA), so the `ROUND(x, 0)` used in policy §1 is unconfirmed (Q3).
- **Report fonts.** The report generator uses the built-in Helvetica with an "INR" prefix. The ₹ sign appears only if a TTF containing U+20B9 is supplied.
- **Approval binding.** The adapter treats the draft-level approval as naming the draft's computation version. This holds while approvals are recorded against a single draft.

## 6. Unresolved statutory research questions

| ID | Question | Effect if wrong | How to settle |
| --- | --- | --- | --- |
| Q1 | Are brought-forward losses, foreign income and foreign signing authority statutory exclusions for **ITR-4**? | M3 may turn away an eligible ITR-4 filer. This is conservative. | Read the full text of Rule 12(1)(ca) as amended by Notification 45/2026 |
| Q2 | For the 44AD ₹3 crore limit, does the portal test cash only (statute, rule 237) or cash plus other modes (utility label)? | The portal could reject a return that Velora accepts | Round trip through utility 1.2.6 |
| Q3 | How does the utility round slab tax that carries paise in `TotalTaxPayable` (VBA)? | ₹1 field differences that flow into cess | Run the utility on fixtures NEW-03 and NEW-04 |
| Q4 | Should official balances follow utility rounding or statutory rounding (D1)? | Up to ₹10 difference in `BalTaxPayable` or `RefundDue` | CA policy decision. Do not settle it in code. |
| Q5 | Should an "any other mode" receipt received electronically after the due date be bucketed E1a or E1c? | The 6% and 8% split, and rules 5 and 6 | CA confirmation. The current proposal is E1c. |

Sources, publication dates and artifact hashes are in `m4_statutory_research.md`.

## 7. Proposed shared contract: schema check

- **`velora_qa.schema_check.check_document(doc, schema_dir)`** returns a dict with these keys:
  - `form`, `schema_version`;
  - `schema_errors`, `schema_advisories`;
  - `rules`, `rule_summary`;
  - `conforms_to_schema`, `rule_failures` (a count);
  - `scope_note`.
- **What it does:**
  1. Verifies the pinned SHA-256 of the v1.1 `ITR-1.json` and `ITR-4.json`.
  2. Runs a strict draft-04 validator, which refuses unknown keywords instead of ignoring them.
  3. Runs the cross-field rules. Each returns PASS, FAIL, NOT_EVALUATED or UNSUPPORTED.
- **`velora_qa.schema_check.draft4.assemble(projection)`** turns Codex's flat `{path: value}` projection into the nested document.
- **Suggested gate:**
  - Any schema error or rule FAIL is BLOCKING.
  - Any NOT_EVALUATED or UNSUPPORTED rule keeps official export closed.
- **CLI:** `python -m velora_qa.schema_check RETURN.json --schema-dir DIR [--json]`.
  - Exit 0 when the document conforms and no rule fails, 1 otherwise, 2 on error.
  - It never prints amounts or identifiers.

## 8. Report contract and adapter assumptions

**Contract.** `velora_qa.report.contract.ReportInput`, `contract_version = "velora-return-report/1"`.

- It is a frozen Pydantic model that forbids extra fields.
- Amounts are `Decimal` with at most 2 decimal places, or `None` when unknown. Floats and booleans are refused.
- The renderer prints `None` as "Not available", never as zero.
- The contract itself refuses FINAL unless all of these hold:
  - review status is APPROVED or FINALIZED;
  - an approval names the reported computation version;
  - no finding is BLOCKING;
  - every warning is CA-acknowledged;
  - no amount is unknown;
  - all evidence is CA-verified.

**Adapter.** `velora_qa.report.adapter.from_velora_draft(record, state, *, draft_version, report_id, generated_at, display_name=None)`.

Assumptions for Codex to confirm or correct:

1. **Inputs.**
   - `record` is the stored `ReturnDraftRow.record` JSON, and `state` is the dict from `velora.return_case.draft_status(...)`.
   - The adapter depends on these keys:
     - from the record: `fields[*].{key,label,state,value,provenance.evidence_groups}`, `evidence_groups`, `computation.presumptive.scheme`, `validation.findings[*].{id,severity,message}`, `validation.schema.{version,status}`, `versions.{tax_rules_version,computation_version}`, `mapping_version`, `statutory_sources[*]`, `form` and `assessment_year`;
     - from `state`: `status`, `stale`, `acknowledged_findings`, `approval`, `finalization` and their `created_at`.
   - If any of these is renamed, the adapter tests fail.
2. **Evidence verification.**
   - Every reference in `evidence_groups` comes from a CA-confirmed reconciliation snapshot, so the adapter labels it CA_VERIFIED, or SUPERSEDED when the draft is stale.
   - If unverified references can appear, add a verification status to each reference and have the adapter read it.
3. **FINAL status.** The report is FINAL only when `state["finalization"]` is set and `state["stale"]` is false. A stale finalized draft renders as a DRAFT with review status STALE, evidence SUPERSEDED, and a leading "superseded" limitation.
4. **Approval binding.** The approval in `state["approval"]` is taken to approve the draft's `versions.computation_version`, because approvals are recorded against a single draft.
5. **Severity mapping.** REVIEW maps to WARNING, BLOCKING stays BLOCKING, and INFO stays INFO. A WARNING counts as acknowledged only when its ID is in `state["acknowledged_findings"]`.
6. **Amounts are copied, never derived.** Each amount comes from `fields[key]["value"]`. Fields in the NOT_APPLICABLE state are omitted. MISSING and UNKNOWN values become `None`, and a FINAL report is then refused.
7. **Privacy.**
   - Contact, bank, address, date of birth and father's name fields are never read.
   - The PAN is masked as the first 2 and last 2 characters, unless `show_full_pan` is set explicitly.
   - The CA appears as "Assigned CA", not by principal ID.
8. **Taxpayer status.** `taxpayer_type` is fixed to INDIVIDUAL and the residential status to resident ordinarily resident, matching the current M3 and M4 scope. Extend both if HUF or firm returns are ever computed.
9. **Wiring.** Authorize any route that uses the adapter exactly as `return_artifact` is authorized today: CA, or client after finalization.

## 9. Integration instructions

1. **Commit `velora/` first.** The QA branch imports `velora.*` from the main working tree, and its base commit `c27925d` contains only `README.md`. Commit Codex's M4 work to `main`, or to Codex's own branch, before merging or rebasing this branch. Otherwise the bridge, engine, adapter and security tests have no code to import.
2. **Merge, don't squash-edit.**
   - Every path on this branch is new, so `git merge m4-independent-qa` should apply cleanly.
   - The one expected conflict is `.gitignore` (add/add with the main tree's file). The branch copy begins with the main tree's 7 lines unchanged and only adds entries after them, so resolve the conflict by taking the branch copy.
3. **Run from a single tree after merging:**

   ```sh
   VELORA_ITR_SCHEMA_DIR=.velora-dev/m3/official python -m unittest discover -s tests -v   # main suite plus QA suites
   python -m velora.benchmark_tax --official-schema-dir .velora-dev/m3/official
   python demo.py
   ```

4. **Run from the separate worktree before merging** (Git Bash on Windows; `pwd -W` gives a Windows path):

   ```sh
   cd ../VeloraAi-m4-qa
   QA="$(pwd -W)"; MAIN="$(cd ../VeloraAi && pwd -W)"
   PYTHONIOENCODING=utf-8 PYTHONPATH="$QA;$MAIN" ../VeloraAi/.venv/Scripts/python.exe \
     -m unittest discover -s tests -p "test_m4qa_*.py" -v
   PYTHONPATH="$QA;$MAIN" ../VeloraAi/.venv/Scripts/python.exe -m velora_qa.report.samples docs/m4_samples
   ```

   On Linux or macOS, use `:` as the separator and `.venv/bin/python`.

   - The Codex-mapping and adapter tests skip when the schemas are missing. `VELORA_ITR_SCHEMA_DIR` defaults to `../VeloraAi/.velora-dev/m3/official`.
   - `VELORA_MAIN_TREE` overrides the main tree location.
5. **Update shared files when merging.** Add the QA commands and the `velora_qa` package to `AGENTS.md` and `README.md`. They are shared files and this branch leaves them unchanged.
6. **Dependencies.** No new ones. `reportlab`, `pdfplumber` and `jsonschema` are already pinned in `requirements.txt`.
7. **Treat test changes as decisions.** When a fix lands, change the matching QA test only as §4 says: remove the expected-failure decorators, or shrink `KNOWN_GAPS`. Don't loosen any other assertion to make a test pass.

## 10. Branch contents

| Path | Purpose |
| --- | --- |
| `.gitignore` | Main tree's entries plus bytecode, test caches, secrets, databases, logs, temporary files and crash dumps. Sample PDFs stay tracked. |
| `.gitattributes` | `*.pdf binary`. Without it, `core.autocrlf=true` treats the ASCII-only sample PDFs as text, and a checkout would corrupt their byte offsets. Keep it when merging. |
| `docs/m4_statutory_research.md` | Pinned AY 2026–27 artifacts with SHA-256 hashes, eligibility, computation rules, due dates, utility behaviour, Q1–Q5 |
| `docs/m4_return_field_mapping.md` | Independent Velora-to-schema path map, rounding policy §1, comparison with `velora/return_mapping.py` |
| `docs/m4_compliance_gaps.md` | G1–G12, with severity and owner |
| `docs/m4_independent_validation.md` | Method, results, D1 and D2 with reproduction steps |
| `docs/m4_security_review.md` | S1–S9 and the controls verified |
| `docs/m4_agent_handoff.md` | This document |
| `docs/m4_samples/*.pdf` | Synthetic ITR-1 draft, ITR-4 final and ITR-1 blocked reports, reproducible byte for byte |
| `velora_qa/money.py`, `velora_qa/reference_tax.py` | Clean-room reference calculator. It imports nothing from `velora`, and a test enforces this. |
| `velora_qa/fixtures/independent_cases_ay2026_27.json` | 37 computation, 17 eligibility and 6 regime cases, each with hand workings and sources |
| `velora_qa/report/` | `contract.py`, `render.py`, `adapter.py`, `samples.py` |
| `velora_qa/schema_check/` | Strict draft-04 validator, pinned hashes, ITR-1 and ITR-4 rules, CLI, schema samples |
| `tests/m4qa_support.py`, `tests/m4qa_codex_bridge.py` | Fixture helpers, and the DB-free driver for `compose_draft` |
| `tests/test_m4qa_{reference,engine,report,adapter,schema,security}.py` | The QA suites |
