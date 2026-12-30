"""Validate populated field projections against pinned official schema artifacts."""

import json
import os
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from jsonschema import Draft4Validator

from .register_artifacts import RETURN_REGISTER, register_bytes
from .tax_rules import AY

MAPPING_VERSION = "ay2026-27-return-v2"


def return_sources() -> dict:
    return _parse_register(register_bytes(RETURN_REGISTER))


@lru_cache(maxsize=4)
def _parse_register(raw: bytes) -> dict:
    registry = json.loads(raw)
    if registry["assessment_year"] != AY or registry["mapping_version"] != MAPPING_VERSION:
        raise RuntimeError("Return source registry and mapping version differ.")
    return {item["id"]: item for item in registry["sources"]}


def schema_id(form: str) -> str:
    return form.replace("-", "") + "_SCHEMA"


def load_schema(directory: str, form: str) -> tuple[dict, dict | None]:
    reference = return_sources()[schema_id(form)]
    result = {"source_id": reference["id"], "version": reference["version"], "url": reference["url"],
              "sha256": reference["sha256"], "status": "NOT_CONFIGURED"}
    if not directory:
        return result, None
    try:
        raw = (Path(directory) / reference["local_filename"]).read_bytes()
    except OSError:
        return result | {"status": "FILE_UNAVAILABLE"}, None
    if sha256(raw).hexdigest() != reference["sha256"]:
        return result | {"status": "HASH_MISMATCH"}, None
    return result | {"status": "VERIFIED_ARTIFACT"}, _validated_schema(raw)


@lru_cache(maxsize=4)
def _validated_schema(raw: bytes) -> dict:
    schema = json.loads(raw)
    Draft4Validator.check_schema(schema)
    return schema


def schema_node(schema: dict, path: str) -> dict:
    node = schema
    for key in path.strip("/").split("/"):
        while "$ref" in node:
            prefix, name = node["$ref"].rsplit("/", 1)
            if prefix != "#/definitions":
                raise ValueError("Unexpected schema reference")
            node = schema["definitions"][name]
        node = node["items"] if key.isdecimal() else node["properties"][key]
    return node


def check_projection(form: str, projection: dict) -> dict:
    """Check only mapped values. No official return payload or metadata is generated."""
    status, schema = load_schema(os.environ.get("VELORA_ITR_SCHEMA_DIR", ""), form)
    checks, failures = 0, []
    if schema is not None:
        for path, candidate in projection.items():
            if candidate["value"] is None:
                continue
            checks += 1
            try:
                node = schema_node(schema, path)
            except (KeyError, ValueError):
                failures.append({"field": candidate["field"], "path": path, "constraint": "mapping_path"})
                continue
            validator = Draft4Validator({"definitions": schema["definitions"], "allOf": [node]})
            for err in validator.iter_errors(candidate["value"]):
                failures.append({"field": candidate["field"], "path": path, "constraint": err.validator})
    return {**status, "checked_fields": checks, "failures": failures,
            "scope": "POPULATED_FIELDS_ONLY", "full_return_validated": False}


def export_capability(projection_status: dict | None = None) -> dict:
    return {"internal_json": True, "human_summary": True, "pdf_report": True,
            "official_itr_json": False, "official_export_status": "BLOCKED_UNVERIFIED",
            "official_schema": projection_status,
            "official_blockers": ["COMPLETE_SCHEMA_MAPPING_REQUIRED", "OFFICIAL_CREATION_METADATA_REQUIRED",
                                  "OFFICIAL_UTILITY_ROUNDTRIP_REQUIRED"]}
