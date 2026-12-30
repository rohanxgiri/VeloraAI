# M4 independent tax validation report

This is a clean-room validation of the M3 tax engine (`ay2026-27-m3-v2`) and the M4 return mapping. It was run on 30-Dec-2026 on branch `m4-independent-qa`. The engine was not modified, patched or used to derive any expected value.

## Method

1. **Hand-worked fixtures.** `velora_qa/fixtures/independent_cases_ay2026_27.json` holds 37 computation cases (2 of them the D2 discrepancy), 17 eligibility cases and 6 regime cases. Each records its arithmetic (`workings`) and the provision IDs it relies on (`sources`).
2. **Clean-room reference.** `velora_qa/reference_tax.py` uses exact rational arithmetic, imports nothing from `velora`, and reproduces every hand value. It also models the v1.2 utility's per-field rounding for return-parity checks.
3. **Engine under test.** `velora.tax_case.TaxContext.evaluate` was driven with in-memory rows equivalent to a reconciled, CA-declared case (`tests/m4qa_support.py`), so the full eligibility, regime, income, tax, settlement and presumptive path runs without a database.
4. **Differential sweep.** The engine and the reference were compared component by component:
   - 1,134 salary boundary points (24 edges × 8 offsets × 2 regimes × 3 ages, keeping only non-negative salaries);
   - 300 random credit, advance-tax and filing-date cases;
   - 200 random 44AD/44ADA receipt mixes.
5. **Return mapping.** Codex's `compose_draft` was run on engine output for selected fixtures. The projection was checked with a strict draft-04 validator (cross-checked against `jsonschema`) and with cross-field rules tagged with official validation rule numbers.

Engine files tested, by SHA-256 prefix:
- `tax_rules.py` 85cc23d00ea4a6e2
- `tax_payments.py` b06818b2f8be7586
- `tax_presumptive.py` 628c76584af58195
- `tax_eligibility.py` 483c5591377b56a4
- `tax_case.py` 85ae5717a73069d3

The test run prints these values, so you can tell whether a later run tested a different engine.

## Results

| Suite | Result |
| --- | --- |
| `tests/test_m4qa_reference.py` (reference against hand values, rounding primitives, money formatting) | 8 passed |
| `tests/test_m4qa_engine.py` (engine against hand values, eligibility, regime, differential sweep) | 8 passed, 2 expected failures (D2) |
| `tests/test_m4qa_report.py` (PDF contract and rendering) | 15 passed |
| `tests/test_m4qa_schema.py` (validator, rules, Codex mapping) | 14 passed |
| `tests/test_m4qa_adapter.py` (draft record to report contract, on real `compose_draft` output) | 6 passed |
| `tests/test_m4qa_security.py` (route authorization guards, PAN masking, no logging) | 8 passed |
| All QA suites together (`-p "test_m4qa_*.py"`) | 61 run: 59 passed, 2 expected failures |
| Main suite (`python -m unittest discover -s tests -v`, SQLite, `VELORA_ITR_SCHEMA_DIR` set) | 62 run, OK, 2 skipped (PostgreSQL- and Ollama-only) |
| `python demo.py` | exit 0 |
| `python -m velora.benchmark_tax --official-schema-dir …` | 8 of 8 fixtures passed |

All 35 non-D2 computation fixtures and all 23 eligibility and regime fixtures match the engine. The differential sweep (1,634 cases) found **no** disagreement in total income, slab tax, rebate, marginal relief, cess, 234A/B/C, 234F, payable or refund.

## Discrepancies

### D1: statutory balance against utility field rounding (return compatibility)

- **Fixture:** `ROUND-PARITY-D1`. Salary ₹13,55,100, new regime, TDS ₹74,891, filed 10-Jul-2026.
- **Statutory (expected = engine):**
  - Total income ₹12,80,100.
  - Tax ₹72,015 plus cess ₹2,880.60 = ₹74,895.60.
  - Balance ₹4.60, which rounds to **₹0** under Section 288B.
- **Utility v1.2 (expected for the return fields):**
  - Cess `ROUND(2,880.60, 0)` = ₹2,881, so liability is ₹74,896.
  - `BalTaxPayable = ROUND(5, −1)` = **₹10**.
- **Actual M4:** `EducationCess`, `GrossTaxLiability`, `NetTaxLiability` and `TotTaxPlusIntrstPay` are left out of the official projection, with an INFO finding. `BalTaxPayable` is 0.
- **Impact:** a return built from these figures would fail ITR-1 rules 26 and 105/106 once the missing cells are filled. No tax is misstated under the statute.
- **Reproduce:** `python -m unittest tests.test_m4qa_engine.EngineAgainstHandValues.test_d1_engine_follows_statute_not_utility_rounding tests.test_m4qa_schema.CodexMappingCompatibility.test_d1_paise_fields_are_dropped_not_rounded`.
- **Sources:**
  - Sections 288A and 288B.
  - Utility v1.2 formulas `AO180`, `AO181` and Taxes Paid `I9`/`I10` (`m4_statutory_research.md` §5).
  - ITR-1 rules 26, 105 and 106.

### D2: declared presumptive profit above turnover or receipts (statutory validation)

- **Fixtures:**
  - `44AD-06`: receipts ₹10,00,000 (Rule 6ABBA), declared ₹15,00,000.
  - `44ADA-04`: the same figures under 44ADA.
- **Expected:** blocked. ITR-4 rule 8 (44AD) and rule 13 (44ADA) are Category A errors.
- **Actual M3:** `COMPLETE_PREVIEW` with total income ₹15,00,000, and the CA can approve it.
- **Actual M4:** the draft is BLOCKED (`presumptive_profit_over_receipts`), so the return layer contains it.
- **Reproduce:** `python -m unittest tests.test_m4qa_engine.EngineAgainstHandValues.test_d2_44ad_profit_above_turnover_is_rejected` (marked `expectedFailure`; a fix is reported as an unexpected success).
- **Recommended fix (for Codex, not applied):** in `velora/tax_presumptive.py`, after the minimum check, add an INELIGIBLE finding when `profit > base`, then bump `VERSION` and the source register.

### Fixture corrections made during the run (QA-side, not engine defects)

- My first versions of ELIG-03, ELIG-04 and ELIG-13 left out the CA's declared total income for referral cases. The engine correctly returns `INSUFFICIENT_INFORMATION` until that figure is given, so the fixtures now include it.

## Not covered

- Velora's PostgreSQL-only paths, the live API and real OCR or Ollama. The two main-suite skips need `VELORA_TEST_POSTGRES_URL` and a local model.
- HUF and firm computation, 44AE, Section 89, house property, 112A and revised returns. All of these are outside the supported scope and are referred to a CA.
- Official utility or portal acceptance (see `m4_compliance_gaps.md`).

## How to rerun

From the worktree root, using the main project's virtual environment:

```powershell
$main = (Resolve-Path ..\VeloraAi).Path   # the main working tree, beside this worktree
$env:PYTHONPATH = "$PWD;$main"
$env:VELORA_ITR_SCHEMA_DIR = "$main\.velora-dev\m3\official"
& "$main\.venv\Scripts\python.exe" -m unittest discover -s tests -p "test_m4qa_*.py" -v
```
