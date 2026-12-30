"""CLI: python -m velora_qa.schema_check RETURN.json --schema-dir DIR [--json]

Exit status 0 when the document conforms and no implemented rule fails, 1 otherwise, 2 on usage
or input errors. Output names paths and rule identifiers only; field values are never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import SchemaUnavailable, check_document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m velora_qa.schema_check")
    parser.add_argument("document", help="return JSON document to check")
    parser.add_argument("--schema-dir", default=os.environ.get("VELORA_ITR_SCHEMA_DIR"),
                        help="directory with the official ITR-1.json and ITR-4.json (default: VELORA_ITR_SCHEMA_DIR)")
    parser.add_argument("--json", action="store_true", help="print the machine-readable report")
    args = parser.parse_args(argv)
    if not args.schema_dir:
        parser.error("supply --schema-dir or set VELORA_ITR_SCHEMA_DIR")
    try:
        with open(args.document, encoding="utf-8") as handle:
            document = json.load(handle)
        report = check_document(document, args.schema_dir)
    except (OSError, ValueError, SchemaUnavailable) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{report['form']} against schema v{report['schema_version']}: "
              f"{'conforms' if report['conforms_to_schema'] else 'does NOT conform'} "
              f"({len(report['schema_errors'])} errors, {len(report['schema_advisories'])} advisories)")
        for item in report["schema_errors"]:
            print(f"  schema  {item['keyword']:<20} {item['path']}")
        print("rules: " + ", ".join(f"{k} {v}" for k, v in sorted(report["rule_summary"].items())))
        for item in report["rules"]:
            if item["status"] in {"FAIL", "UNSUPPORTED"}:
                print(f"  {item['status']:<11} {item['rule']:<24} {item['message']}")
        print(report["scope_note"])
    return 0 if report["conforms_to_schema"] and not report["rule_failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
