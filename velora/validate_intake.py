"""Reproduce the M2A inspection of M1B benchmark misses and bank layouts."""

import argparse
import json
from pathlib import Path

from .datasets import local_probes
from .evaluation_fixtures import fixture
from .ocr import RapidOcr
from .pdf_ingest import extract_pdf
from .structured import extract_fields


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--datasets", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    project = Path(__file__).resolve().parent.parent
    baseline = json.loads((project / "docs/benchmarks/m1b-rapidocr.json").read_text(encoding="utf-8"))
    labels = {row["file"]: row for row in json.loads((args.fixtures / "manifest.json").read_text(encoding="utf-8"))}
    provider = RapidOcr()
    misses = []
    for record in baseline["records"]:
        missing = [key for key, outcome in record["fields"].items() if outcome != "exact"]
        if not missing:
            continue
        low_quality = extract_pdf((args.fixtures / record["file"]).read_bytes(), ocr=provider)
        digital_data, _ = fixture(record["expected_kind"], "digital", evaluation=True)
        native = extract_pdf(digital_data)
        fields = extract_fields(low_quality.document_id, low_quality.kind, low_quality.pages)
        control = extract_fields(native.document_id, native.kind, native.pages)
        for key in missing:
            field = fields[key]
            expected = labels[record["file"]]["fields"][key]
            misses.append({
                "file": record["file"], "field": key, "expected": expected, "ocr_value": field["value"],
                "field_reason": field["reason"], "source_count": len(field["sources"]),
                "clean_native_value": control[key]["value"], "clean_native_matches": control[key]["value"] == expected,
                "page_status": [page["status"] for page in low_quality.pages],
            })
    datasets = json.loads((args.datasets / "manifest.json").read_text(encoding="utf-8"))
    bank = next(item for item in datasets if item["repo"].endswith("Indian-Bank-Statements"))
    probes = local_probes(bank, args.datasets / "Indian-Bank-Statements", provider)
    report = {"ocr_provider": provider.version, "baseline_misses": misses, "bank_layout_probes": probes}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Inspected {len(misses)} benchmark misses and {len(probes)} bank layout probes.")


if __name__ == "__main__":
    main()
