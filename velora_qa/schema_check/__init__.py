"""Return compatibility checks against the pinned AY 2026-27 ITR-1 / ITR-4 JSON schemas (v1.1).

Use ``python -m velora_qa.schema_check RETURN.json --schema-dir DIR``. Schemas are never
downloaded by this package: supply the official files and their SHA-256 must match.
Passing these checks shows draft-04 conformance and consistency with the rules implemented in
``rules.py``. It does not show acceptance by the official utility or the e-filing portal.
"""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

PINNED = {  # official file name -> (version, published, sha256)
    "ITR-1.json": ("1.1", "2026-06-30", "6a0ef9f64065431879dcc724869d8455a640bcf11279d1818eb19f11448ce763"),
    "ITR-4.json": ("1.1", "2026-06-30", "5e9af50083ad92faa684a02ae51693189b43df16b92c1da5a184026fc5cdc2ac"),
}


class SchemaUnavailable(RuntimeError):
    pass


def load_pinned(directory: str | Path, form: str) -> dict:
    name = f"{form}.json"
    path = Path(directory) / name
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise SchemaUnavailable(f"{name} not found in the schema directory") from exc
    digest = sha256(raw).hexdigest()
    if digest != PINNED[name][2]:
        raise SchemaUnavailable(f"{name} does not match the pinned v{PINNED[name][0]} artifact (sha256 {digest[:12]})")
    return json.loads(raw)


def detect_form(document: dict) -> str:
    itr = document.get("ITR") if isinstance(document, dict) else None
    if isinstance(itr, dict):
        if "ITR1" in itr:
            return "ITR-1"
        if "ITR4" in itr:
            return "ITR-4"
    raise ValueError("document has no ITR/ITR1 or ITR/ITR4 element")


def check_document(document: dict, schema_dir: str | Path) -> dict:
    from .draft4 import Validator
    from .rules import check_return, summary

    form = detect_form(document)
    validator = Validator(load_pinned(schema_dir, form))
    issues = validator.validate(document)
    rules = check_return(document)
    errors = [item for item in issues if item.severity == "ERROR"]
    return {
        "form": form, "schema_version": PINNED[f"{form}.json"][0],
        "schema_errors": [item.as_dict() for item in errors],
        "schema_advisories": [item.as_dict() for item in issues if item.severity == "ADVISORY"],
        "rules": [item.as_dict() for item in rules], "rule_summary": summary(rules),
        "conforms_to_schema": not errors,
        "rule_failures": sum(1 for item in rules if item.status == "FAIL"),
        "scope_note": "Draft-04 conformance and implemented cross-field rules only; official utility acceptance is not shown.",
    }
