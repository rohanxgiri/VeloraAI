# M3B ITR-4 presumptive computation

M3B reuses the M3A computation, evidence and approval workflow. It supports an ordinarily resident individual using either Section 44AD for an eligible business or Section 44ADA for a supported specified profession. Salary, qualifying pension and ordinary domestic bank interest can coexist with the supported presumptive income. HUFs, eligible non-LLP firms, Section 44AE and mixed presumptive schemes need referral.

## Receipts and elections

- Use the verified turnover summary or professional receipts summary as the annual base. The CA records the base in receipt buckets and attaches current verified ledger or equivalent evidence. Buckets cover the complete base, including outstanding amounts. A bucket can combine receipts with the same classification and date. Entries in `OTHER` must be identified as outside the qualifying electronic modes and different from cash or deemed cash.
- Sections 44AD and 44ADA both test cash received during the financial year, including non-account-payee cheques and drafts. The raised thresholds apply at cash shares of up to five percent. The 44AD minimum is six percent on qualifying receipts during the financial year or before the Section 139(1) deadline and eight percent on the remainder. The 44ADA minimum is half of verified professional receipts.
- The CA confirms the eligible activity, applicable 44AD history and restricted deductions, and the profit declared by the taxpayer. A higher profit is used as declared. An amount below the prescribed minimum requires referral. A business turnover number alone cannot establish profit.
- A business regime election records the prior state and any current election action. Attach verified Form 10-IEA evidence for a current or prior election, including the current filing date when applicable. The engine checks the declared due date, withdrawal, and the effect of an old election continuing into the current year.

## Synthetic Section 44AD case

Use the [ITR-1 declarations example](m3a.md) as a base. Set the case target to ITR-4, disclose business, set salary and interest to false, and verify a synthetic Business Turnover Summary with a unique business reference and INR 20,000,000 gross turnover. In the declaration, set `salary` to false, `business` to `44AD`, and `filing_due_date` to `2026-08-31`. Add the following objects, using the actual verified document ID and revision.

```json
{
  "business_election": {"prior_state": "DEFAULT_NEW", "action": "NONE"},
  "presumptive": {
    "business_kind": "ELIGIBLE_BUSINESS",
    "history_44ad_reviewed": true,
    "claims_44ad_excluded_deduction": false,
    "declared_profit": "1250000",
    "sources": [{"document_id": "00000000-0000-0000-0000-000000000000", "revision": 3, "page": 1}],
    "receipt_buckets": [
      {"mode": "CASH", "amount": "800000", "received_on": "2026-02-10"},
      {"mode": "ECS", "amount": "19200000", "received_on": "2026-02-10"}
    ]
  }
}
```

This example produces a minimum of INR 1,216,000 and uses the CA-confirmed INR 1,250,000 profit. Under the new regime the balance at the declared July filing date is INR 54,600, including the March-only Section 234C charge and Section 234B interest. Generate and review the preview using the same endpoints as M3A.

For Section 44ADA, supply `professional_receipts` evidence, `business` equal to `44ADA`, and set `business_kind` to `SPECIFIED_PROFESSION`. Use the listed professions in the declaration schema. Unlisted and mixed activities need referral. See the [rules and official sources](tax_rules.md) and the [test and benchmark report](tax_validation.md).
