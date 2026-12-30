"""Validate synthetic statutory examples and, optionally, inspect the public ITR schema contracts."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from .tax_explain import source_register
from .tax_payments import settlements
from .tax_presumptive import presumptive_income
from .tax_rules import AY, CREDIT_NAMES, D, VERSION, ZERO, income_breakdown, ordinary_tax, round10

FIXTURES = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "m3-calculation-cases.json"


def calculate(fixture: dict) -> dict:
    declarations = {"filing_due_date": "2026-07-31", "filing_date": "2026-07-10", "required_to_file": True,
                    "ordinary_interest_rules_apply": True} | fixture
    business = None
    if fixture.get("scheme"):
        declarations["presumptive"] = fixture["presumptive"] | {"sources": [{"fixture_id": fixture["id"]}]}
        base = D(fixture["receipt_base"])
        ad = fixture["scheme"] == "44AD"
        business, reasons = presumptive_income(fixture["scheme"], declarations, base if ad else None, base if not ad else None)
        if reasons:
            raise ValueError(f"{fixture['id']}: {reasons}")
    profit = D(business["declared_presumptive_income"]) if business else ZERO
    age, regime = fixture.get("age", "UNDER_60"), fixture["regime"]
    income, gross, total, issues = income_breakdown(D(fixture.get("salary", "0")), D(fixture.get("bank_interest", "0")),
                                                   profit, fixture.get("deductions", []), age, regime)
    if issues:
        raise ValueError(f"{fixture['id']}: {issues}")
    tax, amount = ordinary_tax(round10(total), regime, age)
    credits = {key: D(fixture.get("credits", {}).get(key, "0")) for key in CREDIT_NAMES}
    payments, blockers = settlements(amount, round10(total), gross, age, regime, declarations, credits,
                                     fixture.get("payments", {}), presumptive=bool(business))
    return income | tax | payments | (business or {}) | {"blockers": blockers}


def schema_contract(directory: Path) -> dict:
    result = {}
    for form in ("ITR-1", "ITR-4"):
        raw = (directory / f"{form}.json").read_bytes()
        schema = json.loads(raw)
        definitions = schema["definitions"]
        properties = {key for definition in definitions.values() if isinstance(definition, dict)
                      for key in definition.get("properties", {})}
        expected = {"TotalIncome", "TotalTaxPayable", "NetTaxLiability", "BalTaxPayable"}
        if form == "ITR-4":
            expected |= {"GrsTotalTrnOver", "GrsReceipt", "TotPersumptiveInc44AD"}
        if missing := expected - properties:
            raise ValueError(f"{form} schema fields absent: {sorted(missing)}")
        result[form] = {"sha256": sha256(raw).hexdigest(), "matched_field_names": sorted(expected)}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official-schema-dir", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeats", type=int, default=50)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    rows = []
    sources = source_register()
    for fixture in json.loads(FIXTURES.read_text(encoding="utf-8")):
        timings = []
        for _ in range(args.repeats):
            start = perf_counter_ns()
            actual = calculate(fixture)
            timings.append((perf_counter_ns() - start) / 1000)
        if any(rule not in sources for rule in fixture["rules"]):
            raise ValueError(f"{fixture['id']}: unknown source reference")
        expected = fixture["expected"]
        matches = {key: actual[key] is value if value is None else D(actual[key]) == D(value)
                   for key, value in expected.items()}
        rows.append({"id": fixture["id"], "passed": all(matches.values()), "expected": expected,
                     "actual": {key: actual[key] for key in expected}, "blockers": actual["blockers"],
                     "median_microseconds": round(median(timings), 2)})
    report = {"assessment_year": AY, "rules_version": VERSION, "repeats_per_fixture": args.repeats,
              "passed": sum(row["passed"] for row in rows), "fixtures": rows,
              "official_schema_contract": schema_contract(args.official_schema_dir) if args.official_schema_dir else None}
    output = json.dumps(report, indent=2) + "\n"
    if args.output:
        args.output.write_text(output, encoding="utf-8")
    print(output, end="")
    if report["passed"] != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
