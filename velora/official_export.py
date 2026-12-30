"""Deterministic official AY 2026-27 ITR JSON generation behind explicit release gates.

The builder completes the field projection of a finalized internal draft. It does this only
with values that are known, computed, or provably zero from a CA declaration. It never fills
a required field to satisfy the schema. Each gate is reported separately so the CA can see why
export is or is not available. Government filing is outside this module's scope.
"""

import json
import os
from copy import deepcopy
from datetime import date, datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

from jsonschema import Draft4Validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import CaseRow, iso_time
from .official_capability import registry_status, scenario_of, utility_verified
from .official_metadata import (DIGEST_PLACEHOLDER, creation_info, form_block, public_status, registration_status,
                                valid_city)
from .official_models import OfficialConfirmationRow, OfficialExportRow
from .official_rounding import POLICY_VERSION as ROUNDING_POLICY, represent
from .official_rules import RULESET, check as check_rules
from .register_artifacts import RETURN_REGISTER, TAX_REGISTER, register_digest
from .return_case import (ReturnContext, context as return_context, credit_events, declaration_sources,
                          declaration_view, draft_status, review_events)
from .return_evidence import evidence_status
from .return_mapping import compose
from .return_models import ReturnDeclarationRow, ReturnDraftRow
from .return_privacy import minimise_draft
from .return_schema import MAPPING_VERSION, load_schema
from .tax_case import current_sources
from .tax_models import TaxComputationRow

ENGINE_VERSION = "ay2026-27-official-export-v1"
STATEMENT_VERSION = "M6A-TAXPAYER-1"
STATEMENT = ("I have reviewed the finalized return draft prepared for me for assessment year 2026-27. "
             "To the best of my knowledge, its income, deductions, taxes paid and personal details are "
             "correct and complete. I authorise my assigned chartered accountant to prepare the official "
             "return file from this draft. I understand that this confirmation does not file or verify "
             "my return with the Income Tax Department.")
LAST_FILING_DATE = date(2026, 12, 31)  # Section 139(4) for AY 2026-27; revised returns are out of scope.
IST = ZoneInfo("Asia/Kolkata")
TAX_OVERRIDES = ("TotalTaxPayable", "Rebate87A", "TaxPayableOnRebate", "EducationCess", "GrossTaxLiability",
                 "Section89", "NetTaxLiability", "TotalIntrstPay", "TotTaxPlusIntrstPay")
SALARY_HEADS = {"GrossSalary", "NetSalary", "DeductionUs16", "DeductionUs16ia", "IncomeFromSal",
                "Salary", "PerquisitesValue", "ProfitsInSalary"}


class ExportRefused(ValueError):
    """The official export gates did not pass."""

    def __init__(self, evaluation: dict, message: str = "Official export is not available for this draft."):
        super().__init__(message)
        self.evaluation = evaluation


def today() -> date:
    return datetime.now(IST).date()


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


# Pure document builder ------------------------------------------------------------------------

def resolve(schema: dict, node: dict) -> dict:
    while "$ref" in node:
        node = schema["definitions"][node["$ref"].rsplit("/", 1)[1]]
    return node


def ordered(value, node: dict, schema: dict):
    node = resolve(schema, node)
    if isinstance(value, dict):
        props = node.get("properties", {})
        keys = sorted(value, key=lambda key: (list(props).index(key) if key in props else len(props), key))
        return {key: ordered(value[key], props.get(key, {}), schema) for key in keys}
    if isinstance(value, list):
        return [ordered(item, node.get("items", {}), schema) for item in value]
    return value


def put(document: dict, path: str, value):
    keys = path.strip("/").split("/")
    node = document
    for index, key in enumerate(keys):
        last = index == len(keys) - 1
        child = [] if not last and keys[index + 1].isdecimal() else {}
        if isinstance(node, list):
            position = int(key)
            while len(node) <= position:
                node.append(None)
            if last:
                node[position] = value
            else:
                node[position] = node[position] if node[position] is not None else child
                node = node[position]
        elif last:
            node[key] = value
        else:
            node = node.setdefault(key, child)


def zero_basis(path: str, declarations: dict, claimed_sections: set[str]) -> str | None:
    """Why a required amount is a known zero, from CA tax declarations. None means unknown."""
    leaf = path.rsplit("/", 1)[1]
    if "/UsrDeductUndChapVIA/" in path or "/DeductUndChapVIA/" in path:
        if leaf == "TotalChapVIADeductions" or leaf.removeprefix("Section") in claimed_sections:
            return None
        if declarations.get("additional_exemptions_or_deductions") is False:
            return "No Chapter VI-A claim other than the approved deductions (additional_exemptions_or_deductions = false)"
        return None
    if leaf in SALARY_HEADS and declarations.get("salary") is False:
        return "No salary or pension income (salary = false)"
    if leaf == "IncomeOthSrc" and declarations.get("interest") is False and declarations.get("other_ordinary_income") is False:
        return "No income from other sources (interest = false, other_ordinary_income = false)"
    if leaf in {"TotalIncomeChargeableUnHP", "TotalIncomeOfHP"} and declarations.get("house_properties") == 0:
        return "No house property (house_properties = 0)"
    return None


def schema_errors(schema: dict, document: dict, *, metadata: bool) -> list:
    errors = []
    for error in Draft4Validator(schema).iter_errors(document):
        pending = (not metadata and error.validator == "required" and len(error.absolute_path) == 2
                   and error.message == "'CreationInfo' is a required property")
        if not pending:
            errors.append(error)
    return errors


def build_official(*, record: dict, projection: dict, declarations: dict, schema: dict | None,
                   metadata: dict | None = None) -> dict:
    """Assemble and check the official document. `metadata` is a CreationInfo block or None."""
    form = record["form"]
    root = "/ITR/" + form.replace("-", "") + "/"
    tax = root + ("ITR1_TaxComputation/" if form == "ITR-1" else "TaxComputation/")
    blockers, origins = [], {}
    values = {path: item["value"] for path, item in projection.items()}
    fields_by_path = {path: item["field"] for path, item in projection.items()}
    rounding = represent(record["computation"], form)
    overrides = {tax + name: name for name in TAX_OVERRIDES}
    overrides |= {root + "TaxPaid/TaxesPaid/TotalTaxesPaid": "TotalTaxesPaid", root + "TaxPaid/BalTaxPayable": "BalTaxPayable",
                  root + "Refund/RefundDue": "RefundDue"}
    for finding in rounding["findings"]:
        blockers.append({"id": finding, "path": None, "field": None})
    if rounding["exportable"]:
        for path, name in overrides.items():
            if path not in values:
                continue
            official = rounding["fields"][name]
            if values[path] is not None and values[path] != official:
                blockers.append({"id": "ROUNDING_FIELD_MISMATCH", "path": path, "field": fields_by_path[path]})
            if values[path] is None:
                origins[path] = ("COMPUTED_OFFICIAL_ROUNDING", None)
            values[path] = official
    claimed = {item["section"] for item in record["computation"]["income"]["deductions"]}
    if any(item["severity"] == "BLOCKING" for item in record["validation"]["findings"]):
        blockers.append({"id": "DRAFT_BLOCKING_FINDINGS", "path": None, "field": None})
    document, absent = {}, {}
    for path, value in values.items():
        if value is None:
            basis = zero_basis(path, declarations, claimed)
            if basis is None:
                # Omit it. The schema's required checks below decide whether the omission is allowed.
                absent[path] = fields_by_path.get(path)
                continue
            value = 0
            origins[path] = ("ZERO_BY_DECLARATION", basis)
        put(document, path, value)
    aadhaar = record["fields"].get("aadhaar_applicable", {}).get("value")
    if aadhaar is not False:
        # Section 139AA. Velora records applicability but never collects the Aadhaar number.
        blockers.append({"id": "AADHAAR_NUMBER_NOT_COLLECTED" if aadhaar else "AADHAAR_APPLICABILITY_UNKNOWN",
                         "path": root + "PersonalInfo/AadhaarCardNo", "field": "aadhaar_applicable"})
    body = document["ITR"][form.replace("-", "")]
    form_meta = form_block(form)
    body.update(form_meta)
    for key in ("AssessmentYear", "Description", "FormName", "FormVer", "SchemaVer"):
        origins[f"{root}{next(iter(form_meta))}/{key}"] = ("METADATA", "Form, assessment year and schema version")
    if metadata is not None:
        body["CreationInfo"] = metadata
        for key in metadata:
            origins[f"{root}CreationInfo/{key}"] = ("METADATA", "Operator-held ITD software registration and export request")
    result = {"form": form, "rounding": rounding, "blockers": blockers, "schema": None, "rules": None,
              "document": None, "body_sha256": None, "coverage": None, "complete": False}
    if schema is None:
        result["blockers"].append({"id": "SCHEMA_ARTIFACT_UNVERIFIED", "path": None, "field": None})
        return result
    for _ in range(4):
        filled = False
        for error in schema_errors(schema, document, metadata=metadata is not None):
            if error.validator != "required":
                continue
            name = error.message.split("'")[1]
            path = "/" + "/".join(str(part) for part in error.absolute_path) + "/" + name
            basis = zero_basis(path, declarations, claimed)
            if basis is not None and isinstance(error.instance, dict):
                error.instance[name] = 0
                origins[path] = ("ZERO_BY_DECLARATION", basis)
                filled = True
        if not filled:
            break
    remaining = schema_errors(schema, document, metadata=metadata is not None)
    for error in remaining:
        location = "/" + "/".join(str(part) for part in error.absolute_path)
        if error.validator == "required":
            missing = location.rstrip("/") + "/" + error.message.split("'")[1]
            blockers.append({"id": "REQUIRED_VALUE_MISSING", "path": missing, "field": absent.get(missing)})
        else:
            blockers.append({"id": "SCHEMA_CONSTRAINT", "path": location, "field": fields_by_path.get(location),
                             "constraint": error.validator})
    document = {"ITR": ordered(document["ITR"], schema["properties"]["ITR"], schema)}
    rules = check_rules(document) if not remaining else {"ruleset": RULESET, "evaluated": 0, "failures": [],
                                                         "results": [], "scope": "NOT_EVALUATED"}
    for failure in rules["failures"]:
        blockers.append({"id": "VALIDATION_RULE_" + failure["rule"], "path": None, "field": None})
    body_only = deepcopy(document)
    body_only["ITR"][form.replace("-", "")].pop("CreationInfo", None)
    result.update(schema={"errors": len(remaining), "creation_info": "INCLUDED" if metadata else "PENDING",
                          "validator": "Draft4Validator", "scope": "COMPLETE_DOCUMENT"},
                  rules=rules, document=document, body_sha256=sha256(canonical(body_only).encode()).hexdigest(),
                  coverage=coverage(record, document, fields_by_path, origins, blockers, absent),
                  complete=not blockers)
    return result


def leaves(value, path=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{path}/{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}/{index}")
    else:
        yield path


def coverage(record: dict, document: dict, fields_by_path: dict, origins: dict, blockers: list, absent: dict) -> dict:
    """Classify every official leaf without disclosing its value."""
    items = []
    for path in leaves(document):
        if path in origins:
            state, basis = origins[path]
            items.append({"path": path, "state": state, "basis": basis, "field": fields_by_path.get(path)})
            continue
        key = fields_by_path.get(path)
        field = record["fields"].get(key, {})
        state = "ZERO" if field.get("state") == "ZERO" else "KNOWN"
        items.append({"path": path, "state": state, "basis": field.get("state"), "field": key})
    placed = set(leaves(document))
    for key, field in record["fields"].items():
        if field["state"] == "NOT_APPLICABLE":
            for path in field["official_paths"]:
                if path not in placed:
                    items.append({"path": path, "state": "NOT_APPLICABLE", "basis": "Declared not applicable", "field": key})
    missing = {item["path"] for item in blockers}
    for path, key in absent.items():
        state = "NOT_APPLICABLE" if record["fields"].get(key, {}).get("state") == "NOT_APPLICABLE" else "OPTIONAL_NOT_PROVIDED"
        if path not in missing and path not in placed:
            items.append({"path": path, "state": state, "basis": "Omitted; the schema does not require it here", "field": key})
            placed.add(path)
    for blocker in blockers:
        if blocker["id"] in {"REQUIRED_VALUE_MISSING", "AADHAAR_NUMBER_NOT_COLLECTED", "AADHAAR_APPLICABILITY_UNKNOWN"}:
            items.append({"path": blocker["path"], "state": "MISSING", "basis": blocker["id"], "field": blocker["field"]})
    counts = {}
    for item in items:
        counts[item["state"]] = counts.get(item["state"], 0) + 1
    return {"counts": counts, "items": items}


def serialize(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


# Database-aware evaluation --------------------------------------------------------------------

def recompose(session: Session, case: CaseRow, draft: ReturnDraftRow) -> tuple[dict, dict, dict, bool]:
    """Rebuild the finalized draft from its stored inputs and confirm it matches the stored record."""
    computation = session.get(TaxComputationRow, draft.computation_id)
    declaration_row = session.get(ReturnDeclarationRow, draft.declaration_id) if draft.declaration_id else None
    versions = draft.record["versions"]
    invalid = current_sources(session, case, declaration_sources(declaration_row.record)) if declaration_row else []
    record, projection = compose(
        computation=computation.record, versions=versions,
        declaration=declaration_view(declaration_row) if declaration_row else None,
        expected_pan=case.facts.get("taxpayer_pan"), groups=credit_events(session, versions["financial_snapshot_id"]),
        stale_sources=invalid)
    stored = json.loads(json.dumps(draft.record))
    rebuilt = json.loads(json.dumps(minimise_draft(record)))
    return record, projection, computation.record["declarations"]["declarations"], canonical(stored) == canonical(rebuilt)


def latest_confirmation(session: Session, draft: ReturnDraftRow, body_sha256: str | None) -> OfficialConfirmationRow | None:
    if body_sha256 is None:
        return None
    return session.scalar(select(OfficialConfirmationRow).where(
        OfficialConfirmationRow.draft_id == draft.id, OfficialConfirmationRow.body_sha256 == body_sha256,
        OfficialConfirmationRow.statement_version == STATEMENT_VERSION,
        OfficialConfirmationRow.actor_id == draft_case_client(session, draft)).order_by(
        OfficialConfirmationRow.created_at.desc()).limit(1))


def draft_case_client(session: Session, draft: ReturnDraftRow) -> str:
    return session.get(CaseRow, draft.case_id).client_id


def gate(gates: list, gate_id: str, passed: bool, message: str):
    gates.append({"id": gate_id, "passed": bool(passed), "message": message})


def evaluate(session: Session, case: CaseRow, draft: ReturnDraftRow, *, on: date | None = None,
             intermediary_city: str | None = None, current: ReturnContext | None = None) -> dict:
    """Evaluate every export gate. The returned `_document` and `_built` keys are private."""
    on = on or today()
    current = current or return_context(session, case)
    state = draft_status(draft, current, review_events(session, draft))
    scenario = scenario_of(draft.record)
    registry = registry_status()
    entry = registry["scenarios"].get(scenario) if scenario else None
    registration = registration_status()
    schema_status, schema = load_schema(os.environ.get("VELORA_ITR_SCHEMA_DIR", ""), case.target_form)
    gates = []
    gate(gates, "DRAFT_FINALIZED", state["finalization"] is not None, "The assigned CA must finalize the internal draft.")
    gate(gates, "DRAFT_CURRENT", not state["stale"],
         "The draft must reflect the current approved computation, declarations, evidence and source registers.")
    evidence = evidence_status(session, case.id, case.assessment_year, draft.record)
    gate(gates, "EVIDENCE_VERIFIED", bool(evidence) and all(item["status"] == "CA_VERIFIED" for item in evidence),
         "Every cited document revision and field must remain CA verified.")
    gate(gates, "SUPPORTED_SCENARIO", scenario is not None and entry is not None,
         "Only ITR-1 salary or interest, and ITR-4 Section 44AD or 44ADA returns are supported.")
    gate(gates, "SCHEMA_ARTIFACT_VERIFIED", schema_status["status"] == "VERIFIED_ARTIFACT",
         "The pinned official AY 2026-27 schema must be configured and match its recorded hash.")
    record = projection = declarations = None
    intact = False
    if draft.declaration_id and session.get(TaxComputationRow, draft.computation_id):
        record, projection, declarations, intact = recompose(session, case, draft)
    gate(gates, "DRAFT_INTEGRITY", intact, "The stored draft must be reproducible from its recorded inputs.")
    built = None
    if intact:
        metadata = None
        if registration["valid"] and intermediary_city and valid_city(intermediary_city):
            metadata = creation_info(registration["registration"], on, intermediary_city)
        built = build_official(record=record, projection=projection, declarations=declarations,
                               schema=schema if schema_status["status"] == "VERIFIED_ARTIFACT" else None,
                               metadata=metadata)
    blocker_ids = sorted({item["id"] for item in (built or {}).get("blockers", [])})
    missing = [item for item in (built or {}).get("blockers", []) if item["id"].startswith(("REQUIRED", "AADHAAR"))]
    gate(gates, "REQUIRED_FIELDS_COMPLETE", built is not None and not missing,
         "Every mandatory and applicable conditional field needs a known value or a declared zero.")
    rounding = built["rounding"] if built else None
    gate(gates, "ROUNDING_REPRESENTATION", bool(rounding and rounding["exportable"]),
         "Whole-rupee official fields must agree with the statutory Section 288B balance and refund.")
    schema_ok = bool(built and built["schema"] and built["schema"]["errors"] == 0)
    gate(gates, "OFFICIAL_SCHEMA_VALID", schema_ok, "The complete document must satisfy the pinned official schema.")
    rules_ok = bool(schema_ok and built["rules"]["evaluated"] and not built["rules"]["failures"])
    gate(gates, "VALIDATION_RULES", rules_ok, "The implemented CBDT validation rules must pass.")
    planned = _planned_date(session, draft)
    gate(gates, "FILING_WINDOW", planned is not None and on <= planned <= LAST_FILING_DATE,
         "Export on or before the filing date used for interest and fees, and no later than 31 December 2026.")
    body_sha = built["body_sha256"] if built and built["complete"] else None
    confirmation = latest_confirmation(session, draft, body_sha)
    gate(gates, "TAXPAYER_CONFIRMATION", confirmation is not None,
         "The assigned client must confirm this exact official representation.")
    gate(gates, "SOFTWARE_REGISTRATION", registration["valid"],
         "Configure the deploying organization's ITD-assigned software identifier and its attestation.")
    gate(gates, "REGISTRY_ENVIRONMENT", registration["valid"] and registry["valid"]
         and registration["environment"] == registry["environment"],
         "The software registration and capability registry must belong to the same environment.")
    verified = utility_verified(entry)
    gate(gates, "UTILITY_COMPATIBILITY_VERIFIED", verified,
         "An official offline utility round trip must be recorded for this form and scenario.")
    gate(gates, "SCENARIO_EXPORT_ENABLED", bool(entry and entry.get("export") == "ENABLED" and verified),
         "The release registry must enable export for this scenario.")
    warnings = []
    if built and built["document"] is not None:
        balance = built["document"]["ITR"][draft.record["form"].replace("-", "")]["TaxPaid"]["BalTaxPayable"]
        if balance:
            warnings.append({"id": "BALANCE_PAYABLE_SECTION_140A", "message": (
                "The return shows tax payable. Section 140A requires payment of the tax, interest and fee before the "
                "return is furnished, otherwise it may be treated as defective under Section 139(9). Record the "
                "self-assessment challan and regenerate, or acknowledge that payment is handled before filing.")})
    passed = {item["id"]: item["passed"] for item in gates}
    representation_ok = all(passed[key] for key in ("DRAFT_INTEGRITY", "REQUIRED_FIELDS_COMPLETE", "ROUNDING_REPRESENTATION",
                                                    "OFFICIAL_SCHEMA_VALID", "VALIDATION_RULES"))
    available = all(passed.values())
    return {
        "draft_id": draft.id, "draft_version": draft.version, "form": draft.record["form"], "scenario": scenario,
        "engine_version": ENGINE_VERSION, "evaluated_on": on.isoformat(),
        "levels": {
            "internal_draft_available": True,
            "schema_valid_official_representation": representation_ok,
            "official_utility_compatibility_verified": verified,
            "export_available": available,
            "government_filing": "UNSUPPORTED",
        },
        "gates": gates, "blockers": [item["id"] for item in gates if not item["passed"]], "findings": blocker_ids,
        "warnings": warnings,
        "coverage": built["coverage"] if built else None,
        "rounding": {"policy_version": ROUNDING_POLICY, "status": rounding["status"], **rounding["comparison"]} if rounding else None,
        "schema": {**schema_status, **((built or {}).get("schema") or {})},
        "rules": {key: value for key, value in built["rules"].items() if key != "results"} if built and built["rules"] else None,
        "creation_metadata": public_status(registration) | {"digest": DIGEST_PLACEHOLDER},
        "capability_registry": {key: registry[key] for key in ("valid", "sha256", "version", "environment")}
        | {"scenario": entry},
        "taxpayer_confirmation": {"required": True, "statement_version": STATEMENT_VERSION,
                                  "body_sha256": body_sha,
                                  "confirmation_id": confirmation.id if confirmation else None,
                                  "confirmed_at": iso_time(confirmation.created_at) if confirmation else None},
        "evidence": evidence, "planned_filing_date": planned.isoformat() if planned else None,
        "_built": built, "_registration": registration, "_registry": registry, "_state": state,
        "_schema_status": schema_status,
    }


def _planned_date(session: Session, draft: ReturnDraftRow) -> date | None:
    computation = session.get(TaxComputationRow, draft.computation_id)
    value = computation.record["declarations"]["declarations"].get("filing_date") if computation else None
    return date.fromisoformat(value) if value else None


def public(evaluation: dict) -> dict:
    return {key: value for key, value in evaluation.items() if not key.startswith("_")}


# Confirmation and snapshots -------------------------------------------------------------------

def statement_view(evaluation: dict) -> dict:
    confirmation = evaluation["taxpayer_confirmation"]
    return {"draft_id": evaluation["draft_id"], "draft_version": evaluation["draft_version"], "form": evaluation["form"],
            "statement_version": STATEMENT_VERSION, "statement": STATEMENT, "body_sha256": confirmation["body_sha256"],
            "confirmation_available": confirmation["body_sha256"] is not None
            and evaluation["levels"]["schema_valid_official_representation"]
            and all(item["passed"] for item in evaluation["gates"]
                    if item["id"] in {"DRAFT_FINALIZED", "DRAFT_CURRENT", "EVIDENCE_VERIFIED"}),
            "confirmation_id": confirmation["confirmation_id"], "confirmed_at": confirmation["confirmed_at"],
            "government_filing": "UNSUPPORTED"}


def confirm(session: Session, case: CaseRow, draft: ReturnDraftRow, actor_id: str, draft_version: int,
            body_sha256: str, on: date | None = None) -> tuple[OfficialConfirmationRow, bool]:
    evaluation = evaluate(session, case, draft, on=on)
    view = statement_view(evaluation)
    if draft_version != draft.version or body_sha256 != view["body_sha256"]:
        raise ExportRefused(evaluation, "Confirm the current finalized draft and its current official representation.")
    if not view["confirmation_available"]:
        raise ExportRefused(evaluation, "The official representation is not ready for taxpayer confirmation.")
    existing = latest_confirmation(session, draft, body_sha256)
    if existing and existing.actor_id == actor_id:
        return existing, False
    row = OfficialConfirmationRow(case_id=case.id, draft_id=draft.id, draft_version=draft.version, body_sha256=body_sha256,
                                  statement_version=STATEMENT_VERSION, actor_id=actor_id,
                                  record={"statement_sha256": sha256(STATEMENT.encode()).hexdigest(), "accepted": True})
    session.add(row)
    session.flush()
    return row, True


def candidate(session: Session, case: CaseRow, draft: ReturnDraftRow, on: date | None = None) -> tuple[str, dict]:
    """The complete return body without CreationInfo, for an offline utility comparison only."""
    evaluation = evaluate(session, case, draft, on=on)
    needed = {"DRAFT_FINALIZED", "DRAFT_CURRENT", "EVIDENCE_VERIFIED", "SUPPORTED_SCENARIO", "SCHEMA_ARTIFACT_VERIFIED"}
    if not (evaluation["levels"]["schema_valid_official_representation"]
            and all(item["passed"] for item in evaluation["gates"] if item["id"] in needed)):
        raise ExportRefused(evaluation, "A complete schema-valid representation of a current finalized draft is required.")
    return serialize(evaluation["_built"]["document"]), evaluation


def provenance(case: CaseRow, draft: ReturnDraftRow, evaluation: dict, city: str, on: date,
               acknowledged: list[str]) -> dict:
    built, registration, registry = evaluation["_built"], evaluation["_registration"], evaluation["_registry"]
    return {
        "engine_version": ENGINE_VERSION, "mapping_version": MAPPING_VERSION, "rounding_policy": ROUNDING_POLICY,
        "rounding_status": built["rounding"]["status"], "ruleset": RULESET,
        "draft": {"id": draft.id, "version": draft.version, "input_digest": draft.input_digest,
                  "finalization_event": evaluation["_state"]["finalization"]["id"]},
        "versions": draft.record["versions"], "assessment_year": case.assessment_year, "scenario": evaluation["scenario"],
        "schema": {key: evaluation["_schema_status"][key] for key in ("source_id", "version", "sha256")},
        "registers": {"return_sources": register_digest(RETURN_REGISTER), "tax_sources": register_digest(TAX_REGISTER)},
        "capability_registry": {"sha256": registry["sha256"], "version": registry["version"]},
        "software_registration": {"sha256": registration["sha256"], "environment": registration["environment"],
                                  "software_id": registration["registration"].software_id},
        "taxpayer_confirmation_id": evaluation["taxpayer_confirmation"]["confirmation_id"],
        "evidence": evaluation["evidence"], "created_on": on.isoformat(), "intermediary_city": city,
        "body_sha256": built["body_sha256"], "acknowledged_warnings": sorted(acknowledged),
        "government_filing": "UNSUPPORTED",
    }


def create(session: Session, case: CaseRow, draft: ReturnDraftRow, actor_id: str, city: str,
           on: date | None = None, acknowledged: list[str] = ()) -> tuple[OfficialExportRow, bool, dict]:
    on = on or today()
    evaluation = evaluate(session, case, draft, on=on, intermediary_city=city)
    if not valid_city(city):
        raise ExportRefused(evaluation, "Provide the intermediary city in letters, up to 25 characters.")
    if not evaluation["levels"]["export_available"]:
        raise ExportRefused(evaluation)
    pending = {item["id"] for item in evaluation["warnings"]} - set(acknowledged)
    if pending:
        raise ExportRefused(evaluation, "Acknowledge each export warning: " + ", ".join(sorted(pending)) + ".")
    content = serialize(evaluation["_built"]["document"])
    digest = sha256(content.encode()).hexdigest()
    existing = session.scalar(select(OfficialExportRow).where(OfficialExportRow.draft_id == draft.id,
                                                              OfficialExportRow.sha256 == digest))
    if existing:
        return existing, False, evaluation
    previous = session.scalar(select(OfficialExportRow).where(OfficialExportRow.case_id == case.id)
                              .order_by(OfficialExportRow.version.desc()).limit(1))
    row = OfficialExportRow(case_id=case.id, draft_id=draft.id, draft_version=draft.version,
                            version=previous.version + 1 if previous else 1, form=draft.record["form"],
                            scenario=evaluation["scenario"], engine_version=ENGINE_VERSION, sha256=digest,
                            body_sha256=evaluation["_built"]["body_sha256"], content=content,
                            provenance=provenance(case, draft, evaluation, city, on, list(acknowledged)),
                            actor_id=actor_id)
    session.add(row)
    session.flush()
    return row, True, evaluation


def verify(session: Session, case: CaseRow, row: OfficialExportRow, on: date | None = None) -> dict:
    """Recheck a stored export: content hash, regeneration and every current gate."""
    draft = session.get(ReturnDraftRow, row.draft_id)
    evaluation = evaluate(session, case, draft, on=on or today(), intermediary_city=row.provenance["intermediary_city"])
    created_on = date.fromisoformat(row.provenance["created_on"])
    regenerated = None
    built = evaluation["_built"]
    if built and built["document"] is not None and evaluation["_registration"]["valid"]:
        document = deepcopy(built["document"])
        body = document["ITR"][row.form.replace("-", "")]
        if "CreationInfo" in body:
            body["CreationInfo"] = creation_info(evaluation["_registration"]["registration"], created_on,
                                                 row.provenance["intermediary_city"])
        regenerated = sha256(serialize(document).encode()).hexdigest()
    checks = {
        "content_intact": sha256(row.content.encode()).hexdigest() == row.sha256,
        "regenerates_identically": regenerated == row.sha256,
        "gates_pass": evaluation["levels"]["export_available"],
        "registers_unchanged": row.provenance["registers"] == {"return_sources": register_digest(RETURN_REGISTER),
                                                               "tax_sources": register_digest(TAX_REGISTER)},
        "release_configuration_unchanged": (
            row.provenance["capability_registry"]["sha256"] == evaluation["_registry"]["sha256"]
            and row.provenance["software_registration"]["sha256"] == evaluation["_registration"]["sha256"]),
    }
    return {"export_id": row.id, "current": all(checks.values()), "checks": checks, "blockers": evaluation["blockers"],
            "_evaluation": evaluation}


def export_view(row: OfficialExportRow, verification: dict | None = None) -> dict:
    view = {"id": row.id, "version": row.version, "draft_id": row.draft_id, "draft_version": row.draft_version,
            "form": row.form, "scenario": row.scenario, "engine_version": row.engine_version, "sha256": row.sha256,
            "body_sha256": row.body_sha256, "created_at": iso_time(row.created_at), "actor_id": row.actor_id,
            "environment": row.provenance["software_registration"]["environment"],
            "created_on": row.provenance["created_on"], "government_filing": "UNSUPPORTED"}
    if verification is not None:
        view |= {"current": verification["current"], "checks": verification["checks"],
                 "blockers": verification["blockers"]}
    return view
