"""Drive Codex's M4 ``compose_draft`` with engine output for a QA fixture (read-only; no DB).

The projection that ``compose_draft`` hands to ``check_projection`` is captured with a
pass-through ``mock.patch(wraps=...)``: behaviour is unchanged and no file is modified.
"""

from __future__ import annotations

import os
import uuid
from decimal import Decimal
from pathlib import Path
from unittest import mock

from m4qa_support import engine_inputs

_REPO = Path(__file__).resolve().parents[1]  # merged layout: velora/ sits beside tests/
MAIN = Path(os.environ.get("VELORA_MAIN_TREE", _REPO if (_REPO / "velora").is_dir() else _REPO.parent / "VeloraAi"))
SCHEMA_DIR = Path(os.environ.get("VELORA_ITR_SCHEMA_DIR", MAIN / ".velora-dev" / "m3" / "official"))


def available() -> bool:
    try:
        import velora.return_mapping  # noqa: F401
    except ImportError:
        return False
    return (SCHEMA_DIR / "ITR-1.json").exists() and (SCHEMA_DIR / "ITR-4.json").exists()


def _id(label: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "velora-qa:" + label))


def build(case: dict, *, details_changes: dict | None = None, business_changes: dict | None = None):
    """Return (draft_record, projection) for one fixture case."""
    from velora import return_mapping
    from velora.return_fixtures import return_details

    ctx = engine_inputs(case)
    for total in ctx.financial.profile["totals"].values():
        total.setdefault("provenance", [])
    regime = case["regime"]
    assessed = ctx.evaluate(regime)
    if assessed["computation"] is None:
        raise ValueError(f"{case['id']} is blocked in M3: {sorted(item['key'] for item in assessed['issues'])}")
    form = case["form"]
    scheme = case.get("scheme")
    computation = {"assessment_year": "2026-27", "target_form": form, "declaration_version": 1,
                   "declarations": ctx.declaration.record, "financial_snapshot_version": 1,
                   "financial_totals": ctx.financial.profile["totals"], "dated_payments": ctx.payments,
                   "statutory_sources": [], "eligibility": assessed["candidate_forms"],
                   "result": assessed["computation"], "issues": assessed["issues"]}
    details = return_details(scheme, salary=case.get("salary", "0"))
    details["employer_category"] = "OTH" if Decimal(case.get("salary", "0")) > 0 else "NA"
    if not scheme and Decimal(case.get("salary", "0")) == 0:
        details.pop("salary_parts", None)
    if Decimal(case.get("interest", "0")):
        details["interest_parts"] = {"savings": "0", "deposits": case["interest"]}
    if scheme and business_changes:
        details["business"].update(business_changes)
    groups, disclosures = [], []
    if Decimal(case.get("tds", "0")):
        gid = _id(case["id"] + ":tds")
        groups.append({"id": gid, "category": "tds", "amount": format(Decimal(case["tds"]), ".2f"), "currency": "INR",
                       "identity": {"reporting_entity": "PNEZ99999Z", "event_reference": None, "payment_date": None},
                       "sources": []})
        salary_tds = Decimal(case.get("salary", "0")) > 0
        disclosures.append({"group_id": gid, "schedule": "SALARY_TDS" if salary_tds else "OTHER_TDS",
                            "name": "Synthetic Deductor", "income_offered": case.get("salary") or case.get("interest"),
                            **({} if salary_tds else {"income_head": "OTHER_SOURCES", "tds_section": "94A",
                                                      "withholding_base": case.get("interest")})})
    for index, (paid_on, amount) in enumerate(case.get("advance", [])):
        gid = _id(f"{case['id']}:adv:{index}")
        groups.append({"id": gid, "category": "advance_tax", "amount": format(Decimal(amount), ".2f"), "currency": "INR",
                       "identity": {"reporting_entity": None, "event_reference": f"qa-adv-{index}", "payment_date": paid_on},
                       "sources": []})
        disclosures.append({"group_id": gid, "schedule": "PAYMENT", "bsr_code": "0999999", "challan_serial": str(index + 1)})
    details["credits"] = disclosures
    details.update(details_changes or {})
    declaration = {"id": _id(case["id"] + ":decl"), "version": 1, "actor_id": "qa-ca", "created_at": "2026-12-30T00:00:00Z",
                   "details": details, "basis": "Synthetic QA declaration",
                   "sources": [{"document_id": _id("doc"), "revision": 1}]}
    versions = {"financial_snapshot_id": "qa-financial", "financial_version": 1, "computation_id": "qa-computation",
                "computation_version": 1, "tax_declaration_version": 1, "tax_rules_version": "qa",
                "return_declaration_version": 1}
    captured = {}
    original = return_mapping.check_projection

    def capture(form_name, projection):
        captured.update({path: item["value"] for path, item in projection.items()})
        return original(form_name, projection)

    with mock.patch.dict(os.environ, {"VELORA_ITR_SCHEMA_DIR": str(SCHEMA_DIR)}), \
            mock.patch.object(return_mapping, "check_projection", side_effect=capture):
        from velora.return_schema import load_schema
        load_schema.cache_clear()
        record = return_mapping.compose_draft(computation=computation, versions=versions, declaration=declaration,
                                              expected_pan=details["pan"], groups=groups, stale_sources=[])
    return record, captured
