# M3A ITR-1 eligibility and tax computation

The API evaluates the notified AY 2026–27 ITR-1 and ITR-4 conditions and reports each form separately. M3A computes ordinary salary, qualifying employer pension and ordinary domestic bank interest for an eligible resident individual. It applies one standard deduction across salaries, plus documented Section 80C, 80TTA or 80TTB claims when allowed. The comparison endpoint computes each available regime without electing one. The selected option, eligibility basis and findings are versioned.

The evidence and reconciliation workflows remain independent stages. The tax workflow reads verified totals and payment events. The assigned CA records an interview or evidence basis for the statutory declarations and specifies whether each income or credit category exists. Amount claims and source links remain tied to current case document revisions. The CA can re-evaluate eligibility without supplying declarations. The checklist requests case-specific evidence and drops the generic AIS requirement when statutory review is activated. Unresolved reconciliation conflicts continue to block calculations.

The API stores the declaration, reconciliation version, computation inputs and breakdown, statutory citations, outcome and review. An edit can make the current computation stale even when it previously passed approval. Old versions retain the decision and supporting values. Partial previews can show verified income and slab tax with an unknown settlement. Approval requires a complete, current computation. Return and filing readiness remain separately blocked.

## Synthetic salary case

Create an AY 2026–27 ITR-1 case with salary disclosed, interest, business and tax credits set to false, residency set to true, and unsupported income set to false. Upload a synthetic Form 16 containing an AY line, a fictional TAN and gross salary INR 1,285,000. Confirm its gross salary and TAN through the fields endpoint, then accept the document. Use the assigned CA token and set `$caseUrl` as in the [API walkthrough](../README.md).

```powershell
$declaration = @'
{
  "expected_version": 0,
  "basis": "Confirmed the synthetic taxpayer interview and reviewed the Form 16.",
  "declarations": {
    "taxpayer_type": "INDIVIDUAL",
    "residence": "ROR",
    "age": "UNDER_60",
    "salary": true,
    "ordinary_salary_pension_only": true,
    "interest": false,
    "business": "NONE",
    "house_properties": 0,
    "capital_gains": "NONE",
    "agricultural_income": "0",
    "foreign_income_assets_or_signing_authority": false,
    "carried_or_carryforward_loss": false,
    "company_director": false,
    "unlisted_equity": false,
    "section_194n": false,
    "deferred_esop": false,
    "special_rate_or_prohibited_income": false,
    "other_form_exclusion": false,
    "other_ordinary_income": false,
    "additional_exemptions_or_deductions": false,
    "deductions": [],
    "regime": "NEW",
    "old_regime_option": "AVAILABLE",
    "filing_due_date": "2026-07-31",
    "filing_date": "2026-07-10",
    "required_to_file": true,
    "ordinary_interest_rules_apply": true,
    "credit_status": {
      "tds": "NONE", "tcs": "NONE", "advance_tax": "NONE", "self_assessment_tax": "NONE"
    }
  }
}
'@
Invoke-RestMethod "$caseUrl/tax/declarations" -Method Put -Headers $ca -ContentType 'application/json' -Body $declaration
Invoke-RestMethod "$caseUrl/tax/regimes" -Headers $ca | ConvertTo-Json -Depth 15
$preview = Invoke-RestMethod "$caseUrl/tax/computations" -Method Post -Headers $ca
$preview.result | ConvertTo-Json -Depth 15
$decision = @{ decision = 'APPROVE'; reason = 'Checked the synthetic workings and supporting evidence' }
Invoke-RestMethod "$caseUrl/tax/computations/$($preview.id)/review" -Method Post -Headers $ca `
  -ContentType 'application/json' -Body ($decision | ConvertTo-Json)
```

This example gives INR 1,210,000 taxable income, INR 61,500 slab tax, INR 51,500 marginal relief, and INR 400 cess. The INR 10,400 before credits and interest is above the advance tax threshold. With no advance payments, the computed balance is INR 11,340 after interest and rounding.

## Scope limits

House property calculations, capital gains including otherwise permitted Section 112A, agricultural income, family pension, other ordinary sources, foreign income and losses need referral. The old regime supports the three deduction sections named above. Other exemptions and deductions, including Section 89 relief and employer NPS deductions, need referral. The aggregate of all TDS or TCS statements is not treated as a second credit. The amount used for each included self-assessment payment must be the tax principal. Interim payments requiring staged interest or allocation remain partial. See the [statutory rules](tax_rules.md) and [test results](tax_validation.md).
