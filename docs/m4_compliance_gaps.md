# M4 compliance gap analysis (AY 2026–27)

This analysis compares the official requirements in `m4_statutory_research.md` with Velora M3 (`ay2026-27-m3-v2`) and Codex's M4 return mapping (`ay2026-27-return-v1`), as observed on 30-Dec-2026.

Severity levels:
- **High**: a wrong return figure or a filing could be accepted.
- **Medium**: the official utility or portal would reject the return, or a reviewer could be misled.
- **Low**: a usability or scope limitation.

| ID | Requirement | Current behaviour | Gap and impact | Severity | Owner and fix |
| --- | --- | --- | --- | --- | --- |
| G1 | ITR-4 rules 8 and 13: presumptive income must not exceed turnover or receipts | M3 computes and the CA can **approve** a computation with profit 15 L on receipts 10 L (D2). Codex's M4 draft blocks it (`presumptive_profit_over_receipts`). | An approved M3 computation that can never become a valid return. The report and readiness show the case as approved until a draft is generated. | Medium | Codex: add the check to `presumptive_income` (M3) as an INELIGIBLE finding, and bump the ruleset version. |
| G2 | Integer return fields and utility rounding (rules 25, 26, 105, 106) | M4 leaves out every paise-bearing field (cess, gross and net liability, total due) with only an INFO finding. `BalTaxPayable` uses the statutory M3 figure. | A complete return cannot be produced for most taxable cases. Balance or refund can differ from the utility by ₹10 (D1). | Medium (export is blocked today) | Codex: adopt the rounding policy in `m4_return_field_mapping.md` §1. Show the utility figure next to the statutory one. A CA policy decision is needed (Q4). |
| G3 | Required schema fields even when zero (all Chapter VI-A sections; ITR-4 salary and house-property heads) | NOT_APPLICABLE and unclaimed values are left out of the projection | A full return fails the `required` checks. 38 to 39 fields per form are affected (mostly the unclaimed Chapter VI-A sections in both the claimed and allowed blocks). | Medium (export is blocked) | Codex: project NOT_APPLICABLE amounts as `0` in the official projection only, keeping the internal state as it is. |
| G4 | `CreationInfo`, `Form_ITRx`, `SWCreatedBy` (ITD-assigned software ID), `Digest` | Not produced | Official JSON cannot be created | Medium (blocked by design) | Release process: obtain an ITD software ID and validate with utility 1.2.6. |
| G5 | Ruleset and source-register freshness | The M3 stale key includes the rules version, but not a hash of `tax-sources` or `return-sources` | A register edit without a version bump does not mark approvals stale | Low | Codex: include the register digests in `TaxContext.key` / `ReturnContext.key`. |
| G6 | ITR-4 eligibility exclusions (brought-forward loss; foreign income or signing authority) | M3 blocks both forms | Could refuse a valid ITR-4 filer | Low (conservative) | Research Q1 |
| G7 | 44AD ₹3 crore cash test: statute versus the utility label | M3 tests cash only | The portal might apply cash + other modes | Low to Medium | Utility round trip (Q2) |
| G8 | Slab tax with paise in `TotalTaxPayable` (VBA) | Unverified | ±₹1 differences cascading into cess | Low | Utility round trip (Q3) |
| G9 | Section 234I and revised returns after 31-Dec-2026 | Out of scope. M3 refuses filing dates after 31-Dec-2026. | None in scope. The window closes 31-Dec-2026, so new belated cases end tomorrow. | Info | Keep refusing. Do not extend the window in code. |
| G10 | ITR-4 HUF or firm 87A (rule 50) and 44ADA for an HUF (rule 212) | M3 refers HUF and firm cases to a CA, and blocks 44ADA for an HUF | None | — | — |
| G11 | The utility's ITR-1 `TotTaxPlusIntrstPay` omits 234I (formula `AO191`), which conflicts with rule 27 | Not relevant to belated or original returns | None in scope | Info | Note for revised-return support |
| G12 | Codex input patterns stricter than the schema (BSR code alphanumeric suffix; TDS codes such as `4BB`) | Rejected at input | A CA cannot record a valid alphanumeric BSR code | Low | Codex: widen `bsr_code` to `^[0-9]{3}[0-9A-Z]{4}$`. |

## Verified as compliant (independent evidence)

- Slab, rebate, marginal-relief (including the 12,70,580 / 12,70,590 boundary), cess, 288A/B, 234A/B/C/F, Rule 119A, the Section 207/208 exemptions, the 90% rule, the single 234C instalment for presumptive income, the 44AD / 44ADA limits and floors, the due-date receipt cut-off, the belated old regime and Form 10-IEA. Evidence: 35 matching hand-worked computation fixtures, 23 eligibility and regime fixtures, and 1,634 differential cases with no disagreement (`m4_independent_validation.md`).
- The return mapping's populated fields: 0 schema violations, and 0 failures across 34–39 cross-field rule checks per draft for supported ITR-1, 44AD and 44ADA fixtures (`tests/test_m4qa_schema.py::CodexMappingCompatibility`).

## Not demonstrated

- That the official offline utility (1.2.6) or the e-filing portal accepts any Velora-generated return. No complete return has been produced or uploaded, and no claim of official utility compatibility is made.
