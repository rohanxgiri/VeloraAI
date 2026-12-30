"""Generate docs/m6a_field_mapping.md from synthetic M6A artifacts and the pinned schemas.

Produce the artifacts first:
    VELORA_M6A_ARTIFACT_DIR=DIR VELORA_ITR_SCHEMA_DIR=SCHEMAS python -m unittest discover -s tests -p test_m6a.py
Then run:
    python scripts/generate_m6a_field_mapping.py DIR SCHEMAS docs/m6a_field_mapping.md
"""

import json
import re
import sys
from pathlib import Path

SCENARIOS = {"ITR-1": ["ITR1_SALARY_INTEREST"], "ITR-4": ["ITR4_44AD", "ITR4_44ADA"]}
STATE_TEXT = {"KNOWN": "Known", "ZERO": "Known zero", "ZERO_BY_DECLARATION": "Zero by declaration",
              "COMPUTED_OFFICIAL_ROUNDING": "Official rounding", "METADATA": "Metadata",
              "NOT_APPLICABLE": "Not applicable", "OPTIONAL_NOT_PROVIDED": "Optional, not provided",
              "MISSING": "Missing"}
GROUPS = {"return_declarations": "CA return declaration", "tax_declarations": "CA tax declaration",
          "salary_income": "Verified salary evidence", "bank_interest": "Verified interest evidence",
          "presumptive_receipts": "Verified receipts evidence", "tds": "Reconciled TDS", "tcs": "Reconciled TCS",
          "advance_tax": "Reconciled advance tax", "self_assessment_tax": "Reconciled self-assessment tax"}
NOTES = {
    "SWCreatedBy": "Needs the deploying organization's ITD-assigned ID. Not configured, so export stays blocked.",
    "JSONCreatedBy": "Same registration as SWCreatedBy.",
    "Digest": "The schema allows `-`. The utility uses a keyed HMAC that Velora cannot produce. Portal acceptance of `-` is unverified.",
    "Description": "Free text, checked only for length. The ITR-4 text is Velora's own.",
    "IntermediaryCity": "Supplied by the CA with each export request.",
    "JSONCreationDate": "Export date in India time. It must not be later than the computation's planned filing date.",
    "EducationCess": "Utility ROUND(x, 0). Exported only if the Section 288B balance agrees (D1).",
    "GrossTaxLiability": "Utility ROUND. See D1.",
    "NetTaxLiability": "See D1.",
    "TotTaxPlusIntrstPay": "See D1.",
    "BalTaxPayable": "The Section 288B and utility ROUND(x, -1) figures must agree. Section 140A warning if above zero.",
    "RefundDue": "The Section 288B and utility figures must agree.",
    "TotalTaxPayable": "Blocked when slab tax has paise, because the utility rounds it in a macro (Q3).",
    "GrsTotalTrnOverInCash": "Cash received after 31 March 2026 needs CA review.",
    "GrsTrnOverAnyOthMode": "The receipt-mode classification (Q5) is an open question.",
    "AssesseeVerPAN": "Must match the verified PAN from case intake.",
    "DOB": "Must agree with the age band used in the computation.",
}


def resolve(schema, node):
    while "$ref" in node:
        node = schema["definitions"][node["$ref"].rsplit("/", 1)[1]]
    return node


def describe(schema, path):
    node, mandatory = schema["properties"]["ITR"], True
    for key in path.strip("/").split("/")[1:]:
        node = resolve(schema, node)
        if key == "[]":
            node = node["items"]
            continue
        mandatory = mandatory and key in node.get("required", [])
        node = node["properties"][key]
    node = resolve(schema, node)
    merged = dict(node)
    for part in node.get("allOf", []):
        merged = resolve(schema, part) | merged
    rules = []
    kind = merged.get("type", "string")
    rules.append(kind if isinstance(kind, str) else "/".join(kind))
    if "enum" in merged:
        values = merged["enum"]
        rules.append("enum " + (", ".join(map(str, values)) if len(values) <= 6 else f"of {len(values)} codes"))
    for key, label in (("pattern", "pattern"), ("minimum", "min"), ("maximum", "max"), ("minLength", "minLen"),
                       ("maxLength", "maxLen")):
        if key in merged:
            value = merged[key]
            if key == "pattern" and value.startswith("|(\\s*("):
                rules.append("non-empty text")
            else:
                rules.append(f"{label} `{value}`" if key == "pattern" else f"{label} {value}")
    return ("Mandatory" if mandatory else "Conditional"), "; ".join(rules).replace("|", "\\|")


def normal(path):
    return re.sub(r"/\d+(?=/|$)", "/[]", path)


def table(form, artifacts, schema):
    rows = {}
    for scenario in SCENARIOS[form]:
        evaluation = json.loads((artifacts / f"{scenario}.evaluation.json").read_text())
        fields = json.loads((artifacts / f"{scenario}.fields.json").read_text())
        for item in evaluation["coverage"]["items"]:
            key = normal(item["path"])
            row = rows.setdefault(key, {"states": {}, "field": item["field"], "basis": set(), "groups": set(), "origin": None})
            row["states"][scenario] = STATE_TEXT[item["state"]]
            if item["state"] in {"ZERO_BY_DECLARATION", "METADATA"} and item["basis"]:
                row["basis"].add(item["basis"])
            field = fields.get(item["field"] or "")
            if field:
                row["origin"] = field["origin"]
                row["label"] = field["label"]
                row["groups"].update(field["evidence_groups"])
    lines = ["| Official path | Status | Type and validation | State by scenario | Source in Velora | Declaration or dependency | Unresolved |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    root = "/ITR/" + form.replace("-", "") + "/"
    for path in sorted(rows):
        row = rows[path]
        try:
            status, rules = describe(schema, path)
        except KeyError:
            status, rules = "Not in schema", ""
        states = "; ".join(f"{name.split('_', 1)[1] if form == 'ITR-4' else 'ITR-1'}: {state}"
                           for name, state in row["states"].items())
        source = (f"`{row['field']}` ({row.get('label', '')}, {row['origin'] or 'derived'})" if row["field"]
                  else "Velora metadata" if "/CreationInfo/" in path or "/Form_" in path else "Zero rule")
        dependency = "; ".join(sorted(GROUPS.get(group, group) for group in row["groups"])) or "; ".join(sorted(row["basis"]))
        leaf = path.rsplit("/", 1)[1]
        lines.append(f"| `{path.removeprefix(root)}` | {status} | {rules} | {states} | {source} | {dependency or '—'} | "
                     f"{NOTES.get(leaf, '')} |")
    unsupported = sorted(set(resolve(schema, schema["definitions"][form.replace("-", "")]).get("properties", {}))
                         - {path.removeprefix(root).split("/")[0] for path in rows} - {"CreationInfo"})
    lines.append("")
    lines.append("Top-level schedules not produced, which are outside the supported scope or not applicable to it: "
                 + ", ".join(f"`{name}`" for name in unsupported) + ".")
    return "\n".join(lines)


def main(artifacts, schemas, output):
    artifacts, schemas = Path(artifacts), Path(schemas)
    parts = ["# M6A official field mapping (AY 2026–27, schema v1.1)", "",
             "This file is generated by `scripts/generate_m6a_field_mapping.py` from the pinned schemas and from "
             "three synthetic finalized drafts: ITR-1 salary with TDS and a refund, ITR-4 Section 44AD, and ITR-4 "
             "Section 44ADA. See [M6A](m6a.md) for the policy. Paths are relative to `/ITR/ITR1/` or `/ITR/ITR4/`, "
             "and `[]` marks an array item.", "",
             "Status values: **Mandatory** means required at every level of the schema. **Conditional** means the field "
             "or one of its containers is optional, or required only when a schedule applies. States: **Known** is "
             "verified or declared data. **Known zero** is a verified zero. **Zero by declaration** is a zero the CA "
             "declared, and the basis is shown. **Official rounding** is a whole-rupee field derived under the D1 policy. "
             "**Not applicable** fields are omitted. **Missing** blocks export.", "",
             "Every exported field also depends on these gates: the current CA-approved computation, CA-verified "
             "evidence, the finalized draft and the taxpayer's confirmation of the exact representation.", ""]
    for form in ("ITR-1", "ITR-4"):
        schema = json.loads((schemas / f"{form}.json").read_text(encoding="utf-8"))
        parts += [f"## {form}", "", table(form, artifacts, schema), ""]
    parts += ["## Creation metadata (`CreationInfo`, both forms)", "",
              "| Field | Status | Type and validation | Source in Velora | Unresolved |", "| --- | --- | --- | --- | --- |",
              "| `SWVersionNo` | Mandatory | string; maxLen 10 | `software_version` from the operator-held ITD registration | — |",
              "| `SWCreatedBy` | Mandatory | pattern `[S][W][0-9]{8}` | `software_id` from the registration. The official utility's own IDs are refused. | " + NOTES["SWCreatedBy"] + " |",
              "| `JSONCreatedBy` | Mandatory | pattern `[S][W][0-9]{8}` | `json_created_by` from the registration | " + NOTES["JSONCreatedBy"] + " |",
              "| `JSONCreationDate` | Mandatory | pattern YYYY-MM-DD | Export date | " + NOTES["JSONCreationDate"] + " |",
              "| `IntermediaryCity` | Mandatory | string; maxLen 25 | The CA's export request | — |",
              "| `Digest` | Mandatory | pattern `-\\|.{44}` | The literal `-` (policy `SCHEMA_PLACEHOLDER`) | " + NOTES["Digest"] + " |",
              "",
              "## Conditional fields outside the synthetic scenarios", "",
              "| Field | Condition | Velora handling |", "| --- | --- | --- |",
              "| `PersonalInfo/AadhaarCardNo` | Section 139AA, unless an exemption applies | Velora never collects the number. If `aadhaar_applicable` is true or unknown, the field is missing and export is blocked. |",
              "| `ITR1_IncomeDeductions/OthersInc/OthersIncDtlsOthSrc[]` | Interest income | `SAV` and `IFD` rows from the declared interest split, checked against verified interest |",
              "| `Schedule80C` | Allowed Section 80C claim (old regime) | Instrument rows tied to the approved evidence revision |",
              "| `TDSonOthThanSals`, `ScheduleTCS`, `TaxPayments` / `ScheduleIT` | Reconciled credit events | CA disclosures (TAN, BSR code, challan serial) for each reconciled group |",
              "| `FilingStatus/F10IEA*`, `Form10IEA*` (ITR-4) | Old-regime election history | CA-declared acknowledgement numbers and dates. The current-year date must fall on or before the due date. |",
              "| `PersonalInfo/AlternateAddress`, `FilingStatus/AssesseeRep`, `SeventhProvisio139` details, Section 89 | Declared applicable | Referred to a CA and blocked in this prototype |",
              ""]
    Path(output).write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:4])
